"""Loads the MMM output tables into DuckDB with views and a described schema.

The schema catalog gives every table, view and column a plain-English description.
The SQL tool shows it to the LLM so generated queries use the right columns and filters.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from mmm_rag.brand import get_brand

_MODEL_VERSION = "Model version identifier, e.g. brewbloom_v1"
_MARKET = "Market: North, South, East or West; 'ALL' means all markets combined"
_CHANNEL = "Media channel code: tv, youtube, meta, search, print, ooh"

CATALOG: dict[str, tuple[str, dict[str, str]]] = {
    "weekly_input": (
        "Model input data: one row per week and market with media spend, controls and sales.",
        {
            "week": "Week start date (Monday)",
            "market": "Market: North, South, East or West",
            **{f"spend_{c}": f"{label} media spend in INR lakh for the week" for c, label in
               [("tv", "TV"), ("youtube", "YouTube"), ("meta", "Meta"), ("search", "Search"),
                ("print", "Print"), ("ooh", "OOH")]},
            "price_index": "Shelf price relative to reference (1.0 = reference price)",
            "distribution_nd": "Numeric distribution: % of stores stocking the brand",
            "competitor_promo": "1 if a main competitor ran a promotion that week, else 0",
            "sales": "Sales value in INR lakh for the week",
        },
    ),
    "contributions_weekly": (
        "Weekly sales decomposition: contribution of every driver per week and market. "
        "Contributions sum to sales for each week and market.",
        {
            "week": "Week start date (Monday)",
            "market": "Market: North, South, East or West",
            "driver": "Driver: base, seasonality, price, distribution, competitor_promo, residual, "
                      "or a media channel code",
            "driver_type": "Driver group: base, seasonality, control, media or residual",
            "contribution": "Sales attributed to the driver in INR lakh (negative means it reduced sales)",
            "model_version": _MODEL_VERSION,
        },
    ),
    "decomposition_summary": (
        "Total contribution and share of sales by driver over the full period, per market and for ALL.",
        {
            "market": _MARKET,
            "driver": "Driver name, as in contributions_weekly",
            "driver_type": "Driver group: base, seasonality, control, media or residual",
            "contribution": "Total sales attributed to the driver over the full period, INR lakh",
            "share_of_sales": "Contribution as a fraction of total sales (0.25 = 25%)",
            "model_version": _MODEL_VERSION,
        },
    ),
    "channel_summary": (
        "Media channel results: spend, contribution, ROI with credible interval and mROI, "
        "by period and market. Filter period and market explicitly.",
        {
            "period": "'2024', '2025' or 'FULL' (whole model period)",
            "channel": _CHANNEL,
            "channel_label": "Display name: TV, YouTube, Meta, Search, Print, OOH",
            "market": _MARKET,
            "spend": "Media spend over the period, INR lakh",
            "contribution": "Sales attributed to the channel over the period, INR lakh",
            "roi": "Return on investment: contribution / spend",
            "roi_lower": "Lower bound of the 90% credible interval for ROI",
            "roi_upper": "Upper bound of the 90% credible interval for ROI",
            "mroi": "Marginal ROI: extra contribution from a 1% spend increase / extra spend, incl. carryover",
            "share_of_media_contribution": "Channel contribution / total media contribution (fraction)",
            "model_version": _MODEL_VERSION,
        },
    ),
    "response_curve_params": (
        "Fitted media transformation parameters per channel and market.",
        {
            "channel": _CHANNEL,
            "market": "Market: North, South, East or West",
            "beta": "Maximum weekly contribution at full saturation, INR lakh",
            "theta": "Adstock decay: share of a week's effect carried into the next week",
            "k": "Hill half-saturation point in adstocked spend, INR lakh",
            "shape": "Hill shape: above 1 is S-shaped, 1 is concave",
            "mean_weekly_spend": "Average weekly spend over the period, INR lakh",
            "max_weekly_spend": "Highest weekly spend observed, INR lakh",
            "model_version": _MODEL_VERSION,
        },
    ),
    "response_curves": (
        "Total contribution if a channel's spend plan were scaled by spend_multiplier (0 to 2).",
        {
            "channel": _CHANNEL,
            "market": _MARKET,
            "spend_multiplier": "Scale applied to the actual spend plan (1.0 = actual)",
            "spend": "Total spend at that multiplier, INR lakh",
            "contribution": "Total contribution at that multiplier, INR lakh",
            "roi": "contribution / spend at that multiplier",
            "within_trusted_range": "True if the multiplier is within the trusted range 0.5 to 1.5",
            "model_version": _MODEL_VERSION,
        },
    ),
    "budget_scenarios": (
        "Budget reallocation: current vs optimal spend per channel at the same total budget.",
        {
            "channel": _CHANNEL,
            "current_spend": "Actual spend over the full period, INR lakh",
            "optimal_spend": "Recommended spend at the same total budget, INR lakh",
            "change_pct": "Percentage change from current to optimal spend",
            "current_contribution": "Contribution at current spend, INR lakh",
            "optimal_contribution": "Contribution at optimal spend, INR lakh",
            "scenario": "Scenario name",
            "model_version": _MODEL_VERSION,
        },
    ),
    "model_fit": (
        "Model fit statistics per market and for ALL.",
        {
            "market": _MARKET,
            "r2": "R-squared of fitted vs actual weekly sales",
            "mape_pct": "Mean absolute percentage error, in percent",
            "n_weeks": "Number of weeks in the model",
            "model_version": _MODEL_VERSION,
        },
    ),
}

VIEWS: dict[str, tuple[str, str]] = {
    "v_channel_roi": (
        "Headline channel results: full period, all markets combined, one row per channel.",
        "SELECT channel, channel_label, spend, contribution, roi, roi_lower, roi_upper, mroi, "
        "share_of_media_contribution, model_version FROM channel_summary "
        "WHERE period = 'FULL' AND market = 'ALL'",
    ),
    "v_roi_by_market": (
        "Channel results per market over the full period.",
        "SELECT channel, channel_label, market, spend, contribution, roi, roi_lower, roi_upper, mroi, "
        "model_version FROM channel_summary WHERE period = 'FULL' AND market <> 'ALL'",
    ),
    "v_roi_by_year": (
        "Channel results per calendar year, all markets combined.",
        "SELECT period AS year, channel, channel_label, spend, contribution, roi, mroi, model_version "
        "FROM channel_summary WHERE market = 'ALL' AND period <> 'FULL'",
    ),
}


def build_database(csv_dir: Path | None = None, db_path: Path | None = None) -> Path:
    csv_dir = csv_dir or get_brand().outputs_dir
    db_path = db_path or get_brand().db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = duckdb.connect(str(db_path))
    try:
        for table in CATALOG:
            con.execute(f"CREATE TABLE {table} AS SELECT * FROM read_csv_auto(?, header = true)",
                        [str(csv_dir / f"{table}.csv")])
        for view, (_, sql) in VIEWS.items():
            con.execute(f"CREATE VIEW {view} AS {sql}")

        rows = []
        for table, (desc, cols) in CATALOG.items():
            rows.append((table, "table", None, None, desc))
            rows += [(table, "table", c, _dtype(con, table, c), cols[c]) for c in _columns(con, table)]
        for view, (desc, _) in VIEWS.items():
            rows.append((view, "view", None, None, desc))
            for c in _columns(con, view):
                base = next(cols[c] for _, cols in CATALOG.values() if c in cols) if c != "year" \
                    else "Calendar year, '2024' or '2025'"
                rows.append((view, "view", c, _dtype(con, view, c), base))
        con.execute("CREATE TABLE schema_catalog (object_name VARCHAR, object_type VARCHAR, "
                    "column_name VARCHAR, data_type VARCHAR, description VARCHAR)")
        con.executemany("INSERT INTO schema_catalog VALUES (?, ?, ?, ?, ?)", rows)
    finally:
        con.close()
    return db_path


def _columns(con, name: str) -> list[str]:
    return [r[0] for r in con.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = ? ORDER BY ordinal_position",
        [name]).fetchall()]


def _dtype(con, name: str, column: str) -> str:
    return con.execute("SELECT data_type FROM information_schema.columns WHERE table_name = ? AND column_name = ?",
                       [name, column]).fetchone()[0]


def describe_schema(db_path: Path | None = None) -> str:
    """Schema as Markdown, for the SQL tool's prompt."""
    con = duckdb.connect(str(db_path or get_brand().db_path), read_only=True)
    try:
        rows = con.execute("SELECT object_name, object_type, column_name, data_type, description "
                           "FROM schema_catalog").fetchall()
    finally:
        con.close()
    out = []
    for name, kind, col, dtype, desc in rows:
        if col is None:
            out.append(f"\n### {kind} `{name}`\n{desc}\n")
        else:
            out.append(f"- `{col}` ({dtype}): {desc}")
    return "\n".join(out).strip()
