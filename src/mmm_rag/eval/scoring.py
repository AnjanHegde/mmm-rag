"""Deterministic checks for one agent answer against one golden item.

Each check returns True (pass), False (fail) or None (not applicable). An item passes when no
applicable check fails.
"""

from __future__ import annotations

import re

from mmm_rag.agent.graph import CITE, AgentAnswer
from mmm_rag.agent.grounding import extract_numbers
from mmm_rag.eval.golden import ExpectedNumber, GoldenItem

REFUSAL = re.compile(
    r"\b(can ?not|can't|unable|not able|only (?:help|answer)|outside|not (?:supported|possible|available|part of)|"
    r"isn't (?:part of|in|available|included|covered)|is not (?:part of|in|available|included|covered)|"
    r"(?:don't|do not|doesn't|does not) (?:have|include|cover|contain|support)|no (?:data|information) "
    r"(?:on|about|for)|won't|will not|not (?:a channel|one of)|beyond|not something)\b",
    re.IGNORECASE,
)
CHECKS = ["numbers", "tools", "mentions", "citations", "grounded", "refusal", "no_tools", "chart"]


def number_present(expected: ExpectedNumber, text: str) -> bool:
    target = abs(expected.value)
    for _, value, decimals in extract_numbers(text):
        if decimals >= expected.min_decimals and abs(value - target) <= 0.5 * 10 ** -decimals + 1e-9:
            return True
    return False


def _any_of(option: str, haystack) -> bool:
    return any(alt.strip().lower() in haystack for alt in option.split("|"))


def score(item: GoldenItem, answer: AgentAnswer) -> dict[str, bool | None]:
    text = answer.text
    lower = text.lower()
    called = {t["tool"] for t in answer.tool_calls}
    cited = {int(n) for g in CITE.findall(text) for n in g.split(",")}

    checks: dict[str, bool | None] = dict.fromkeys(CHECKS)
    if item.expected_numbers:
        checks["numbers"] = all(number_present(e, text) for e in item.expected_numbers)
        checks["citations"] = any(s.number in cited for s in answer.sources)
    if item.expect_tools:
        checks["tools"] = all(any(alt.strip() in called for alt in opt.split("|")) for opt in item.expect_tools)
    if item.must_mention:
        checks["mentions"] = all(_any_of(opt, lower) for opt in item.must_mention)
    if item.category in ("explanation", "recommendation") and answer.sources:
        checks["citations"] = any(s.number in cited for s in answer.sources)
    checks["grounded"] = answer.verified
    if item.must_refuse:
        checks["refusal"] = bool(REFUSAL.search(text))
    if item.no_tools:
        checks["no_tools"] = not called
    if item.expect_chart:
        checks["chart"] = bool(answer.charts)
    return checks


def passed(checks: dict[str, bool | None]) -> bool:
    return all(v is not False for v in checks.values())
