"""Hybrid retriever: dense embeddings + BM25, merged with reciprocal rank fusion."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from mmm_rag.brand import get_brand
from mmm_rag.ingest.documents import Chunk
from mmm_rag.retrieval.embedders import Embedder
from mmm_rag.retrieval.stores import BM25Index, NumpyVectorStore, reciprocal_rank_fusion

MODES = ("bm25", "dense", "hybrid")

def channel_synonyms(cfg: dict) -> dict[str, str]:
    """Everyday word -> the channel name the documents use, from each channel's aliases in brand.yaml.

    The documents never say that Print means newspapers or OOH means billboards, so neither BM25 nor the
    embedding model can bridge it.
    """
    return {alias.lower(): c["label"].lower() for c in cfg["channels"].values() for alias in c.get("aliases", [])}


def expand_query(query: str, synonyms: dict[str, str] | None = None) -> str:
    """Appends the channel name for any everyday channel word in the query (default: the active brand's)."""
    synonyms = channel_synonyms(get_brand().config) if synonyms is None else synonyms
    extra = sorted({synonyms[w] for w in re.findall(r"[a-z]+", query.lower()) if w in synonyms})
    return f"{query} {' '.join(extra)}" if extra else query


class StaleIndexError(RuntimeError):
    pass


@dataclass
class SearchResult:
    chunk: Chunk
    score: float
    rank: int
    dense_rank: int | None = None
    bm25_rank: int | None = None


def fingerprint(chunks: list[Chunk]) -> str:
    h = hashlib.sha1()
    for c in chunks:
        h.update(c.chunk_id.encode())
        h.update(c.text.encode())
    return h.hexdigest()


class Retriever:
    def __init__(self, chunks: list[Chunk], embedder: Embedder, vectors: np.ndarray | None = None,
                 synonyms: dict[str, str] | None = None):
        self.chunks = chunks
        self.embedder = embedder
        self.synonyms = channel_synonyms(get_brand().config) if synonyms is None else synonyms
        if vectors is None:
            vectors = embedder.embed_documents([c.text for c in chunks])
        if len(vectors) != len(chunks):
            raise ValueError("one vector per chunk is required")
        self.vectors = np.asarray(vectors, dtype=np.float32)
        self.dense = NumpyVectorStore(self.vectors)
        self.bm25 = BM25Index([c.text for c in chunks])

    # ------------------------------------------------------------ persistence

    def save(self, index_dir: Path | None = None) -> Path:
        index_dir = index_dir or get_brand().index_dir
        index_dir.mkdir(parents=True, exist_ok=True)
        np.save(index_dir / "vectors.npy", self.vectors)
        manifest = {"embedder": self.embedder.name, "n_chunks": len(self.chunks),
                    "dim": int(self.vectors.shape[1]), "fingerprint": fingerprint(self.chunks)}
        (index_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
        return index_dir

    @classmethod
    def load(cls, chunks: list[Chunk], embedder: Embedder, index_dir: Path | None = None,
             synonyms: dict[str, str] | None = None) -> "Retriever":
        index_dir = index_dir or get_brand().index_dir
        manifest_path = index_dir / "manifest.json"
        if not manifest_path.exists():
            raise StaleIndexError("no index found; run python -m mmm_rag.retrieval.build")
        manifest = json.loads(manifest_path.read_text())
        if manifest["embedder"] != embedder.name:
            raise StaleIndexError(f"index was built with {manifest['embedder']}, not {embedder.name}; rebuild it")
        if manifest["fingerprint"] != fingerprint(chunks):
            raise StaleIndexError("chunks changed since the index was built; run python -m mmm_rag.retrieval.build")
        return cls(chunks, embedder, np.load(index_dir / "vectors.npy"), synonyms)

    # ------------------------------------------------------------ search

    def _allowed(self, filters: dict | None) -> np.ndarray | None:
        if not filters:
            return None
        mask = np.ones(len(self.chunks), dtype=bool)
        for field, wanted in filters.items():
            values = wanted if isinstance(wanted, (list, tuple, set)) else [wanted]
            mask &= np.array([getattr(c, field) in values for c in self.chunks])
        return mask

    def search(self, query: str, k: int = 5, mode: str = "hybrid", filters: dict | None = None) -> list[SearchResult]:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        allowed = self._allowed(filters)
        depth = max(4 * k, 20)
        query = expand_query(query, self.synonyms)

        dense_hits = self.dense.search(self.embedder.embed_query(query), depth, allowed) if mode != "bm25" else []
        bm25_hits = self.bm25.search(query, depth, allowed) if mode != "dense" else []
        dense_rank = {i: r for r, (i, _) in enumerate(dense_hits, start=1)}
        bm25_rank = {i: r for r, (i, _) in enumerate(bm25_hits, start=1)}

        if mode == "dense":
            ranked = dense_hits
        elif mode == "bm25":
            ranked = bm25_hits
        else:
            ranked = reciprocal_rank_fusion([[i for i, _ in dense_hits], [i for i, _ in bm25_hits]])

        return [SearchResult(self.chunks[i], score, rank, dense_rank.get(i), bm25_rank.get(i))
                for rank, (i, score) in enumerate(ranked[:k], start=1)]
