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

from mmm_rag.brand import Brand, get_brand
from mmm_rag.tools.base import ToolResult
from mmm_rag.tools.docs_search import DocSearchTool
from mmm_rag.tools.plot import PlotTool
from mmm_rag.tools.simulator import SpendSimulator
from mmm_rag.tools.sql import SQLTool


class ToolRegistry:
    """Tools over one brand's data: its database by default, or db_path (with cfg) if given."""

    def __init__(self, retriever=None, db_path: Path | None = None, cfg: dict | None = None,
                 brand: Brand | None = None):
        if db_path is None or cfg is None:
            brand = brand or get_brand()
        db_path = db_path or brand.db_path
        cfg = cfg or brand.config
        sql = SQLTool(db_path, cfg)
        self.tools = {t.name: t for t in [sql, SpendSimulator(db_path, cfg), PlotTool(sql_tool=sql)]}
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


def default_registry(brand: Brand | None = None) -> ToolRegistry:
    from mmm_rag.ingest.documents import load_chunks
    from mmm_rag.retrieval.embedders import get_embedder
    from mmm_rag.retrieval.retriever import Retriever, channel_synonyms

    brand = brand or get_brand()
    retriever = Retriever.load(load_chunks(brand.chunks_path), get_embedder("bge"), brand.index_dir,
                               channel_synonyms(brand.config))
    return ToolRegistry(retriever, brand=brand)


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
