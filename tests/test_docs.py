import numpy as np
import pytest
from pptx import Presentation

from mmm_rag.brand import get_brand
from mmm_rag.docs.build_deck import build_deck, deck_path
from mmm_rag.docs.build_docs import build_docs
from mmm_rag.docs.facts import build_facts, money_formatter, pct, ratio, story_problems

BRAND = get_brand("brewbloom")
SOURCE_DIR = BRAND.docs_dir
DECK_PATH = deck_path(BRAND)


@pytest.fixture(scope="module")
def facts():
    return build_facts()


@pytest.fixture(scope="module")
def deck(facts, tmp_path_factory):
    return Presentation(build_deck(facts, tmp_path_factory.mktemp("deck") / "deck.pptx"))


def _charts(prs):
    return {i: shape.chart for i, slide in enumerate(prs.slides, start=1)
            for shape in slide.shapes if shape.has_chart}


def _slide_text(slide):
    parts = []
    for shape in slide.shapes:
        if shape.has_text_frame:
            parts.append(shape.text_frame.text)
        if shape.has_table:
            parts += [c.text for row in shape.table.rows for c in row.cells]
    return "\n".join(parts)


def _series(chart, name=None):
    series = chart.plots[0].series
    s = series[0] if name is None else next(x for x in series if x.name == name)
    return np.array(s.values)


def test_deck_has_twelve_slides_with_notes(deck):
    assert len(deck.slides) == 12
    for slide in deck.slides:
        assert len(slide.notes_slide.notes_text_frame.text) > 100


def test_every_content_chart_is_native(deck):
    assert sorted(_charts(deck)) == list(range(3, 11))


def test_media_contribution_chart_matches_data(deck, facts):
    values = _series(_charts(deck)[4])
    expected = [facts["channels"][c]["contribution"] for c in facts["media"]]
    assert np.allclose(values, expected, atol=0.05)


def test_roi_chart_matches_data(deck, facts):
    values = _series(_charts(deck)[5])
    expected = [facts["channels"][c]["roi"] for c in facts["by_roi"]]
    assert np.allclose(values, expected, atol=0.005)


def test_mroi_chart_matches_data(deck, facts):
    values = _series(_charts(deck)[6], "mROI (next rupee)")
    expected = [facts["channels"][c]["mroi"] for c in facts["by_roi"]]
    assert np.allclose(values, expected, atol=0.005)


def test_market_chart_matches_data(deck, facts):
    chart = _charts(deck)[7]
    for m in facts["markets"]:
        assert np.allclose(_series(chart, m), facts["roi_by_market"][m].to_numpy(), atol=0.005)


def test_budget_chart_matches_data(deck, facts):
    chart = _charts(deck)[10]
    b = facts["budget"]
    assert np.allclose(_series(chart, "Optimal spend"), b.optimal_spend.to_numpy(), atol=0.05)
    assert _series(chart, "Optimal spend").sum() == pytest.approx(_series(chart, "Current spend").sum(), rel=1e-3)


def test_exec_summary_numbers(deck, facts):
    text = _slide_text(deck.slides[1])
    assert pct(facts["media_share_of_sales"]) in text
    assert ratio(facts["channels"][facts["by_roi"][0]]["roi"]) in text
    assert pct(facts["budget_uplift_pct"], signed=True) in text


def test_roi_table_shows_intervals(deck, facts):
    text = _slide_text(deck.slides[4])
    for c in facts["media"]:
        ch = facts["channels"][c]
        assert f"{ratio(ch['roi_lower'])} – {ratio(ch['roi_upper'])}" in text


def test_docs_mention_key_facts(facts, tmp_path):
    paths = {p.stem: p.read_text(encoding="utf-8") for p in build_docs(facts, tmp_path)}
    top = facts["channels"][facts["by_roi"][0]]
    assert ratio(top["roi"]) in paths["model_card"]
    assert facts["price_hike_date"] in paths["caveats_faq"]
    for ch in facts["config"]["channels"]:
        assert f"spend_{ch}" in paths["variable_dictionary"]


def test_committed_docs_are_current(facts, tmp_path):
    for p in build_docs(facts, tmp_path):
        committed = SOURCE_DIR / p.name
        assert committed.exists(), f"{p.name} missing; run python -m mmm_rag.docs.build"
        assert committed.read_text(encoding="utf-8") == p.read_text(encoding="utf-8"), \
            f"{p.name} is stale; run python -m mmm_rag.docs.build"


def test_committed_deck_is_current(facts):
    assert DECK_PATH.exists(), "deck missing; run python -m mmm_rag.docs.build"
    values = _series(_charts(Presentation(DECK_PATH))[5])
    expected = [facts["channels"][c]["roi"] for c in facts["by_roi"]]
    assert np.allclose(values, expected, atol=0.005), "deck is stale; run python -m mmm_rag.docs.build"


def test_money_is_written_in_the_brands_currency():
    assert money_formatter({"currency_unit": "INR lakh", "currency_symbol": "₹"})(1234.4) == "₹1,234 lakh"
    assert money_formatter({"currency_unit": "USD thousand", "currency_symbol": "$"})(-67.2) == "-$67 thousand"
    assert money_formatter({"currency_unit": "EUR", "currency_symbol": "€"})(5) == "€5"


def test_brewbloom_storyline_holds(facts):
    assert story_problems(facts) == []


def test_false_storyline_claim_stops_the_build(facts, tmp_path):
    reordered = {**facts, "by_contrib": facts["by_contrib"][::-1]}   # smallest channel posing as the largest
    assert any("largest budget" in p for p in story_problems(reordered))
    with pytest.raises(ValueError, match="storyline does not hold"):
        build_deck(reordered, tmp_path / "deck.pptx")
    with pytest.raises(ValueError, match="storyline does not hold"):
        build_docs(reordered, tmp_path)


def test_second_brand_documents_use_its_own_words(tmp_path):
    brand = get_brand("frostleaf")
    f = build_facts(brand=brand)
    prs = Presentation(build_deck(f, tmp_path / "deck.pptx", brand))
    text = "\n".join(_slide_text(s) + s.notes_slide.notes_text_frame.text for s in prs.slides)
    text += "\n".join(p.read_text(encoding="utf-8") for p in build_docs(f, tmp_path, brand))
    for word in ["Frostleaf", "$", "thousand", "dollar", "Retail media", "Northeast", "summer"]:
        assert word in text
    for word in ["Brewbloom", "₹", "lakh", "rupee", "Print", "OOH", "North,", "winter", "coffee"]:
        assert word not in text, word
