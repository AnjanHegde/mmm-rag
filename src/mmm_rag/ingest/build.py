"""Builds the DuckDB database and the document chunks.

Run:  python -m mmm_rag.ingest.build
"""

from collections import Counter

from mmm_rag.ingest.documents import CHUNKS_PATH, build_chunks
from mmm_rag.ingest.structured import build_database


def main() -> None:
    print(f"Wrote {build_database()}")
    chunks = build_chunks()
    counts = ", ".join(f"{k}: {v}" for k, v in sorted(Counter(c.doc_type for c in chunks).items()))
    print(f"Wrote {len(chunks)} chunks to {CHUNKS_PATH} ({counts})")


if __name__ == "__main__":
    main()
