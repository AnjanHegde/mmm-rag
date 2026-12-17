import json

import pytest

from mmm_rag.brand import Brand
from mmm_rag.report import END, START, results_block, update_readme


def make_brand(root, name="Acme"):
    root.mkdir(parents=True, exist_ok=True)
    (root / "brand.yaml").write_text(f"brand: {name}\ncategory: Soap\ncountry: Kenya\n", encoding="utf-8")
    return Brand(root.name, root)


def test_block_says_not_run_when_there_are_no_results(tmp_path):
    block = results_block([make_brand(tmp_path / "acme")])
    assert block.startswith(START) and block.endswith(END)
    assert "### Acme (Soap, Kenya)" in block and block.count("Not run yet") == 2


def test_block_has_a_section_per_brand(tmp_path):
    block = results_block([make_brand(tmp_path / "a", "Alpha"), make_brand(tmp_path / "b", "Beta")])
    assert block.index("### Alpha") < block.index("### Beta")


def test_readme_gets_latest_results(tmp_path):
    brand = make_brand(tmp_path / "acme")
    (tmp_path / "acme" / "evaluation").mkdir()
    (tmp_path / "acme" / "evaluation" / "retrieval_results.md").write_text(
        "# Retrieval evaluation\n\n22 questions · embedder `bge` · hit\n\n| Mode | hit@1 |\n|---|---|\n"
        "| hybrid | 0.70 |\n\n## Rank\n")
    runs = brand.runs_dir
    runs.mkdir()
    run = {"timestamp": "20261215-120000", "model": "gemini-x", "db_intact": True,
           "summary": {"n": 39, "pass_rate": 0.87, "by_category": {"lookup": {"n": 7, "pass_rate": 1.0}},
                       "by_check": {"numbers": {"n": 20, "pass_rate": 0.9}}}}
    (runs / "20261215-120000.json").write_text(json.dumps(run))
    readme = tmp_path / "README.md"
    readme.write_text(f"intro\n{START}\nold\n{END}\noutro\n")

    assert update_readme(readme, [brand])
    text = readme.read_text()
    assert "| hybrid | 0.70 |" in text and "**87% passed**" in text and "| lookup | 7 | 100% |" in text
    assert text.startswith("intro\n") and text.endswith("outro\n") and "old" not in text
    assert not update_readme(readme, [brand])


def test_readme_without_markers_is_rejected(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("no markers")
    with pytest.raises(ValueError):
        update_readme(readme)


def test_project_readme_has_markers():
    from mmm_rag.report import README
    text = README.read_text(encoding="utf-8")
    assert START in text and END in text
