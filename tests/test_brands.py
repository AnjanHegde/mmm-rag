"""Checks every brand under brands/: inputs, committed generated files and evaluation sets.

Each test runs once per brand folder, so a new brand is covered as soon as it has a brand.yaml. Checks of
generated files apply only to synthetic brands, whose inputs the project rebuilds itself.
"""

import re

import numpy as np
import pytest
import yaml
from pptx import Presentation

from mmm_rag.brand import get_brand, is_synthetic, list_brands
from mmm_rag.data.generate import generate, write_outputs
from mmm_rag.docs.build_deck import build_deck, deck_path
from mmm_rag.docs.build_docs import build_docs
from mmm_rag.docs.facts import build_facts, story_problems
from mmm_rag.eval.golden import CATEGORIES, load_golden
from mmm_rag.ingest.documents import build_chunks, load_chunks
from mmm_rag.ingest.structured import build_database
from mmm_rag.retrieval.embedders import HashingEmbedder
from mmm_rag.retrieval.evaluate import evaluate, load_questions
from mmm_rag.retrieval.retriever import Retriever, channel_synonyms
from mmm_rag.validate import validate_brand

BRANDS = list_brands()
SYNTHETIC = [s for s in BRANDS if is_synthetic(get_brand(s))]
ROI_SQL = re.compile(r"^SELECT roi FROM v_channel_roi WHERE channel = '(\w+)'$")


@pytest.fixture(scope="module", params=BRANDS)
def brand(request):
    return get_brand(request.param)


@pytest.fixture(scope="module", params=SYNTHETIC)
def synthetic(request):
    return get_brand(request.param)


@pytest.fixture(scope="module")
def chunks(brand, tmp_path_factory):
    return build_chunks(brand.docs_dir, tmp_path_factory.mktemp("chunks") / "chunks.jsonl", brand)


@pytest.fixture(scope="module")
def golden(brand, tmp_path_factory):
    if not brand.golden_path.exists():
        pytest.skip(f"{brand.slug} has no golden set")
    db = build_database(brand.outputs_dir, tmp_path_factory.mktemp("db") / "mmm.duckdb", brand.config)
    return {i.id: i for i in load_golden(brand=brand, db_path=db)}


def _with_specs(brand, golden):
    """(item, number spec as written in the YAML, its computed expected value) for every expected number."""
    raw = yaml.safe_load(brand.golden_path.read_text(encoding="utf-8"))["questions"]
    for q in raw:
        for spec, expected in zip(q.get("expect_numbers", []), golden[q["id"]].expected_numbers):
            yield golden[q["id"]], spec, expected.value


# ---------------------------------------------------------------- inputs and committed files

def test_inputs_are_valid(brand):
    report = validate_brand(brand)
    assert report.ok, report.errors


def test_committed_chunks_are_current(brand, chunks):
    assert brand.chunks_path.exists(), f"chunks missing; run python -m mmm_rag.ingest.build --brand {brand.slug}"
    committed = load_chunks(brand.chunks_path)
    assert [(c.chunk_id, c.text) for c in committed] == [(c.chunk_id, c.text) for c in chunks], \
        f"chunks are stale; run python -m mmm_rag.ingest.build --brand {brand.slug}"


def test_committed_model_outputs_are_current(synthetic, tmp_path):
    write_outputs(generate(synthetic.config), tmp_path)
    for path in sorted(tmp_path.iterdir()):
        committed = synthetic.outputs_dir / path.name
        assert committed.read_bytes() == path.read_bytes(), \
            f"{path.name} is stale; run python -m mmm_rag.data.generate --brand {synthetic.slug}"


def test_storyline_holds(synthetic):
    assert story_problems(build_facts(brand=synthetic)) == []


def test_committed_docs_are_current(synthetic, tmp_path):
    for p in build_docs(build_facts(brand=synthetic), tmp_path, synthetic):
        committed = synthetic.docs_dir / p.name
        assert committed.read_text(encoding="utf-8") == p.read_text(encoding="utf-8"), \
            f"{p.name} is stale; run python -m mmm_rag.docs.build --brand {synthetic.slug}"


def test_committed_deck_is_current(synthetic, tmp_path):
    # The .pptx embeds chart workbooks with timestamps, so compare the text and chart values instead of bytes
    def content(path):
        out = []
        for slide in Presentation(path).slides:
            out.append(slide.notes_slide.notes_text_frame.text)
            for shape in slide.shapes:
                if shape.has_text_frame:
                    out.append(shape.text_frame.text)
                if shape.has_chart:
                    out += [f"{s.name}: {np.round(s.values, 4).tolist()}" for s in shape.chart.plots[0].series]
        return out

    fresh = build_deck(build_facts(brand=synthetic), tmp_path / "deck.pptx", synthetic)
    assert content(deck_path(synthetic)) == content(fresh), \
        f"deck is stale; run python -m mmm_rag.docs.build --brand {synthetic.slug}"


# ---------------------------------------------------------------- evaluation sets

def test_golden_set_covers_every_category(golden):
    assert len(golden) >= 30
    assert {i.category for i in golden.values()} == set(CATEGORIES)


def test_golden_follow_ups_follow_their_parent(golden):
    ids = list(golden)
    for item in golden.values():
        if item.follow_up_of:
            assert ids[ids.index(item.id) - 1] == item.follow_up_of


def test_golden_roi_lookups_match_ground_truth(brand, golden):
    if not is_synthetic(brand):
        pytest.skip("ground truth is known only for synthetic brands")
    checked = 0
    for _, spec, value in _with_specs(brand, golden):
        if m := ROI_SQL.match(spec.get("sql", "")):
            assert value == pytest.approx(brand.config["channels"][m[1]]["true_roi"], abs=1e-4)
            checked += 1
    assert checked >= 2


def test_golden_what_ifs_have_the_right_sign(brand, golden):
    for item, spec, value in _with_specs(brand, golden):
        if "simulate" in spec:
            change = sum(c["change_pct"] for c in spec["simulate"])
            assert np.sign(value) == np.sign(change), item.id


def test_retrieval_set_references_resolve(brand, chunks):
    if not brand.retrieval_set_path.exists():
        pytest.skip(f"{brand.slug} has no retrieval set")
    questions = load_questions(chunks, brand.retrieval_set_path)
    assert len(questions) >= 20
    assert all(q.relevant for q in questions)


def test_bm25_baseline_does_not_regress(brand, chunks):
    if not brand.retrieval_set_path.exists():
        pytest.skip(f"{brand.slug} has no retrieval set")
    retriever = Retriever(chunks, HashingEmbedder(), synonyms=channel_synonyms(brand.config))
    metrics, _ = evaluate(retriever, load_questions(chunks, brand.retrieval_set_path))
    assert metrics["bm25"]["hit@5"] >= 0.85
