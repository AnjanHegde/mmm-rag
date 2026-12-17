import numpy as np
import pytest

from mmm_rag.ingest.documents import load_chunks
from mmm_rag.retrieval.embedders import HashingEmbedder
from mmm_rag.retrieval.evaluate import evaluate, first_hit_rank, load_questions, score
from mmm_rag.retrieval.retriever import Retriever, StaleIndexError, channel_synonyms, expand_query
from mmm_rag.retrieval.stores import BM25Index, NumpyVectorStore, reciprocal_rank_fusion, tokenize


@pytest.fixture(scope="module")
def chunks():
    return load_chunks()


@pytest.fixture(scope="module")
def retriever(chunks):
    return Retriever(chunks, HashingEmbedder())


# ---------------------------------------------------------------- building blocks

def test_tokenize_drops_stopwords_and_punctuation():
    assert tokenize("What is the mROI of OOH?") == ["mroi", "ooh"]


def test_rrf_rewards_items_ranked_high_in_both_lists():
    fused = [i for i, _ in reciprocal_rank_fusion([[1, 2, 3], [2, 1, 4]])]
    assert set(fused[:2]) == {1, 2} and fused[-1] in {3, 4}


def test_rrf_score_formula():
    fused = dict(reciprocal_rank_fusion([[7], [7]], k=60))
    assert fused[7] == pytest.approx(2 / 61)


def test_numpy_store_returns_exact_nearest_neighbour():
    vectors = np.eye(3)
    store = NumpyVectorStore(vectors)
    assert store.search(np.array([0, 1, 0]), k=1)[0][0] == 1


def test_numpy_store_respects_allowed_mask():
    store = NumpyVectorStore(np.eye(3))
    hits = store.search(np.array([1, 0, 0]), k=3, allowed=np.array([False, True, True]))
    assert [i for i, _ in hits] == [1, 2]


def test_bm25_matches_exact_jargon(chunks):
    hits = BM25Index([c.text for c in chunks]).search("adstock decay carryover", k=3)
    titles = [chunks[i].title for i, _ in hits]
    assert "Media transformations" in titles


# ---------------------------------------------------------------- retriever

@pytest.mark.parametrize("mode", ["bm25", "dense", "hybrid"])
def test_search_returns_ranked_results(retriever, mode):
    results = retriever.search("Which channel has the highest ROI?", k=5, mode=mode)
    assert [r.rank for r in results] == list(range(1, len(results) + 1))
    assert 0 < len(results) <= 5


def test_hybrid_tracks_both_rankings(retriever):
    results = retriever.search("Should we cut Print?", k=5, mode="hybrid")
    assert any(r.dense_rank for r in results) and any(r.bm25_rank for r in results)


def test_filters_limit_results(retriever):
    results = retriever.search("ROI", k=10, filters={"doc_type": "caveats_faq"})
    assert results and all(r.chunk.doc_type == "caveats_faq" for r in results)


def test_filters_accept_lists(retriever):
    results = retriever.search("ROI", k=10, filters={"doc_type": ["deck", "model_card"]})
    assert {r.chunk.doc_type for r in results} <= {"deck", "model_card"}


def test_unknown_mode_is_rejected(retriever):
    with pytest.raises(ValueError):
        retriever.search("x", mode="fuzzy")


def test_expand_query_adds_channel_names():
    assert expand_query("Should we stop spending on newspaper ads?").endswith(" print")
    assert expand_query("Billboards or Facebook?") == "Billboards or Facebook? meta ooh"


def test_expand_query_leaves_other_queries_unchanged():
    assert expand_query("What is the ROI of Print?") == "What is the ROI of Print?"


def test_synonyms_come_from_each_channels_aliases():
    cfg = {"channels": {"retail": {"label": "Retail", "aliases": ["Amazon", "flipkart"]}, "tv": {"label": "TV"}}}
    synonyms = channel_synonyms(cfg)
    assert synonyms == {"amazon": "retail", "flipkart": "retail"}
    assert expand_query("Is Amazon worth it?", synonyms) == "Is Amazon worth it? retail"
    assert expand_query("Should we cut newspapers?", synonyms) == "Should we cut newspapers?"


def test_everyday_channel_words_find_the_channel(retriever):
    results = retriever.search("Should we stop spending on newspaper ads?", k=3, mode="bm25")
    assert results[0].chunk.title == "Should we cut Print?"


def test_index_round_trip(chunks, retriever, tmp_path):
    retriever.save(tmp_path)
    loaded = Retriever.load(chunks, HashingEmbedder(), tmp_path)
    assert np.allclose(loaded.vectors, retriever.vectors)


def test_index_detects_changed_chunks(chunks, retriever, tmp_path):
    retriever.save(tmp_path)
    changed = chunks[:-1]
    with pytest.raises(StaleIndexError):
        Retriever.load(changed, HashingEmbedder(), tmp_path)


def test_index_detects_different_embedder(chunks, retriever, tmp_path):
    retriever.save(tmp_path)
    with pytest.raises(StaleIndexError):
        Retriever.load(chunks, HashingEmbedder(dim=256), tmp_path)


# ---------------------------------------------------------------- evaluation

def test_every_eval_reference_resolves(chunks):
    questions = load_questions(chunks)
    assert len(questions) >= 20
    assert all(q.relevant for q in questions)


def test_metrics():
    assert first_hit_rank(["a", "b", "c"], {"c"}) == 3
    assert first_hit_rank(["a"], {"z"}) is None
    m = score([1, 3, None, 2])
    assert m["hit@1"] == 0.25 and m["hit@3"] == 0.75
    assert m["mrr"] == pytest.approx((1 + 1 / 3 + 1 / 2) / 4)


def test_bm25_baseline_does_not_regress(chunks, retriever):
    metrics, _ = evaluate(retriever, load_questions(chunks))
    assert metrics["bm25"]["hit@5"] >= 0.85
