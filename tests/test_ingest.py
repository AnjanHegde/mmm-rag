import duckdb
import pandas as pd
import pytest

from mmm_rag.brand import get_brand
from mmm_rag.data.generate import load_config
from mmm_rag.ingest.documents import build_chunks, load_chunks, parse_deck
from mmm_rag.ingest.structured import TABLES, VIEWS, build_database, catalog, describe_schema

BRAND = get_brand("brewbloom")
DEFAULT_OUTPUT, SOURCE_DIR, CHUNKS_PATH = BRAND.outputs_dir, BRAND.docs_dir, BRAND.chunks_path


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    path = build_database(db_path=tmp_path_factory.mktemp("db") / "mmm.duckdb")
    con = duckdb.connect(str(path), read_only=True)
    yield con, path
    con.close()


@pytest.fixture(scope="module")
def chunks(tmp_path_factory):
    return build_chunks(out_path=tmp_path_factory.mktemp("chunks") / "chunks.jsonl")


# ---------------------------------------------------------------- structured

def test_tables_match_csv_row_counts(db):
    con, _ = db
    for table in TABLES:
        expected = len(pd.read_csv(DEFAULT_OUTPUT / f"{table}.csv"))
        assert con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == expected


def test_channel_roi_view_returns_true_roi(db):
    con, _ = db
    rows = dict(con.execute("SELECT channel, roi FROM v_channel_roi").fetchall())
    for ch, c in load_config()["channels"].items():
        assert rows[ch] == pytest.approx(c["true_roi"], abs=1e-4)


def test_views_have_expected_shape(db):
    con, _ = db
    assert con.execute("SELECT count(*) FROM v_roi_by_market").fetchone()[0] == 6 * 4
    assert con.execute("SELECT count(DISTINCT year) FROM v_roi_by_year").fetchone()[0] == 2


def test_every_column_is_described(db):
    con, _ = db
    missing = con.execute(
        "SELECT object_name, column_name FROM schema_catalog "
        "WHERE column_name IS NOT NULL AND (description IS NULL OR description = '')").fetchall()
    assert missing == []
    described = {r[0] for r in con.execute("SELECT DISTINCT object_name FROM schema_catalog").fetchall()}
    assert described == set(TABLES) | set(VIEWS)


def test_describe_schema_mentions_every_object(db):
    _, path = db
    text = describe_schema(path)
    for name in TABLES + list(VIEWS):
        assert f"`{name}`" in text


def test_catalog_uses_the_brands_own_terms():
    cfg = load_config()
    cfg.update(currency_unit="USD thousand", markets={"Coast": 1.0, "Inland": 1.0}, model_version="other_v2")
    cfg["channels"] = {"tv": {"label": "TV"}, "radio": {"label": "Radio"}}
    described = catalog(cfg, ["2023"])
    weekly = described["weekly_input"][1]
    assert weekly["spend_radio"] == "Radio media spend in USD thousand for the week"
    assert weekly["market"] == "Market: Coast or Inland"
    summary = described["channel_summary"][1]
    assert summary["period"] == "'2023' or 'FULL' (whole model period)"
    assert summary["channel"] == "Media channel code: tv, radio"
    assert "other_v2" in summary["model_version"]


def test_undescribed_column_is_reported(tmp_path):
    import shutil
    csv_dir = tmp_path / "csv"
    shutil.copytree(DEFAULT_OUTPUT, csv_dir)
    weekly = pd.read_csv(csv_dir / "weekly_input.csv").assign(weather_index=1.0)
    weekly.to_csv(csv_dir / "weekly_input.csv", index=False)
    with pytest.raises(ValueError, match="weekly_input.weather_index has no description"):
        build_database(csv_dir, tmp_path / "x.duckdb")
    cfg = load_config()
    cfg["control_descriptions"] = {"weather_index": "Temperature relative to normal"}
    build_database(csv_dir, tmp_path / "y.duckdb", cfg)


# ---------------------------------------------------------------- documents

def test_one_chunk_per_slide(chunks):
    deck = [c for c in chunks if c.doc_type == "deck"]
    assert [c.slide_no for c in deck] == list(range(1, 13))


def test_chunks_have_complete_metadata(chunks):
    cfg = load_config()
    for c in chunks:
        assert c.chunk_id and c.source_file and c.title and c.locator and c.section_path
        assert c.brand == cfg["brand"] and c.model_version == cfg["model_version"]
        assert c.text.startswith(c.section_path[0])


def test_chunk_ids_are_unique(chunks):
    assert len({c.chunk_id for c in chunks}) == len(chunks)


def test_chunks_fit_embedding_window(chunks):
    assert max(len(c.text) for c in chunks) <= 2400


def test_footer_is_excluded(chunks):
    assert not any("Synthetic data" in c.text and c.doc_type == "deck" and c.slide_no > 1 for c in chunks)


def test_deck_chart_numbers_match_data(chunks):
    roi = pd.read_csv(DEFAULT_OUTPUT / "channel_summary.csv").query("period == 'FULL' and market == 'ALL'")
    slide5 = next(c for c in chunks if c.slide_no == 5)
    assert "Chart data:" in slide5.text
    for _, r in roi.iterrows():
        assert f"| {r.channel_label} | {round(r.roi, 2):g} |" in slide5.text


def test_speaker_notes_are_included(chunks):
    deck = [c for c in chunks if c.doc_type == "deck"]
    assert all("Speaker notes:" in c.text for c in deck)


def test_each_faq_question_is_its_own_chunk(chunks):
    md = (SOURCE_DIR / "caveats_faq.md").read_text(encoding="utf-8")
    questions = [line.strip("*") for line in md.splitlines() if line.startswith("**") and line.endswith("?**")]
    faq_titles = {c.title for c in chunks if c.doc_type == "caveats_faq"}
    assert questions and set(questions) <= faq_titles


def test_parse_deck_reads_titles():
    slides = parse_deck(SOURCE_DIR / "brewbloom_mmm_readout.pptx")
    assert slides[0]["title"].startswith("Brewbloom")
    assert slides[10]["title"] == "Recommendations"


def test_rebuild_is_identical(chunks, tmp_path):
    again = build_chunks(out_path=tmp_path / "again.jsonl")
    assert [(c.chunk_id, c.text) for c in again] == [(c.chunk_id, c.text) for c in chunks]


def test_committed_chunks_are_current(chunks):
    assert CHUNKS_PATH.exists(), "chunks missing; run python -m mmm_rag.ingest.build"
    committed = load_chunks(CHUNKS_PATH)
    assert [(c.chunk_id, c.text) for c in committed] == [(c.chunk_id, c.text) for c in chunks], \
        "chunks are stale; run python -m mmm_rag.ingest.build"
