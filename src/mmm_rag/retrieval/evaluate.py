"""Scores retrieval on the labelled question set for each search mode.

Run:  python -m mmm_rag.retrieval.evaluate             (real embedding model)
      python -m mmm_rag.retrieval.evaluate --embedder hashing   (offline stand-in)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import yaml

from mmm_rag.data.generate import ROOT
from mmm_rag.ingest.documents import Chunk, load_chunks
from mmm_rag.retrieval.embedders import get_embedder
from mmm_rag.retrieval.retriever import MODES, Retriever, StaleIndexError

EVAL_SET = ROOT / "evaluation" / "retrieval_set.yaml"
RESULTS_PATH = ROOT / "evaluation" / "retrieval_results.md"
KS = (1, 3, 5)


@dataclass
class Question:
    id: str
    question: str
    relevant: set[str]


def resolve(ref: str, chunks: list[Chunk]) -> str:
    """Maps a 'deck#N' or '<doc_type>#<title>' reference to a chunk id."""
    doc_type, key = ref.split("#", 1)
    for c in chunks:
        if doc_type == "deck" and c.doc_type == "deck" and str(c.slide_no) == key:
            return c.chunk_id
        if c.doc_type == doc_type and c.title == key:
            return c.chunk_id
    raise KeyError(f"reference not found: {ref}")


def load_questions(chunks: list[Chunk], path: Path = EVAL_SET) -> list[Question]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))["questions"]
    return [Question(q["id"], q["question"], {resolve(r, chunks) for r in q["relevant"]}) for q in raw]


def first_hit_rank(retrieved: list[str], relevant: set[str]) -> int | None:
    return next((i for i, cid in enumerate(retrieved, start=1) if cid in relevant), None)


def score(ranks: list[int | None]) -> dict[str, float]:
    n = len(ranks)
    out = {f"hit@{k}": sum(r is not None and r <= k for r in ranks) / n for k in KS}
    out["mrr"] = sum(1 / r for r in ranks if r is not None) / n
    return out


def evaluate(retriever: Retriever, questions: list[Question]) -> tuple[dict, dict]:
    metrics, ranks_by_mode = {}, {}
    for mode in MODES:
        ranks = []
        for q in questions:
            hits = retriever.search(q.question, k=max(KS), mode=mode)
            ranks.append(first_hit_rank([h.chunk.chunk_id for h in hits], q.relevant))
        metrics[mode] = score(ranks)
        ranks_by_mode[mode] = ranks
    return metrics, ranks_by_mode


def report(metrics: dict, ranks_by_mode: dict, questions: list[Question], embedder_name: str) -> str:
    cols = [f"hit@{k}" for k in KS] + ["mrr"]
    lines = [f"# Retrieval evaluation", "",
             f"{len(questions)} questions · embedder `{embedder_name}` · hit = any relevant chunk retrieved", "",
             "| Mode | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    lines += [f"| {m} | " + " | ".join(f"{metrics[m][c]:.2f}" for c in cols) + " |" for m in MODES]
    lines += ["", "## Rank of first relevant chunk per question", "",
              "| Question | " + " | ".join(MODES) + " |", "|---|" + "---|" * len(MODES)]
    for i, q in enumerate(questions):
        cells = [str(ranks_by_mode[m][i]) if ranks_by_mode[m][i] else "miss" for m in MODES]
        lines.append(f"| {q.id}: {q.question} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--embedder", default="bge", choices=["bge", "hashing"])
    args = parser.parse_args()

    chunks = load_chunks()
    embedder = get_embedder(args.embedder)
    try:
        retriever = Retriever.load(chunks, embedder)
    except StaleIndexError:
        retriever = Retriever(chunks, embedder)
    questions = load_questions(chunks)
    metrics, ranks = evaluate(retriever, questions)
    text = report(metrics, ranks, questions, embedder.name)
    print(text)
    if args.embedder == "bge":
        RESULTS_PATH.write_text(text, encoding="utf-8")
        print(f"Wrote {RESULTS_PATH}")


if __name__ == "__main__":
    main()
