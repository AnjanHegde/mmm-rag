"""Shared result type and formatting for agent tools."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Citation:
    source: str          # e.g. "duckdb", "brewbloom_mmm_readout.pptx", "simulator"
    locator: str         # e.g. SQL text, "slide-5", "Caveats > Some ROIs are uncertain"
    chunk_id: str | None = None


@dataclass
class ToolResult:
    ok: bool
    content: str
    citations: list[Citation] = field(default_factory=list)
    chart: dict | None = None    # set by plot_data: what the app draws beside the answer

    @classmethod
    def error(cls, message: str) -> "ToolResult":
        return cls(ok=False, content=f"ERROR: {message}")


def format_value(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if abs(v) >= 100:
            return f"{v:,.1f}"
        # Up to 4 decimals, never fewer than 2, so a ratio of 3.0 reads "3.00" and is not copied as "3"
        text = f"{v:,.4f}"
        while text.endswith("0") and len(text.split(".")[1]) > 2:
            text = text[:-1]
        return text
    return str(v)


def markdown_table(columns: list[str], rows: list[tuple]) -> str:
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(format_value(v) for v in r) + " |" for r in rows]
    return "\n".join(lines)
