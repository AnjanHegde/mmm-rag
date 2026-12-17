"""Helpers for the Streamlit app, kept out of app.py so they can be unit tested."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from mmm_rag.agent.graph import AgentAnswer
from mmm_rag.agent.prompts import UNVERIFIED_WARNING
from mmm_rag.brand import get_brand

# Shown when a brand's brand.yaml lists no examples of its own
DEFAULT_EXAMPLES = [
    ("Lookup", "Which channel has the highest ROI?"),
    ("Explanation", "Why is marginal ROI lower than average ROI?"),
    ("Markets", "Which market responds best to media?"),
    ("Budget", "How much more could we get from the same budget?"),
    ("Chart", "Plot ROI by channel"),
]


def examples(cfg: dict) -> list[tuple[str, str]]:
    """(label, question) pairs for the sidebar buttons, from brand.yaml's examples if it has them."""
    return [(e["label"], e["question"]) for e in cfg.get("examples", [])] or DEFAULT_EXAMPLES


def latest_run_summary(runs_dir: Path | None = None) -> dict | None:
    runs = sorted((runs_dir or get_brand().runs_dir).glob("*.json"))
    if not runs:
        return None
    run = json.loads(runs[-1].read_text(encoding="utf-8"))
    return {"timestamp": run["timestamp"], "model": run["model"], "n": run["summary"]["n"],
            "pass_rate": run["summary"]["pass_rate"]}


def body_text(answer: AgentAnswer) -> str:
    """Answer text without the unverified-numbers warning, which the app shows as a badge."""
    if answer.unsupported:
        warning = UNVERIFIED_WARNING.format(numbers=", ".join(answer.unsupported))
        return answer.text.removeprefix(warning).lstrip()
    return answer.text


def escape_markdown(text: str) -> str:
    """Stops Streamlit reading dollar signs as LaTeX."""
    return text.replace("$", r"\$")


def source_lines(answer: AgentAnswer) -> list[str]:
    return [f"[{s.number}] {s.describe()}" for s in answer.shown_sources()]


def trace_rows(answer: AgentAnswer) -> list[dict]:
    return [{"#": t["source"], "tool": t["tool"], "arguments": json.dumps(t["args"]),
             "status": "ok" if t["ok"] else "error"} for t in answer.tool_calls]


# Series colours after the brand's dark and accent colours, shared with the readout deck
EXTRA_COLORS = ["#6B7A86", "#4E7D5B", "#B5651D", "#8E6C8A", "#5B8DB8", "#A0A0A0"]


def chart_colors(cfg: dict) -> list[str]:
    deck = cfg.get("deck_colors", {})
    return [f"#{deck[k]}" for k in ("accent", "dark") if k in deck] + EXTRA_COLORS


def chart_figure(chart: dict, cfg: dict):
    """Plotly figure for a chart from plot_data, in the brand's colours and in the query's row order."""
    import plotly.express as px

    df = pd.DataFrame(chart["rows"], columns=chart["columns"])
    x, y, series = chart["x"], chart["y"], chart["series"]
    common = dict(x=x, y=y, color=series, color_discrete_sequence=chart_colors(cfg), title=chart["title"],
                  labels={x: chart["x_label"], y: chart["y_label"]},
                  category_orders={c: list(dict.fromkeys(df[c])) for c in (x, series) if c})
    if chart["type"] == "line":
        fig = px.line(df, markers=True, **common)
    else:
        fig = px.bar(df, barmode="relative" if chart["type"] == "stacked_bar" else "group", **common)
    # The panel is narrow: legend under the plot, compact title
    fig.update_layout(margin=dict(l=10, r=10, t=50, b=10), title_font_size=15,
                      legend=dict(orientation="h", yanchor="top", y=-0.25, xanchor="left", x=0,
                                  title_text=series.replace("_", " ") if series else None))
    return fig
