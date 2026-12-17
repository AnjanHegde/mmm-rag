"""Loads the MMM output tables into DuckDB with views and a described schema.

The schema catalog gives every table, view and column a plain-English description.
The SQL tool shows it to the LLM so generated queries use the right columns and filters.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from mmm_rag.brand import get_brand

TABLES = ["weekly_input", "contributions_weekly", "decomposition_summary", "channel_summary",
          "response_curve_params", "response_curves", "budget_scenarios", "model_fit"]

# Control variables the generator produces; a brand with other controls describes them in its brand.yaml
CONTROL_DESCRIPTIONS = {
    "price_index": "Shelf price relative to reference (1.0 = reference price)",
    "distribution_nd": "Numeric distribution: % of stores stocking the brand",
    "competitor_promo": "1 if a main competitor ran a promotion that week, else 0",
}


def _or_list(items: list[str]) -> str:
    """'a, b or c'."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} or {items[-1]}"


def _num(x: float) -> str:
    return f"{x:g}"


def catalog(cfg: dict, years: list[str]) -> dict[str, tuple[str, dict[str, str]]]:
    """Description of every table and column, in the brand's markets, channels, years and currency."""
    unit = cfg["currency_unit"]
    channels = cfg["channels"]
    markets = _or_list(list(cfg["markets"]))
    low, high = cfg["trusted_spend_range"]
    model_version = f"Model version identifier, e.g. {cfg['model_version']}"
    market_all = f"Market: {markets}; 'ALL' means all markets combined"
    channel_code = f"Media channel code: {', '.join(channels)}"
    controls = {**CONTROL_DESCRIPTIONS, **cfg.get("control_descriptions", {})}
    return {
        "weekly_input": (
            "Model input data: one row per week and market with media spend, controls and sales.",
            {
                "week": "Week start date (Monday)",
                "market": f"Market: {markets}",
                **{f"spend_{c}": f"{v['label']} media spend in {unit} for the week" for c, v in channels.items()},
                **controls,
                "sales": f"Sales value in {unit} for the week",
            },
        ),
        "contributions_weekly": (
            "Weekly sales decomposition: contribution of every driver per week and market. "
            "Contributions sum to sales for each week and market.",
            {
                "week": "Week start date (Monday)",
                "market": f"Market: {markets}",
                "driver": f"Driver: {', '.join(['base', 'seasonality', *cfg.get('controls', {}), 'residual'])}, "
                          "or a media channel code",
                "driver_type": "Driver group: base, seasonality, control, media or residual",
                "contribution": f"Sales attributed to the driver in {unit} (negative means it reduced sales)",
                "model_version": model_version,
            },
        ),
        "decomposition_summary": (
            "Total contribution and share of sales by driver over the full period, per market and for ALL.",
            {
                "market": market_all,
                "driver": "Driver name, as in contributions_weekly",
                "driver_type": "Driver group: base, seasonality, control, media or residual",
                "contribution": f"Total sales attributed to the driver over the full period, {unit}",
                "share_of_sales": "Contribution as a fraction of total sales (0.25 = 25%)",
                "model_version": model_version,
            },
        ),
        "channel_summary": (
            "Media channel results: spend, contribution, ROI with credible interval and mROI, "
            "by period and market. Filter period and market explicitly.",
            {
                "period": f"{_or_list([repr(y) for y in years] + [repr('FULL')])} (whole model period)",
                "channel": channel_code,
                "channel_label": f"Display name: {', '.join(v['label'] for v in channels.values())}",
                "market": market_all,
                "spend": f"Media spend over the period, {unit}",
                "contribution": f"Sales attributed to the channel over the period, {unit}",
                "roi": "Return on investment: contribution / spend",
                "roi_lower": f"Lower bound of the {cfg['credible_interval']:.0%} credible interval for ROI",
                "roi_upper": f"Upper bound of the {cfg['credible_interval']:.0%} credible interval for ROI",
                "mroi": "Marginal ROI: extra contribution from a 1% spend increase / extra spend, incl. carryover",
                "share_of_media_contribution": "Channel contribution / total media contribution (fraction)",
                "model_version": model_version,
            },
        ),
        "response_curve_params": (
            "Fitted media transformation parameters per channel and market.",
            {
                "channel": channel_code,
                "market": f"Market: {markets}",
                "beta": f"Maximum weekly contribution at full saturation, {unit}",
                "theta": "Adstock decay: share of a week's effect carried into the next week",
                "k": f"Hill half-saturation point in adstocked spend, {unit}",
                "shape": "Hill shape: above 1 is S-shaped, 1 is concave",
                "mean_weekly_spend": f"Average weekly spend over the period, {unit}",
                "max_weekly_spend": f"Highest weekly spend observed, {unit}",
                "model_version": model_version,
            },
        ),
        "response_curves": (
            "Total contribution if a channel's spend plan were scaled by spend_multiplier (0 to 2).",
            {
                "channel": channel_code,
                "market": market_all,
                "spend_multiplier": "Scale applied to the actual spend plan (1.0 = actual)",
                "spend": f"Total spend at that multiplier, {unit}",
                "contribution": f"Total contribution at that multiplier, {unit}",
                "roi": "contribution / spend at that multiplier",
                "within_trusted_range": f"True if the multiplier is within the trusted range {_num(low)} to "
                                        f"{_num(high)}",
                "model_version": model_version,
            },
        ),
        "budget_scenarios": (
            "Budget reallocation: current vs optimal spend per channel at the same total budget.",
            {
                "channel": channel_code,
                "current_spend": f"Actual spend over the full period, {unit}",
                "optimal_spend": f"Recommended spend at the same total budget, {unit}",
                "change_pct": "Percentage change from current to optimal spend",
                "current_contribution": f"Contribution at current spend, {unit}",
                "optimal_contribution": f"Contribution at optimal spend, {unit}",
                "scenario": "Scenario name",
                "model_version": model_version,
            },
        ),
        "model_fit": (
            "Model fit statistics per market and for ALL.",
            {
                "market": market_all,
                "r2": "R-squared of fitted vs actual weekly sales",
                "mape_pct": "Mean absolute percentage error, in percent",
                "n_weeks": "Number of weeks in the model",
                "model_version": model_version,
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


def build_database(csv_dir: Path | None = None, db_path: Path | None = None, cfg: dict | None = None) -> Path:
    """Loads a brand's output tables (default: the active brand's) and describes them in schema_catalog."""
    csv_dir = csv_dir or get_brand().outputs_dir
    db_path = db_path or get_brand().db_path
    cfg = cfg or get_brand().config
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = duckdb.connect(str(db_path))
    try:
        for table in TABLES:
            con.execute(f"CREATE TABLE {table} AS SELECT * FROM read_csv_auto(?, header = true)",
                        [str(csv_dir / f"{table}.csv")])
        for view, (_, sql) in VIEWS.items():
            con.execute(f"CREATE VIEW {view} AS {sql}")

        years = [r[0] for r in con.execute("SELECT DISTINCT CAST(period AS VARCHAR) FROM channel_summary "
                                           "WHERE period <> 'FULL' ORDER BY 1").fetchall()]
        described = catalog(cfg, years)
        rows = []
        for table, (desc, cols) in described.items():
            rows.append((table, "table", None, None, desc))
            for c in _columns(con, table):
                if c not in cols:
                    raise ValueError(f"column {table}.{c} has no description; describe it under "
                                     "control_descriptions in brand.yaml")
                rows.append((table, "table", c, _dtype(con, table, c), cols[c]))
        for view, (desc, _) in VIEWS.items():
            rows.append((view, "view", None, None, desc))
            for c in _columns(con, view):
                base = next(cols[c] for _, cols in described.values() if c in cols) if c != "year" \
                    else f"Calendar year, {_or_list([repr(y) for y in years])}"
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
