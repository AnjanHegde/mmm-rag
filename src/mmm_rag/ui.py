"""Helpers for the Streamlit app, kept out of app.py so they can be unit tested."""

from __future__ import annotations

import json
from pathlib import Path

from mmm_rag.agent.graph import AgentAnswer
from mmm_rag.agent.prompts import UNVERIFIED_WARNING
from mmm_rag.brand import get_brand

# Shown when a brand's brand.yaml lists no examples of its own
DEFAULT_EXAMPLES = [
    ("Lookup", "Which channel has the highest ROI?"),
    ("Explanation", "Why is marginal ROI lower than average ROI?"),
    ("Markets", "Which market responds best to media?"),
    ("Budget", "How much more could we get from the same budget?"),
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
