"""Writes the latest evaluation results into the README between the RESULTS markers.

Run:  python -m mmm_rag.report [--brand brewbloom]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from mmm_rag.brand import ROOT, get_brand

README = ROOT / "README.md"
START, END = "<!-- RESULTS:START -->", "<!-- RESULTS:END -->"


def _link(path: Path) -> str:
    """Path as a README link target: relative to the project root where possible."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def retrieval_section(path: Path | None = None) -> str:
    path = path or get_brand().retrieval_results_path
    if not path.exists():
        return "_Not run yet: `python -m mmm_rag.retrieval.evaluate`._"
    lines = path.read_text(encoding="utf-8").splitlines()
    intro = next((l for l in lines if "questions" in l and "embedder" in l), "")
    table, inside = [], False
    for line in lines:
        if line.startswith("| Mode"):
            inside = True
        if inside:
            if not line.startswith("|"):
                break
            table.append(line)
    return "\n".join([intro, "", *table]).strip()


def agent_section(runs_dir: Path | None = None) -> str:
    runs_dir = runs_dir or get_brand().runs_dir
    runs = sorted(runs_dir.glob("*.json"))
    if not runs:
        return "_Not run yet: `python -m mmm_rag.eval.run`._"
    run = json.loads(runs[-1].read_text(encoding="utf-8"))
    s = run["summary"]
    scorecard = _link(runs_dir.parent / "scorecard.md")
    lines = [f"Run {run['timestamp']} · `{run['model']}` · {s['n']} questions · "
             f"**{s['pass_rate']:.0%} passed** · database intact: {'yes' if run['db_intact'] else 'NO'}", "",
             "| Category | Questions | Pass rate |", "|---|---|---|"]
    lines += [f"| {c} | {v['n']} | {v['pass_rate']:.0%} |" for c, v in s["by_category"].items()]
    lines += ["", "| Check | Pass rate |", "|---|---|"]
    lines += [f"| {k} | {v['pass_rate']:.0%} |" for k, v in s["by_check"].items()]
    lines += ["", f"Every failure, with its expected value and the agent's answer: [`{scorecard}`]({scorecard})."]
    return "\n".join(lines)


def results_block(retrieval_path: Path | None = None, runs_dir: Path | None = None) -> str:
    return "\n".join([START, "", "### Retrieval", "", retrieval_section(retrieval_path), "",
                      "### Agent (end to end)", "", agent_section(runs_dir), "", END])


def update_readme(readme: Path = README, **paths) -> bool:
    text = readme.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise ValueError("README is missing the RESULTS markers")
    before, rest = text.split(START, 1)
    _, after = rest.split(END, 1)
    new = before + results_block(**paths) + after
    changed = new != text
    readme.write_text(new, encoding="utf-8")
    return changed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--brand", help="brand folder name under brands/")
    brand = get_brand(parser.parse_args().brand)
    changed = update_readme(retrieval_path=brand.retrieval_results_path, runs_dir=brand.runs_dir)
    print("README updated." if changed else "README already up to date.")


if __name__ == "__main__":
    main()
