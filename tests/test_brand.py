import pytest

from mmm_rag.brand import BRAND_ENV, BRANDS_DIR, get_brand, list_brands


def make_brand(root, slug, name):
    (root / slug).mkdir(parents=True)
    (root / slug / "brand.yaml").write_text(f"brand: {name}\n", encoding="utf-8")


def test_any_folder_with_brand_yaml_is_a_brand(tmp_path):
    make_brand(tmp_path, "alpha", "Alpha")
    make_brand(tmp_path, "beta", "Beta")
    (tmp_path / "notes").mkdir()
    assert list_brands(tmp_path) == ["alpha", "beta"]


def test_single_brand_is_the_default(tmp_path, monkeypatch):
    monkeypatch.delenv(BRAND_ENV, raising=False)
    make_brand(tmp_path, "alpha", "Alpha")
    b = get_brand(brands_dir=tmp_path)
    assert b.slug == "alpha" and b.config["brand"] == "Alpha"


def test_several_brands_need_a_choice(tmp_path, monkeypatch):
    monkeypatch.delenv(BRAND_ENV, raising=False)
    make_brand(tmp_path, "alpha", "Alpha")
    make_brand(tmp_path, "beta", "Beta")
    with pytest.raises(ValueError, match="choose one"):
        get_brand(brands_dir=tmp_path)
    monkeypatch.setenv(BRAND_ENV, "beta")
    assert get_brand(brands_dir=tmp_path).slug == "beta"
    assert get_brand("alpha", brands_dir=tmp_path).slug == "alpha"


def test_unknown_brand_is_rejected(tmp_path):
    make_brand(tmp_path, "alpha", "Alpha")
    with pytest.raises(ValueError, match="Unknown brand 'gamma'"):
        get_brand("gamma", brands_dir=tmp_path)


def test_brand_paths_stay_inside_its_folder():
    b = get_brand("brewbloom")
    for path in [b.outputs_dir, b.docs_dir, b.db_path, b.chunks_path, b.index_dir, b.golden_path,
                 b.retrieval_set_path, b.runs_dir, b.scorecard_path]:
        assert path.is_relative_to(BRANDS_DIR / "brewbloom")


def test_brewbloom_inputs_are_in_place():
    b = get_brand("brewbloom")
    assert (b.outputs_dir / "channel_summary.csv").exists()
    assert list(b.docs_dir.glob("*.pptx")) and list(b.docs_dir.glob("*.md"))
    assert b.golden_path.exists() and b.retrieval_set_path.exists()
