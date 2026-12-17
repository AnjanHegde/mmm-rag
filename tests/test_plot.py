import duckdb
import pytest

from mmm_rag.ingest.structured import build_database
from mmm_rag.tools.plot import MAX_POINTS, PlotTool
from mmm_rag.tools.sql import SQLTool

ROI_BY_CHANNEL = "SELECT channel, roi FROM v_channel_roi ORDER BY roi DESC"
ROI_BY_MARKET = "SELECT channel, market, roi FROM v_roi_by_market"


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    return build_database(db_path=tmp_path_factory.mktemp("db") / "mmm.duckdb")


@pytest.fixture(scope="module")
def plot(db_path):
    return PlotTool(db_path)


def test_bar_chart_carries_the_query_rows(plot, db_path):
    r = plot.run(ROI_BY_CHANNEL, "bar", "channel", "roi", "ROI by channel")
    assert r.ok and r.chart["type"] == "bar" and r.chart["title"] == "ROI by channel"
    truth = duckdb.connect(str(db_path), read_only=True).execute(ROI_BY_CHANNEL).fetchall()
    assert [row[1] for row in r.chart["rows"]] == pytest.approx([t[1] for t in truth])
    assert r.citations[0].source == "duckdb" and r.citations[0].locator == ROI_BY_CHANNEL


def test_channel_codes_become_labels_in_the_chart_only(plot):
    r = plot.run(ROI_BY_CHANNEL, "bar", "channel", "roi", "ROI")
    assert "Search" in [row[0] for row in r.chart["rows"]]
    assert "| search |" in r.content       # the model still sees the codes it can query by


def test_rows_go_back_to_the_model_as_evidence(plot):
    r = plot.run(ROI_BY_CHANNEL, "bar", "channel", "roi", "ROI by channel")
    assert r.content.startswith("Chart drawn for the user: ROI by channel") and "| channel | roi |" in r.content


def test_grouped_bar_by_market(plot):
    r = plot.run(ROI_BY_MARKET, "grouped_bar", "channel", "roi", "ROI by market", series="market")
    assert r.ok and r.chart["series"] == "market" and len(r.chart["rows"]) == 24


def test_money_axis_names_the_currency(plot):
    r = plot.run("SELECT channel, spend FROM v_channel_roi", "bar", "channel", "spend", "Spend")
    assert r.chart["y_label"] == "spend (INR lakh)"
    assert plot.run(ROI_BY_CHANNEL, "bar", "channel", "roi", "ROI").chart["y_label"] == "roi"


def test_dates_are_plain_strings(plot):
    sql = "SELECT week, sum(sales) AS sales FROM weekly_input WHERE week < DATE '2024-03-01' GROUP BY 1 ORDER BY 1"
    r = plot.run(sql, "line", "week", "sales", "Weekly sales")
    assert r.ok and isinstance(r.chart["rows"][0][0], str)


@pytest.mark.parametrize("kwargs,message", [
    ({"chart_type": "pie"}, "chart_type must be one of"),
    ({"title": " "}, "title"),
    ({"chart_type": "stacked_bar"}, "needs a series"),
    ({"y": "roi_x"}, "not in the query result"),
    ({"y": "channel"}, "must be numeric"),
    ({"sql": "SELECT channel, roi FROM v_channel_roi WHERE channel = 'radio'"}, "no rows"),
    ({"sql": "DELETE FROM model_fit"}, "only SELECT"),
    ({"sql": "SELECT channel, roi FROM channel_summary WHERE period = 'FULL'"}, "should appear once"),
    ({"sql": "SELECT week AS channel, sales AS roi FROM weekly_input"}, f"limit {MAX_POINTS}"),
])
def test_bad_requests_are_explained(plot, kwargs, message):
    args = {"sql": ROI_BY_CHANNEL, "chart_type": "bar", "x": "channel", "y": "roi", "title": "ROI", **kwargs}
    r = plot.run(**args)
    assert not r.ok and r.chart is None and message in r.content


def test_shares_the_sql_tool_guardrails(db_path):
    sql = SQLTool(db_path)
    assert PlotTool(sql_tool=sql).sql is sql
