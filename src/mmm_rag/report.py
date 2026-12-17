"""Writes every brand's latest evaluation results into the README between the RESULTS markers.

Run:  python -m mmm_rag.report
"""

from __future__ import annotations

import json
from pathlib import Path

from mmm_rag.brand import ROOT, Brand, get_brand, list_brands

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
        return "_Not run yet: `python -m mmm_rag.retrieval.evaluate --brand <brand>`._"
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
        return "_Not run yet: `python -m mmm_rag.eval.run --brand <brand>`._"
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


def brand_results(brand: Brand) -> str:
    cfg = brand.config
    return "\n".join([f"### {cfg['brand']} ({cfg['category']}, {cfg['country']})", "",
                      "#### Retrieval", "", retrieval_section(brand.retrieval_results_path), "",
                      "#### Agent (end to end)", "", agent_section(brand.runs_dir)])


def results_block(brands: list[Brand] | None = None) -> str:
    brands = brands if brands is not None else [get_brand(s) for s in list_brands()]
    return "\n\n".join([START, *(brand_results(b) for b in brands), END])


def update_readme(readme: Path = README, brands: list[Brand] | None = None) -> bool:
    text = readme.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise ValueError("README is missing the RESULTS markers")
    before, rest = text.split(START, 1)
    _, after = rest.split(END, 1)
    new = before + results_block(brands) + after
    changed = new != text
    readme.write_text(new, encoding="utf-8")
    return changed


def main() -> None:
    changed = update_readme()
    print("README updated." if changed else "README already up to date.")


if __name__ == "__main__":
    main()
