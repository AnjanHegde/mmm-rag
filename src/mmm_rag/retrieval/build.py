"""Embeds the chunks and saves the vector index.

Run:  python -m mmm_rag.retrieval.build
"""

import argparse

from mmm_rag.ingest.documents import load_chunks
from mmm_rag.retrieval.embedders import get_embedder
from mmm_rag.retrieval.retriever import Retriever


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--embedder", default="bge", choices=["bge", "hashing"])
    args = parser.parse_args()
    chunks = load_chunks()
    retriever = Retriever(chunks, get_embedder(args.embedder))
    path = retriever.save()
    print(f"Embedded {len(chunks)} chunks with {retriever.embedder.name} "
          f"({retriever.vectors.shape[1]} dims) and saved to {path}")


if __name__ == "__main__":
    main()
