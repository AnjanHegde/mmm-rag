import json

import pytest

from mmm_rag.report import END, START, results_block, update_readme


def test_block_says_not_run_when_there_are_no_results(tmp_path):
    block = results_block(retrieval_path=tmp_path / "none.md", runs_dir=tmp_path)
    assert block.startswith(START) and block.endswith(END)
    assert "Not run yet" in block


def test_readme_gets_latest_results(tmp_path):
    (tmp_path / "retrieval.md").write_text(
        "# Retrieval evaluation\n\n22 questions · embedder `bge` · hit\n\n| Mode | hit@1 |\n|---|---|\n"
        "| hybrid | 0.70 |\n\n## Rank\n")
    runs = tmp_path / "runs"
    runs.mkdir()
    run = {"timestamp": "20261215-120000", "model": "gemini-x", "db_intact": True,
           "summary": {"n": 39, "pass_rate": 0.87, "by_category": {"lookup": {"n": 7, "pass_rate": 1.0}},
                       "by_check": {"numbers": {"n": 20, "pass_rate": 0.9}}}}
    (runs / "20261215-120000.json").write_text(json.dumps(run))
    readme = tmp_path / "README.md"
    readme.write_text(f"intro\n{START}\nold\n{END}\noutro\n")

    assert update_readme(readme, retrieval_path=tmp_path / "retrieval.md", runs_dir=runs)
    text = readme.read_text()
    assert "| hybrid | 0.70 |" in text and "**87% passed**" in text and "| lookup | 7 | 100% |" in text
    assert text.startswith("intro\n") and text.endswith("outro\n") and "old" not in text
    assert not update_readme(readme, retrieval_path=tmp_path / "retrieval.md", runs_dir=runs)


def test_readme_without_markers_is_rejected(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("no markers")
    with pytest.raises(ValueError):
        update_readme(readme)


def test_project_readme_has_markers():
    from mmm_rag.report import README
    text = README.read_text(encoding="utf-8")
    assert START in text and END in text
