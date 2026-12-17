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
DEFAULT_GROUPS = {"Budget": "Plan", "Chart": "Charts"}

# Example groups in the order they are shown, with their icons
GROUP_ICONS = {"Ask": ":material/search:", "Plan": ":material/tune:", "Charts": ":material/bar_chart:"}


def examples(cfg: dict) -> list[tuple[str, str]]:
    """(label, question) pairs for the example buttons, from brand.yaml's examples if it has them."""
    return [(e["label"], e["question"]) for e in cfg.get("examples", [])] or DEFAULT_EXAMPLES


def example_groups(cfg: dict) -> dict[str, list[tuple[str, str]]]:
    """Examples by group (brand.yaml's `group`, default "Ask"), groups in GROUP_ICONS order."""
    raw = cfg.get("examples") or [{"label": l, "question": q, "group": DEFAULT_GROUPS.get(l, "Ask")}
                                  for l, q in DEFAULT_EXAMPLES]
    groups: dict[str, list[tuple[str, str]]] = {g: [] for g in GROUP_ICONS}
    for e in raw:
        groups.setdefault(e.get("group", "Ask"), []).append((e["label"], e["question"]))
    return {g: items for g, items in groups.items() if items}


def welcome_examples(cfg: dict, per_group: int = 2) -> list[tuple[str, str, str]]:
    """(label, question, icon) for the empty-chat cards: the first few of each group."""
    return [(label, question, GROUP_ICONS.get(group, GROUP_ICONS["Ask"]))
            for group, items in example_groups(cfg).items() for label, question in items[:per_group]]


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


# Series colours after the brand's accent: mid-tones that read on light and dark backgrounds
EXTRA_COLORS = ["#7C8B99", "#5B8DB8", "#6FA27A", "#B07AA1", "#D4A43C", "#A0A0A0"]


def chart_colors(cfg: dict) -> list[str]:
    accent = cfg.get("deck_colors", {}).get("accent")
    return ([f"#{accent}"] if accent else []) + EXTRA_COLORS


# Column words written the way people say them on an axis
AXIS_WORDS = {"roi": "ROI", "mroi": "mROI", "channel label": "Channel", "ci": "CI"}


def axis_title(label: str) -> str:
    """'channel_label' -> 'Channel', 'spend (INR lakh)' -> 'Spend (INR lakh)', 'roi' -> 'ROI'."""
    words, _, unit = label.replace("_", " ").partition(" (")
    words = AXIS_WORDS.get(words.lower(), words[:1].upper() + words[1:])
    return f"{words} ({unit}" if unit else words


def chart_figure(chart: dict, cfg: dict):
    """Plotly figure for a chart from plot_data, in the brand's colours and in the query's row order."""
    import plotly.express as px

    df = pd.DataFrame(chart["rows"], columns=chart["columns"])
    x, y, series = chart["x"], chart["y"], chart["series"]
    common = dict(x=x, y=y, color=series, color_discrete_sequence=chart_colors(cfg), title=chart["title"],
                  labels={x: axis_title(chart["x_label"]), y: axis_title(chart["y_label"])},
                  category_orders={c: list(dict.fromkeys(df[c])) for c in (x, series) if c})
    if chart["type"] == "line":
        fig = px.line(df, markers=True, **common)
    else:
        fig = px.bar(df, barmode="relative" if chart["type"] == "stacked_bar" else "group", **common)
        # Values on the bars when there are few enough to read
        if len(df) <= 12:
            small = df[y].abs().max() < 100
            fig.update_traces(texttemplate="%{y:.2f}" if small else "%{y:,.0f}", cliponaxis=False,
                              textposition="inside" if chart["type"] == "stacked_bar" else "outside",
                              textfont_size=11)
    fig.update_layout(margin=dict(l=10, r=10, t=48, b=10), title=dict(font_size=15, x=0, xanchor="left"),
                      legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="left", x=0,
                                  title_text=axis_title(series) if series else None),
                      bargap=0.35, uniformtext_minsize=9, uniformtext_mode="hide")
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.15)", zeroline=False)
    return fig


def page_css(cfg: dict) -> str:
    """Styling for the page in the brand's accent colour; works in both light and dark mode."""
    deck = cfg.get("deck_colors", {})
    accent = f"#{deck.get('accent', '3F6EA5')}"
    return f"""<style>
[data-testid="stAppDeployButton"] {{ display: none; }}
[data-testid="stHeader"] {{ border-top: 3px solid {accent}; }}
[data-testid="stMainBlockContainer"] {{ padding-top: 4.5rem; }}
[data-testid="stMainBlockContainer"] h1 {{ font-size: 1.6rem; font-weight: 700; padding: 0; }}
[data-testid="stChatMessage"] h1, [data-testid="stChatMessage"] h2, [data-testid="stChatMessage"] h3,
[data-testid="stChatMessage"] h4 {{ font-size: 1rem; font-weight: 600; padding: 0.5rem 0 0.1rem; }}
[data-testid="stChatMessage"] .stPlotlyChart {{ border: 1px solid rgba(128,128,128,0.22);
    border-radius: 12px; padding: 0.3rem 0.5rem 0; margin: 0.4rem 0; overflow: hidden; }}
[data-testid="stChatInput"]:focus-within {{ border-color: {accent}; }}
.st-key-welcome button {{ min-height: 4.6rem; border-radius: 12px; padding: 0.7rem 0.9rem; }}
.st-key-welcome button > div, .st-key-try button > div {{ justify-content: flex-start; width: 100%; }}
.st-key-welcome button p, .st-key-try button p {{ text-align: left; }}
.st-key-welcome button:hover, .st-key-try button:hover {{ border-color: {accent}; color: {accent}; }}
.st-key-try button {{ justify-content: flex-start; padding: 0.15rem 0.3rem; min-height: 0; }}
.st-key-try button p {{ font-size: 0.9rem; }}
.st-key-try h4 {{ font-size: 0.75rem; text-transform: uppercase;
    letter-spacing: 0.06em; opacity: 0.6; padding: 0.8rem 0 0.1rem; }}
[data-testid="stSidebar"] a, [data-testid="stChatMessage"] a {{ color: {accent}; }}
</style>"""
