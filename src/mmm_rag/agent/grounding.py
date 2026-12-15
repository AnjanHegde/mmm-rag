"""Checks that every number in an answer appears in the evidence the tools returned.

A number in the answer is supported if some evidence number rounds to it at the answer's precision,
directly or as a percentage (0.258 supports 25.8%). Citation markers like [2] and small counts are ignored.
"""

from __future__ import annotations

import re

NUMBER = re.compile(r"(?<![\w.])[-+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
CITATION = re.compile(r"\[\d+(?:\s*,\s*\d+)*\]")
SMALL_INT_LIMIT = 10


def _parse(token: str) -> tuple[float, int]:
    clean = token.replace(",", "").replace("−", "-").lstrip("+")
    decimals = len(clean.split(".")[1]) if "." in clean else 0
    return abs(float(clean)), decimals


def extract_numbers(text: str) -> list[tuple[str, float, int]]:
    """(original token, absolute value, decimal places) for each number in the text."""
    text = CITATION.sub(" ", text)
    out = []
    for m in NUMBER.finditer(text):
        value, decimals = _parse(m.group())
        out.append((m.group(), value, decimals))
    return out


def evidence_values(texts: list[str]) -> set[float]:
    values = set()
    for t in texts:
        for _, v, _ in extract_numbers(t):
            values.add(v)
    return values


def _supported(value: float, decimals: int, evidence: set[float]) -> bool:
    tol = 0.5 * 10 ** -decimals + 1e-9
    return any(abs(e - value) <= tol or abs(e * 100 - value) <= tol for e in evidence)


def unsupported_numbers(answer: str, evidence_texts: list[str]) -> list[str]:
    evidence = evidence_values(evidence_texts)
    missing = []
    for token, value, decimals in extract_numbers(answer):
        if decimals == 0 and value <= SMALL_INT_LIMIT:
            continue
        if not _supported(value, decimals, evidence) and token not in missing:
            missing.append(token)
    return missing
