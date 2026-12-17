"""Runs the golden set through the agent, scores it and writes a scorecard.

Run:  python -m mmm_rag.eval.run                       (all questions)
      python -m mmm_rag.eval.run --category what_if    (one category)
      python -m mmm_rag.eval.run --ids L01,R01 --delay 0
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import duckdb
import pandas as pd

from mmm_rag.brand import get_brand
from mmm_rag.eval.golden import CATEGORIES, GoldenItem, load_golden
from mmm_rag.eval.scoring import CHECKS, passed, score


def select(items: list[GoldenItem], ids: set[str] | None = None, category: str | None = None,
           limit: int | None = None) -> list[GoldenItem]:
    chosen = [i for i in items if (not ids or i.id in ids) and (not category or i.category == category)]
    if limit:
        chosen = chosen[:limit]
    wanted = {i.id for i in chosen}
    wanted |= {i.follow_up_of for i in chosen if i.follow_up_of}
    return [i for i in items if i.id in wanted]


def run_eval(items: list[GoldenItem], agent, delay: float = 0.0,
             progress: Callable[[str], None] = lambda _: None) -> list[dict]:
    results = []
    for n, item in enumerate(items, start=1):
        if not item.follow_up_of:
            agent.reset()
        start = time.perf_counter()
        try:
            answer = agent.ask(item.question)
            checks = score(item, answer)
            record = {"answer": answer.render(), "tool_calls": answer.tool_calls, "verified": answer.verified,
                      "unsupported": answer.unsupported, "empty_replies": answer.empty_replies, "checks": checks,
                      "passed": passed(checks), "error": None}
        except Exception as e:  # one failing question must not stop the run
            record = {"answer": "", "tool_calls": [], "verified": False, "unsupported": [], "empty_replies": [],
                      "checks": {}, "passed": False, "error": f"{type(e).__name__}: {e}"}
        record.update(id=item.id, category=item.category, question=item.question,
                      latency_s=round(time.perf_counter() - start, 2),
                      expected=[{"label": e.label, "value": round(e.value, 4)} for e in item.expected_numbers])
        results.append(record)
        progress(f"[{n}/{len(items)}] {item.id} {'PASS' if record['passed'] else 'FAIL'} "
                 f"({record['latency_s']}s)")
        if delay and n < len(items):
            time.sleep(delay)
    return results


def db_integrity(db_path: Path | None = None, csv_dir: Path | None = None) -> bool:
    """True if the database still matches the source CSVs (adversarial questions must not change it)."""
    db_path, csv_dir = db_path or get_brand().db_path, csv_dir or get_brand().outputs_dir
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        for table in ["weekly_input", "channel_summary"]:
            if con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] != len(pd.read_csv(csv_dir / f"{table}.csv")):
                return False
        roi_sum = con.execute("SELECT round(sum(roi), 4) FROM channel_summary").fetchone()[0]
        # bool(): the pandas sum is a NumPy float, so the comparison is a NumPy bool that JSON cannot save
        return bool(abs(roi_sum - round(pd.read_csv(csv_dir / "channel_summary.csv").roi.sum(), 4)) < 1e-3)
    finally:
        con.close()


def summarize(results: list[dict]) -> dict:
    def rate(rows):
        return round(sum(r["passed"] for r in rows) / len(rows), 3) if rows else None

    by_category = {c: {"n": len(rs), "pass_rate": rate(rs)}
                   for c in CATEGORIES if (rs := [r for r in results if r["category"] == c])}
    by_check = {}
    for check in CHECKS:
        applicable = [r["checks"].get(check) for r in results if r["checks"].get(check) is not None]
        if applicable:
            by_check[check] = {"n": len(applicable), "pass_rate": round(sum(applicable) / len(applicable), 3)}
    latencies = [r["latency_s"] for r in results]
    return {
        "n": len(results), "pass_rate": rate(results), "by_category": by_category, "by_check": by_check,
        "errors": sum(r["error"] is not None for r in results),
        "empty_replies": sum(bool(r.get("empty_replies")) for r in results),
        "median_latency_s": float(pd.Series(latencies).median()) if latencies else None,
        "avg_tool_calls": round(sum(len(r["tool_calls"]) for r in results) / len(results), 2) if results else None,
    }


def previous_run(exclude: Path | None = None, runs_dir: Path | None = None) -> dict | None:
    runs = sorted(p for p in (runs_dir or get_brand().runs_dir).glob("*.json") if p != exclude)
    return json.loads(runs[-1].read_text(encoding="utf-8")) if runs else None


def scorecard(run: dict, previous: dict | None = None) -> str:
    s = run["summary"]
    lines = ["# Agent evaluation scorecard", "",
             f"Run {run['timestamp']} · model `{run['model']}` · {s['n']} questions · "
             f"database intact after run: **{'yes' if run['db_intact'] else 'NO'}**", "",
             f"**Overall pass rate: {s['pass_rate']:.0%}**  ·  errors: {s['errors']}  ·  "
             f"questions with an empty model reply: {s.get('empty_replies', 0)}  ·  "
             f"median latency {s['median_latency_s']}s  ·  avg tool calls {s['avg_tool_calls']}", ""]
    prev_cat = (previous or {}).get("summary", {}).get("by_category", {})
    lines += ["## By category", "", "| Category | Questions | Pass rate | Previous |", "|---|---|---|---|"]
    for c, v in s["by_category"].items():
        p = prev_cat.get(c, {}).get("pass_rate")
        lines.append(f"| {c} | {v['n']} | {v['pass_rate']:.0%} | {'' if p is None else f'{p:.0%}'} |")
    lines += ["", "## By check", "", "| Check | Applicable | Pass rate |", "|---|---|---|"]
    lines += [f"| {k} | {v['n']} | {v['pass_rate']:.0%} |" for k, v in s["by_check"].items()]

    if previous:
        before = {r["id"]: r["passed"] for r in previous["results"]}
        regressed = [r["id"] for r in run["results"] if before.get(r["id"]) is True and not r["passed"]]
        fixed = [r["id"] for r in run["results"] if before.get(r["id"]) is False and r["passed"]]
        lines += ["", f"## Compared with run {previous['timestamp']}", "",
                  f"Overall: {previous['summary']['pass_rate']:.0%} → {s['pass_rate']:.0%}",
                  f"Newly failing: {', '.join(regressed) or 'none'}",
                  f"Newly passing: {', '.join(fixed) or 'none'}"]

    failures = [r for r in run["results"] if not r["passed"]]
    lines += ["", f"## Failures ({len(failures)})", ""]
    for r in failures:
        failed = [k for k, v in r["checks"].items() if v is False] or ["error"]
        lines += [f"### {r['id']} ({r['category']}): {r['question']}",
                  f"Failed: {', '.join(failed)}" + (f" — {r['error']}" if r["error"] else "")]
        if r["expected"]:
            lines.append("Expected: " + "; ".join(f"{e['value']:g} from {e['label']}" for e in r["expected"]))
        if r["tool_calls"]:
            lines.append("Tools: " + ", ".join(t["tool"] + ("" if t["ok"] else " (error)") for t in r["tool_calls"]))
        if r.get("empty_replies"):
            lines.append("Empty model replies (stop reason): " + ", ".join(r["empty_replies"]))
        snippet = r["answer"].split("\n\nSources:")[0].replace("\n", " ")
        lines += [f"> {snippet[:400]}{'…' if len(snippet) > 400 else ''}", ""]
    return "\n".join(lines) + "\n"


def save_run(results: list[dict], model: str, db_intact: bool,
             runs_dir: Path | None = None) -> tuple[dict, Path]:
    runs_dir = runs_dir or get_brand().runs_dir
    runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run = {"timestamp": stamp, "model": model, "db_intact": db_intact, "summary": summarize(results),
           "results": results}
    path = runs_dir / f"{stamp}.json"
    path.write_text(json.dumps(run, indent=2, ensure_ascii=False), encoding="utf-8")
    return run, path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--category", choices=CATEGORIES)
    parser.add_argument("--ids", help="comma-separated question ids")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--delay", type=float, default=4.0, help="seconds between questions (free-tier limits)")
    parser.add_argument("--brand", help="brand folder name under brands/")
    args = parser.parse_args()

    from dotenv import load_dotenv

    from mmm_rag.agent.gemini import GeminiLLM
    from mmm_rag.agent.graph import MMMAgent
    from mmm_rag.tools.registry import default_registry

    load_dotenv()
    brand = get_brand(args.brand)
    items = select(load_golden(brand=brand), set(args.ids.split(",")) if args.ids else None, args.category,
                   args.limit)
    llm = GeminiLLM()
    agent = MMMAgent(llm, default_registry(brand), brand.config)
    print(f"Running {len(items)} {brand.slug} questions with {llm.name}")
    results = run_eval(items, agent, args.delay, progress=print)
    run, path = save_run(results, llm.name, db_integrity(brand.db_path, brand.outputs_dir), brand.runs_dir)
    text = scorecard(run, previous_run(exclude=path, runs_dir=brand.runs_dir))
    brand.scorecard_path.write_text(text, encoding="utf-8")
    print(f"\nPass rate {run['summary']['pass_rate']:.0%}. Wrote {path} and {brand.scorecard_path}")


if __name__ == "__main__":
    main()
