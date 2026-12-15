"""Writes the latest evaluation results into the README between the RESULTS markers.

Run:  python -m mmm_rag.report
"""

from __future__ import annotations

import json
from pathlib import Path

from mmm_rag.data.generate import ROOT

README = ROOT / "README.md"
RETRIEVAL_RESULTS = ROOT / "evaluation" / "retrieval_results.md"
RUNS_DIR = ROOT / "evaluation" / "runs"
START, END = "<!-- RESULTS:START -->", "<!-- RESULTS:END -->"


def retrieval_section(path: Path = RETRIEVAL_RESULTS) -> str:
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


def agent_section(runs_dir: Path = RUNS_DIR) -> str:
    runs = sorted(runs_dir.glob("*.json"))
    if not runs:
        return "_Not run yet: `python -m mmm_rag.eval.run`._"
    run = json.loads(runs[-1].read_text(encoding="utf-8"))
    s = run["summary"]
    lines = [f"Run {run['timestamp']} · `{run['model']}` · {s['n']} questions · "
             f"**{s['pass_rate']:.0%} passed** · database intact: {'yes' if run['db_intact'] else 'NO'}", "",
             "| Category | Questions | Pass rate |", "|---|---|---|"]
    lines += [f"| {c} | {v['n']} | {v['pass_rate']:.0%} |" for c, v in s["by_category"].items()]
    lines += ["", "| Check | Pass rate |", "|---|---|"]
    lines += [f"| {k} | {v['pass_rate']:.0%} |" for k, v in s["by_check"].items()]
    lines += ["", "Every failure, with its expected value and the agent's answer: "
                  "[`evaluation/scorecard.md`](evaluation/scorecard.md)."]
    return "\n".join(lines)


def results_block(retrieval_path: Path = RETRIEVAL_RESULTS, runs_dir: Path = RUNS_DIR) -> str:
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


if __name__ == "__main__":
    print("README updated." if update_readme() else "README already up to date.")
