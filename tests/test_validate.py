import shutil

import pandas as pd
import pytest
import yaml

from mmm_rag.brand import BRANDS_DIR, get_brand
from mmm_rag.validate import validate_brand


@pytest.fixture
def brand_copy(tmp_path):
    """A copy of Frostleaf's config and inputs that a test can break."""
    src = BRANDS_DIR / "frostleaf"
    dst = tmp_path / "brands" / "copy"
    shutil.copytree(src / "inputs", dst / "inputs")
    shutil.copy(src / "brand.yaml", dst / "brand.yaml")
    return dst


def _validate(root):
    return validate_brand(get_brand(root.name, root.parent))


def _edit_yaml(root, change):
    cfg = yaml.safe_load((root / "brand.yaml").read_text(encoding="utf-8"))
    change(cfg)
    (root / "brand.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")


@pytest.mark.parametrize("slug", ["brewbloom", "frostleaf"])
def test_every_brand_is_valid(slug):
    report = validate_brand(get_brand(slug))
    assert report.ok, report.errors


def test_copy_is_valid_but_warns_about_missing_evaluation(brand_copy):
    report = _validate(brand_copy)
    assert report.ok and len(report.warnings) == 2


def test_missing_table_is_reported(brand_copy):
    (brand_copy / "inputs/model_outputs/model_fit.csv").unlink()
    assert "missing inputs/model_outputs/model_fit.csv" in _validate(brand_copy).errors


def test_missing_column_is_reported(brand_copy):
    path = brand_copy / "inputs/model_outputs/weekly_input.csv"
    pd.read_csv(path).drop(columns="spend_influencer").to_csv(path, index=False)
    assert any("spend_influencer" in e for e in _validate(brand_copy).errors)


def test_channel_not_in_config_is_reported(brand_copy):
    _edit_yaml(brand_copy, lambda cfg: cfg["channels"].pop("influencer"))
    errors = _validate(brand_copy).errors
    assert any("channel_summary.csv channels not in brand.yaml: influencer" in e for e in errors)


def test_market_mismatch_is_reported(brand_copy):
    _edit_yaml(brand_copy, lambda cfg: cfg["markets"].update({"Midwest": 1.0}))
    assert any("markets missing: Midwest" in e for e in _validate(brand_copy).errors)


def test_bad_config_values_are_reported(brand_copy):
    def change(cfg):
        cfg["trusted_spend_range"] = [1.2, 1.5]
        del cfg["currency_word"]
    _edit_yaml(brand_copy, change)
    errors = _validate(brand_copy).errors
    assert any("currency_word" in e for e in errors) and any("trusted_spend_range" in e for e in errors)


def test_wrong_model_version_is_reported(brand_copy):
    _edit_yaml(brand_copy, lambda cfg: cfg.update(model_version="frostleaf_v2"))
    assert any("frostleaf_v1" in e and "frostleaf_v2" in e for e in _validate(brand_copy).errors)
