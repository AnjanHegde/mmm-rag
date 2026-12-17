import numpy as np
import pytest

from mmm_rag.brand import get_brand, is_synthetic, list_brands
from mmm_rag.data.generate import generate


@pytest.fixture(scope="module", params=[s for s in list_brands() if is_synthetic(get_brand(s))])
def cfg(request):
    """Each synthetic brand's configuration; every test here runs once per brand."""
    return get_brand(request.param).config


@pytest.fixture(scope="module")
def out(cfg):
    return generate(cfg)


def test_shapes(cfg, out):
    n_rows = cfg["calendar"]["n_weeks"] * len(cfg["markets"])
    assert len(out["weekly_input"]) == n_rows
    assert out["weekly_input"][["week", "market"]].duplicated().sum() == 0


def test_contributions_sum_to_sales(out):
    totals = out["contributions_weekly"].groupby(["week", "market"])["contribution"].sum()
    sales = out["weekly_input"].set_index(["week", "market"])["sales"]
    assert np.allclose(totals.loc[sales.index].to_numpy(), sales.to_numpy())


def test_spend_is_non_negative(out):
    spend_cols = [c for c in out["weekly_input"] if c.startswith("spend_")]
    assert (out["weekly_input"][spend_cols] >= 0).all().all()


def test_national_roi_matches_ground_truth(cfg, out):
    s = out["channel_summary"]
    full = s[(s.period == "FULL") & (s.market == "ALL")].set_index("channel")
    for ch, c in cfg["channels"].items():
        assert full.loc[ch, "roi"] == pytest.approx(c["true_roi"], rel=1e-9)


def test_roi_is_contribution_over_spend(out):
    s = out["channel_summary"]
    assert np.allclose(s["roi"], s["contribution"] / s["spend"])


def test_credible_interval_brackets_roi(out):
    s = out["channel_summary"]
    assert (s["roi_lower"] < s["roi"]).all() and (s["roi"] < s["roi_upper"]).all()


def test_mroi_below_roi_under_saturation(out):
    s = out["channel_summary"]
    full = s[(s.period == "FULL") & (s.market == "ALL")]
    assert (full["mroi"] < full["roi"]).all()


def test_media_shares_sum_to_one(out):
    s = out["channel_summary"]
    shares = s.groupby(["period", "market"])["share_of_media_contribution"].sum()
    assert np.allclose(shares, 1.0)


def test_budget_keeps_total_and_improves_contribution(out):
    b = out["budget_scenarios"]
    assert b["optimal_spend"].sum() == pytest.approx(b["current_spend"].sum(), rel=1e-6)
    assert b["optimal_contribution"].sum() >= b["current_contribution"].sum()
    assert out["ground_truth"]["optimizer_success"]


def test_response_curve_at_current_spend_matches_summary(out):
    c = out["response_curves"]
    s = out["channel_summary"]
    at_one = c[(c.spend_multiplier == 1.0) & (c.market == "ALL")].set_index("channel")["contribution"]
    full = s[(s.period == "FULL") & (s.market == "ALL")].set_index("channel")["contribution"]
    assert np.allclose(at_one.loc[full.index], full)


def test_generation_is_reproducible(cfg, out):
    again = generate(cfg)
    assert again["weekly_input"].equals(out["weekly_input"])
