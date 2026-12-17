"""Command-line search, for trying questions by hand.

Run:  python -m mmm_rag.retrieval.search "Should we cut Print?" [--mode hybrid] [--k 5]
"""

import argparse

from mmm_rag.brand import get_brand
from mmm_rag.ingest.documents import load_chunks
from mmm_rag.retrieval.embedders import get_embedder
from mmm_rag.retrieval.retriever import MODES, Retriever, channel_synonyms


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("--mode", default="hybrid", choices=MODES)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--doc-type", default=None)
    parser.add_argument("--embedder", default="bge", choices=["bge", "hashing"])
    parser.add_argument("--brand", help="brand folder name under brands/")
    args = parser.parse_args()
    brand = get_brand(args.brand)
    retriever = Retriever.load(load_chunks(brand.chunks_path), get_embedder(args.embedder), brand.index_dir,
                               channel_synonyms(brand.config))
    filters = {"doc_type": args.doc_type} if args.doc_type else None
    for r in retriever.search(args.query, k=args.k, mode=args.mode, filters=filters):
        print(f"{r.rank}. [{r.chunk.doc_type}] {r.chunk.title}  "
              f"(score {r.score:.4f}, dense #{r.dense_rank}, bm25 #{r.bm25_rank})")


if __name__ == "__main__":
    main()
