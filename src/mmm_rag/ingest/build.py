"""Checks a brand's inputs, then builds its DuckDB database and document chunks.

Run:  python -m mmm_rag.ingest.build [--brand brewbloom]     (every brand if --brand is left out)
"""

import argparse
import sys
from collections import Counter

from mmm_rag.brand import Brand, get_brand, list_brands
from mmm_rag.ingest.documents import build_chunks
from mmm_rag.ingest.structured import build_database
from mmm_rag.validate import validate_brand


def build(brand: Brand) -> bool:
    report = validate_brand(brand)
    for w in report.warnings:
        print(f"{brand.slug}: warning: {w}")
    if not report.ok:
        print(f"{brand.slug}: not built; fix these first:")
        for e in report.errors:
            print(f"  error: {e}")
        return False
    print(f"Wrote {build_database(brand.outputs_dir, brand.db_path, brand.config)}")
    chunks = build_chunks(brand=brand)
    counts = ", ".join(f"{k}: {v}" for k, v in sorted(Counter(c.doc_type for c in chunks).items()))
    print(f"Wrote {len(chunks)} chunks to {brand.chunks_path} ({counts})")
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--brand", help="brand folder name under brands/ (default: every brand)")
    slug = parser.parse_args().brand
    results = [build(get_brand(s)) for s in ([slug] if slug else list_brands())]
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
