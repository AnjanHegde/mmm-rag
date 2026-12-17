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
        return f"{v:,.4f}".rstrip("0").rstrip(".") if abs(v) < 100 else f"{v:,.1f}"
    return str(v)


def markdown_table(columns: list[str], rows: list[tuple]) -> str:
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(format_value(v) for v in r) + " |" for r in rows]
    return "\n".join(lines)
