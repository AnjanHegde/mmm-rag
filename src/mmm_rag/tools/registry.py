"""One place to build the tools, list their specs and dispatch calls by name.

Specs are provider-neutral JSON schema, so any function-calling LLM can use them.

Try a tool by hand:
  python -m mmm_rag.tools.registry query_mmm_data '{"sql": "SELECT channel, roi FROM v_channel_roi"}'
  python -m mmm_rag.tools.registry simulate_spend '{"changes": [{"channel": "search", "change_pct": 20}]}'
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mmm_rag.ingest.structured import DB_PATH
from mmm_rag.tools.base import ToolResult
from mmm_rag.tools.docs_search import DocSearchTool
from mmm_rag.tools.simulator import SpendSimulator
from mmm_rag.tools.sql import SQLTool


class ToolRegistry:
    def __init__(self, retriever=None, db_path: Path = DB_PATH):
        self.tools = {t.name: t for t in [SQLTool(db_path), SpendSimulator(db_path)]}
        if retriever is not None:
            doc_tool = DocSearchTool(retriever)
            self.tools[doc_tool.name] = doc_tool

    def specs(self) -> list[dict]:
        return [t.spec() for t in self.tools.values()]

    def call(self, name: str, arguments: dict | str) -> ToolResult:
        tool = self.tools.get(name)
        if tool is None:
            return ToolResult.error(f"unknown tool '{name}'; available: {sorted(self.tools)}")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments or "{}")
            except json.JSONDecodeError as e:
                return ToolResult.error(f"arguments are not valid JSON: {e}")
        try:
            return tool.run(**arguments)
        except TypeError as e:
            return ToolResult.error(f"bad arguments for {name}: {e}")


def default_registry() -> ToolRegistry:
    from mmm_rag.ingest.documents import load_chunks
    from mmm_rag.retrieval.embedders import get_embedder
    from mmm_rag.retrieval.retriever import Retriever

    return ToolRegistry(Retriever.load(load_chunks(), get_embedder("bge")))


def main() -> None:
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    name, args = sys.argv[1], sys.argv[2]
    registry = default_registry() if name == "search_docs" else ToolRegistry()
    result = registry.call(name, args)
    print(result.content)
    for c in result.citations:
        print(f"[source] {c.source}: {c.locator}")


if __name__ == "__main__":
    main()
