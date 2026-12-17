"""Draws a chart from a read-only SQL query, for the app to show beside the answer.

The data comes from the same guarded SQL as query_mmm_data, and the rows go back to the model as text, so every
number the answer quotes about the chart is still checked against a tool result.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

from mmm_rag.tools.base import Citation, ToolResult, markdown_table
from mmm_rag.tools.sql import SQLTool

CHART_TYPES = ["bar", "grouped_bar", "stacked_bar", "line"]
NEEDS_SERIES = {"grouped_bar", "stacked_bar"}
MAX_POINTS = 60
MONEY_WORDS = ("spend", "contribution", "sales")


def _plain(v):
    """A JSON-safe value: floats for numbers, ISO strings for dates."""
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return v


def _is_number(v) -> bool:
    return isinstance(v, (int, float, Decimal)) and not isinstance(v, bool)


class PlotTool:
    name = "plot_data"

    def __init__(self, db_path: Path | None = None, cfg: dict | None = None, sql_tool: SQLTool | None = None):
        self.sql = sql_tool or SQLTool(db_path, cfg)
        self.cfg = self.sql.cfg

    def spec(self) -> dict:
        return {
            "name": self.name,
            "description": (
                "Draw a chart for the user, shown beside your answer. Use it only when the user asks for a chart, "
                "graph, plot or visual. Write one SELECT that returns the columns to plot (same database and SQL "
                "rules as query_mmm_data). Each x value (or x and series pair) must appear once, so filter "
                "channel_summary by period and market. Charts: bar (one value per category), grouped_bar or "
                "stacked_bar (categories split by a series column, e.g. channel by market), line (a value over "
                f"an ordered x such as week or spend_multiplier). At most {MAX_POINTS} points. The rows come back "
                "to you: describe what the chart shows using those numbers, with the citation."),
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {"type": "string", "description": "A single DuckDB SELECT returning the data to plot."},
                    "chart_type": {"type": "string", "enum": CHART_TYPES},
                    "x": {"type": "string", "description": "Column for the x axis (categories or order)."},
                    "y": {"type": "string", "description": "Numeric column for the y axis."},
                    "series": {"type": "string",
                               "description": "Column that splits the data into coloured series (optional for "
                                              "bar and line, required for grouped_bar and stacked_bar)."},
                    "title": {"type": "string", "description": "Short chart title, e.g. 'ROI by channel'."},
                },
                "required": ["sql", "chart_type", "x", "y", "title"],
            },
        }

    def _y_label(self, y: str) -> str:
        label = y.replace("_", " ")
        return f"{label} ({self.cfg['currency_unit']})" if any(w in y.lower() for w in MONEY_WORDS) else label

    def run(self, sql: str, chart_type: str, x: str, y: str, title: str, series: str | None = None) -> ToolResult:
        if chart_type not in CHART_TYPES:
            return ToolResult.error(f"chart_type must be one of {CHART_TYPES}, got {chart_type!r}")
        if not title or not title.strip():
            return ToolResult.error("give the chart a title")
        series = series or None
        if chart_type in NEEDS_SERIES and not series:
            return ToolResult.error(f"{chart_type} needs a series column to split the bars by")

        result = self.sql.query(sql)
        if isinstance(result, str):
            return ToolResult.error(result)
        columns, rows, truncated = result
        missing = [c for c in [x, y, series] if c and c not in columns]
        if missing:
            return ToolResult.error(f"column {', '.join(missing)} is not in the query result; columns are {columns}")
        if not rows:
            return ToolResult.error("the query returned no rows. Check the filters (period, market, channel codes).")
        if truncated or len(rows) > MAX_POINTS:
            return ToolResult.error(f"too many points to plot (limit {MAX_POINTS}); filter or aggregate the query")
        xi, yi = columns.index(x), columns.index(y)
        si = columns.index(series) if series else None
        if not all(r[yi] is None or _is_number(r[yi]) for r in rows) or all(r[yi] is None for r in rows):
            return ToolResult.error(f"y column {y!r} must be numeric")
        keys = [(r[xi], r[si] if si is not None else None) for r in rows]
        if len(set(keys)) != len(keys):
            what = f"{x} and {series}" if series else x
            return ToolResult.error(f"each {what} should appear once, but some repeat; add filters (for "
                                    "channel_summary, period and market) or aggregate")

        labels = {code: c["label"] for code, c in self.cfg["channels"].items()}
        relabel = {i for i, c in enumerate(columns) if c == "channel"}
        chart_rows = [[labels.get(v, v) if i in relabel else _plain(v) for i, v in enumerate(r)] for r in rows]
        chart = {"type": chart_type, "title": title.strip(), "x": x, "y": y, "series": series,
                 "columns": columns, "rows": chart_rows, "y_label": self._y_label(y),
                 "x_label": x.replace("_", " ")}
        content = (f"Chart drawn for the user: {title.strip()} ({chart_type.replace('_', ' ')}, {len(rows)} points)."
                   f"\n\n{markdown_table(columns, rows)}")
        return ToolResult(ok=True, content=content, citations=[Citation("duckdb", sql.strip())], chart=chart)
