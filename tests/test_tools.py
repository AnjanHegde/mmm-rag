import duckdb
import pytest

from mmm_rag.ingest.documents import load_chunks
from mmm_rag.ingest.structured import build_database
from mmm_rag.retrieval.embedders import HashingEmbedder
from mmm_rag.retrieval.retriever import Retriever
from mmm_rag.tools.base import ToolResult, format_value, markdown_table
from mmm_rag.tools.registry import ToolRegistry
from mmm_rag.tools.simulator import SpendSimulator
from mmm_rag.tools.sql import MAX_ROWS, SQLTool


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    return build_database(db_path=tmp_path_factory.mktemp("db") / "mmm.duckdb")


@pytest.fixture(scope="module")
def sql(db_path):
    return SQLTool(db_path)


@pytest.fixture(scope="module")
def sim(db_path):
    return SpendSimulator(db_path)


@pytest.fixture(scope="module")
def truth(db_path):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        roi = con.execute("SELECT channel, spend, contribution, mroi FROM v_channel_roi").df().set_index("channel")
        budget = con.execute("SELECT * FROM budget_scenarios").df().set_index("channel")
        market = con.execute("SELECT channel, market, contribution FROM v_roi_by_market").df()
    finally:
        con.close()
    return roi, budget, market


@pytest.fixture(scope="module")
def registry(db_path):
    return ToolRegistry(Retriever(load_chunks(), HashingEmbedder()), db_path)


# ---------------------------------------------------------------- SQL tool

def test_select_returns_table_and_cites_query(sql):
    r = sql.run("SELECT channel, roi FROM v_channel_roi WHERE channel = 'tv'")
    assert r.ok and "| tv | 1.80 |" in r.content
    assert r.citations[0].source == "duckdb" and "v_channel_roi" in r.citations[0].locator


def test_cte_is_allowed(sql):
    assert sql.run("WITH t AS (SELECT * FROM v_channel_roi) SELECT count(*) AS n FROM t").ok


@pytest.mark.parametrize("bad", [
    "DROP TABLE weekly_input",
    "DELETE FROM channel_summary",
    "UPDATE channel_summary SET roi = 99",
    "INSERT INTO model_fit VALUES ('X', 1, 1, 1, 'v')",
    "CREATE TABLE x AS SELECT 1",
    "SELECT 1; DROP TABLE weekly_input",
    "COPY weekly_input TO 'stolen.csv'",
    "ATTACH 'other.db'",
    "SET enable_external_access = true",
    "PRAGMA database_list",
    "INSTALL httpfs",
])
def test_non_select_statements_are_blocked(sql, bad):
    r = sql.run(bad)
    assert not r.ok and r.content.startswith("ERROR")


def test_file_access_is_blocked(sql, tmp_path):
    secret = tmp_path / "secret.csv"
    secret.write_text("password\nhunter2\n")
    r = sql.run(f"SELECT * FROM read_csv('{secret.as_posix()}')")
    assert not r.ok and "hunter2" not in r.content


def test_database_is_unchanged_after_attacks(sql):
    sql.run("DROP TABLE weekly_input")
    assert sql.run("SELECT count(*) AS n FROM weekly_input").ok


def test_errors_are_returned_not_raised(sql):
    r = sql.run("SELECT roi_2025 FROM v_channel_roi")
    assert not r.ok and "roi_2025" in r.content


def test_empty_result_gives_a_hint(sql):
    r = sql.run("SELECT * FROM channel_summary WHERE market = 'Mars'")
    assert r.ok and "no rows" in r.content


def test_row_cap(sql):
    r = sql.run("SELECT * FROM contributions_weekly")
    assert r.ok and f"first {MAX_ROWS} rows" in r.content
    assert r.content.count("\n|") <= MAX_ROWS + 2


def test_description_contains_schema_and_rules(sql):
    d = sql.description()
    assert "v_channel_roi" in d and "period = 'FULL'" in d and "mroi" in d


# ---------------------------------------------------------------- simulator

def test_zero_change_reproduces_actual_contribution(sim, truth):
    roi, _, _ = truth
    for ch in sim.channels:
        spend, contrib = sim.contribution(ch, "ALL", 1.0)
        assert spend == pytest.approx(roi.loc[ch, "spend"], rel=1e-4)
        assert contrib == pytest.approx(roi.loc[ch, "contribution"], rel=1e-4)


def test_market_contribution_matches(sim, truth):
    _, _, market = truth
    for r in market.itertuples():
        assert sim.contribution(r.channel, r.market, 1.0)[1] == pytest.approx(r.contribution, rel=1e-4)


def test_one_percent_increase_matches_mroi(sim, truth):
    roi, _, _ = truth
    for ch in sim.channels:
        s0, c0 = sim.contribution(ch, "ALL", 1.0)
        s1, c1 = sim.contribution(ch, "ALL", 1.01)
        assert (c1 - c0) / (s1 - s0) == pytest.approx(roi.loc[ch, "mroi"], rel=1e-3)


def test_optimal_plan_reproduces_optimizer(sim, truth):
    _, budget, _ = truth
    changes = [{"channel": ch, "change_pct": budget.loc[ch, "change_pct"]} for ch in sim.channels]
    r = sim.run(changes)
    assert r.ok
    new_total = sum(sim.contribution(ch, "ALL", 1 + budget.loc[ch, "change_pct"] / 100)[1] for ch in sim.channels)
    assert new_total == pytest.approx(budget.optimal_contribution.sum(), rel=1e-4)
    assert "pure reallocation" in r.content


def test_run_reports_net_change_and_citation(sim):
    r = sim.run([{"channel": "search", "change_pct": 20}])
    assert r.ok and "Incremental ROI" in r.content and r.citations[0].source == "simulator"


@pytest.mark.parametrize("pct", [51, -51, 100, -100])
def test_outside_trusted_range_is_refused(sim, pct):
    r = sim.run([{"channel": "tv", "change_pct": pct}])
    assert not r.ok and "trusted range" in r.content


@pytest.mark.parametrize("pct", [50, -50])
def test_range_edges_are_allowed(sim, pct):
    assert sim.run([{"channel": "tv", "change_pct": pct}]).ok


@pytest.mark.parametrize("changes,market,message", [
    ([{"channel": "radio", "change_pct": 10}], "ALL", "unknown channel"),
    ([{"channel": "tv", "change_pct": "lots"}], "ALL", "must be a number"),
    ([{"channel": "tv", "change_pct": 5}, {"channel": "TV", "change_pct": 5}], "ALL", "more than once"),
    ([{"channel": "tv", "change_pct": 5}], "Central", "unknown market"),
    ([], "ALL", "no changes"),
])
def test_invalid_input_is_explained(sim, changes, market, message):
    r = sim.run(changes, market)
    assert not r.ok and message in r.content


def test_single_market_simulation(sim):
    r = sim.run([{"channel": "tv", "change_pct": 10}], market="East")
    assert r.ok and "Market: East" in r.content


# ---------------------------------------------------------------- doc search and registry

def test_doc_search_returns_citations(registry):
    r = registry.call("search_docs", {"query": "Should we cut Print?"})
    assert r.ok and r.citations
    assert all(c.chunk_id for c in r.citations)


def test_doc_search_filter(registry):
    r = registry.call("search_docs", {"query": "ROI", "doc_type": "caveats_faq"})
    assert r.ok and all(c.source == "caveats_faq.md" for c in r.citations)


def test_doc_search_rejects_unknown_doc_type(registry):
    assert not registry.call("search_docs", {"query": "ROI", "doc_type": "emails"}).ok


def test_registry_lists_four_tools_with_schemas(registry):
    specs = registry.specs()
    assert {s["name"] for s in specs} == {"query_mmm_data", "simulate_spend", "search_docs", "plot_data"}
    for s in specs:
        assert s["description"] and s["parameters"]["type"] == "object" and s["parameters"]["required"]


def test_registry_accepts_json_string_arguments(registry):
    assert registry.call("query_mmm_data", '{"sql": "SELECT 1 AS x"}').ok


@pytest.mark.parametrize("name,args,message", [
    ("delete_everything", {}, "unknown tool"),
    ("query_mmm_data", "{not json", "not valid JSON"),
    ("query_mmm_data", {"query": "SELECT 1"}, "bad arguments"),
])
def test_registry_errors_are_results(registry, name, args, message):
    r = registry.call(name, args)
    assert isinstance(r, ToolResult) and not r.ok and message in r.content


def test_markdown_table_formatting():
    t = markdown_table(["a", "b"], [(1234.567, 0.12345), (None, "x")])
    assert "| 1,234.6 | 0.1235 |" in t and "|  | x |" in t


@pytest.mark.parametrize("value,text", [(3.0, "3.00"), (3.5, "3.50"), (1.8244, "1.8244"), (0.25, "0.25"),
                                        (-0.0172, "-0.0172"), (2141.18, "2,141.2"), (7, "7")])
def test_small_numbers_keep_two_decimals(value, text):
    assert format_value(value) == text
