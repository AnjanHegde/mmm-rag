"""Helpers for the Streamlit app, kept out of app.py so they can be unit tested."""

from __future__ import annotations

import json
from pathlib import Path

from mmm_rag.agent.graph import AgentAnswer
from mmm_rag.agent.prompts import UNVERIFIED_WARNING
from mmm_rag.data.generate import ROOT

RUNS_DIR = ROOT / "evaluation" / "runs"

EXAMPLES = [
    ("Lookup", "What is TV's ROI and how does it compare with Search?"),
    ("What-if", "What happens if we move 10% of TV spend into YouTube?"),
    ("Recommendation", "Should we cut Print?"),
    ("Explanation", "Why is marginal ROI lower than average ROI?"),
    ("Markets", "Which market responds best to media?"),
    ("Limits", "What if we triple TV spend?"),
]


def latest_run_summary(runs_dir: Path = RUNS_DIR) -> dict | None:
    runs = sorted(runs_dir.glob("*.json"))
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
