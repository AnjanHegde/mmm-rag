"""Builds a brand's DuckDB database and document chunks.

Run:  python -m mmm_rag.ingest.build [--brand brewbloom]
"""

import argparse
from collections import Counter

from mmm_rag.brand import get_brand
from mmm_rag.ingest.documents import build_chunks
from mmm_rag.ingest.structured import build_database


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--brand", help="brand folder name under brands/")
    brand = get_brand(parser.parse_args().brand)
    print(f"Wrote {build_database(brand.outputs_dir, brand.db_path, brand.config)}")
    chunks = build_chunks(brand=brand)
    counts = ", ".join(f"{k}: {v}" for k, v in sorted(Counter(c.doc_type for c in chunks).items()))
    print(f"Wrote {len(chunks)} chunks to {brand.chunks_path} ({counts})")


if __name__ == "__main__":
    main()
