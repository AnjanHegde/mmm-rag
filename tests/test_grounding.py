import pytest

from mmm_rag.agent.grounding import extract_numbers, unsupported_numbers

EVIDENCE = ["| tv | 1.8244 | 0.2581 | 6280.7652 |", "mROI 1.1524, budget +3.2%"]


@pytest.mark.parametrize("answer", [
    "TV ROI is 1.82.", "TV ROI is 1.8.", "Media drives 25.8% of sales.", "TV contributed ₹6,281 lakh.",
    "mROI is 1.15.", "Reallocation adds +3.2%.", "TV ROI is 1.8244.",
])
def test_rounded_evidence_is_supported(answer):
    assert unsupported_numbers(answer, EVIDENCE) == []


@pytest.mark.parametrize("answer,bad", [
    ("TV ROI is 2.40.", "2.40"), ("Media drives 31% of sales.", "31"), ("TV contributed ₹7,000 lakh.", "7,000"),
    ("TV ROI is 1.83.", "1.83"),
])
def test_invented_numbers_are_flagged(answer, bad):
    assert unsupported_numbers(answer, EVIDENCE) == [bad]


def test_citation_markers_and_small_counts_are_ignored():
    assert unsupported_numbers("Two of 3 channels [1] [2, 3] look weak, see 4 caveats.", []) == []


def test_negative_numbers_match_by_size():
    assert unsupported_numbers("Price cost −2,058 lakh.", ["-2057.9492"]) == []


def test_extract_numbers_handles_commas_and_signs():
    tokens = [t for t, _, _ in extract_numbers("+20% and -10%, ₹1,234.5 lakh")]
    assert tokens == ["+20", "-10", "1,234.5"]
