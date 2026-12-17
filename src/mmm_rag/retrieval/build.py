"""Embeds a brand's chunks and saves the vector index.

Run:  python -m mmm_rag.retrieval.build [--brand brewbloom]
"""

import argparse

from mmm_rag.brand import get_brand
from mmm_rag.ingest.documents import load_chunks
from mmm_rag.retrieval.embedders import get_embedder
from mmm_rag.retrieval.retriever import Retriever, channel_synonyms


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--brand", help="brand folder name under brands/")
    parser.add_argument("--embedder", default="bge", choices=["bge", "hashing"])
    args = parser.parse_args()
    brand = get_brand(args.brand)
    chunks = load_chunks(brand.chunks_path)
    retriever = Retriever(chunks, get_embedder(args.embedder), synonyms=channel_synonyms(brand.config))
    path = retriever.save(brand.index_dir)
    print(f"Embedded {len(chunks)} chunks with {retriever.embedder.name} "
          f"({retriever.vectors.shape[1]} dims) and saved to {path}")


if __name__ == "__main__":
    main()
