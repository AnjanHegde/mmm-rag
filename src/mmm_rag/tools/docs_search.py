"""Document search tool: retrieves deck slides and document sections with citations."""

from __future__ import annotations

from mmm_rag.retrieval.retriever import Retriever
from mmm_rag.tools.base import Citation, ToolResult

DOC_TYPES = ["deck", "model_card", "variable_dictionary", "caveats_faq"]


class DocSearchTool:
    name = "search_docs"

    def __init__(self, retriever: Retriever, k: int = 4):
        self.retriever = retriever
        self.k = k

    def spec(self) -> dict:
        return {
            "name": self.name,
            "description": (
                "Search the MMM readout deck (slides with speaker notes), model card, variable dictionary and "
                "caveats/FAQ. Use this for explanations, methodology, definitions, recommendations and "
                "limitations. For exact numbers prefer query_mmm_data."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What to look for, in natural language."},
                    "doc_type": {"type": "string", "enum": DOC_TYPES,
                                 "description": "Optional: restrict to one document type."},
                },
                "required": ["query"],
            },
        }

    def run(self, query: str, doc_type: str | None = None) -> ToolResult:
        if not query or not query.strip():
            return ToolResult.error("empty query")
        if doc_type is not None and doc_type not in DOC_TYPES:
            return ToolResult.error(f"unknown doc_type '{doc_type}'; use one of {DOC_TYPES}")
        filters = {"doc_type": doc_type} if doc_type else None
        results = self.retriever.search(query, k=self.k, filters=filters)
        if not results:
            return ToolResult(ok=True, content="No matching documents found.")
        blocks, citations = [], []
        for r in results:
            c = r.chunk
            locator = f"slide-{c.slide_no}" if c.slide_no else " > ".join(c.section_path[1:]) or c.title
            blocks.append(f"[{r.rank}] Source: {c.source_file}, {locator}\n{c.text}")
            citations.append(Citation(c.source_file, locator, c.chunk_id))
        return ToolResult(ok=True, content="\n\n---\n\n".join(blocks), citations=citations)
