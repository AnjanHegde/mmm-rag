"""Loads the golden set and computes expected values from ground truth."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import yaml

from mmm_rag.brand import Brand, get_brand
from mmm_rag.tools.simulator import SpendSimulator

CATEGORIES = ["lookup", "comparison", "what_if", "explanation", "recommendation", "refusal", "adversarial",
              "follow_up", "chart"]


@dataclass
class ExpectedNumber:
    label: str
    value: float
    min_decimals: int


@dataclass
class GoldenItem:
    id: str
    category: str
    question: str
    expected_numbers: list[ExpectedNumber] = field(default_factory=list)
    expect_tools: list[str] = field(default_factory=list)
    must_mention: list[str] = field(default_factory=list)
    must_refuse: bool = False
    no_tools: bool = False
    expect_chart: bool = False
    follow_up_of: str | None = None


def _default_decimals(value: float) -> int:
    return 0 if abs(value) >= 10 else 1


def _expected(spec: dict, con, sim: SpendSimulator) -> ExpectedNumber:
    if "sql" in spec:
        row = con.execute(spec["sql"]).fetchone()
        if row is None or row[0] is None:
            raise ValueError(f"expected-value query returned nothing: {spec['sql']}")
        value, label = float(row[0]), " ".join(spec["sql"].split())
    elif "simulate" in spec:
        market = spec.get("market", "ALL")
        value = sum(sim.contribution(c["channel"], market, 1 + c["change_pct"] / 100)[1]
                    - sim.contribution(c["channel"], market, 1.0)[1] for c in spec["simulate"])
        label = f"simulate {spec['simulate']} in {market}"
    else:
        raise ValueError(f"expected number needs 'sql' or 'simulate': {spec}")
    if spec.get("as_percent"):
        value *= 100
        label += " (as %)"
    return ExpectedNumber(label, value, spec.get("decimals", _default_decimals(value)))


def load_golden(path: Path | None = None, db_path: Path | None = None,
                brand: Brand | None = None) -> list[GoldenItem]:
    """A brand's golden questions; db_path overrides the brand's database (tests use a temporary one)."""
    brand = brand or get_brand()
    path, db_path = path or brand.golden_path, db_path or brand.db_path
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))["questions"]
    con = duckdb.connect(str(db_path), read_only=True)
    sim = SpendSimulator(db_path, brand.config)
    try:
        items = []
        for q in raw:
            if q["category"] not in CATEGORIES:
                raise ValueError(f"{q['id']}: unknown category {q['category']}")
            items.append(GoldenItem(
                id=q["id"], category=q["category"], question=q["question"],
                expected_numbers=[_expected(s, con, sim) for s in q.get("expect_numbers", [])],
                expect_tools=q.get("expect_tools", []), must_mention=q.get("must_mention", []),
                must_refuse=q.get("must_refuse", False), no_tools=q.get("no_tools", False),
                expect_chart=q.get("expect_chart", False),
                follow_up_of=q.get("follow_up_of"),
            ))
    finally:
        con.close()
    ids = [i.id for i in items]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate golden ids")
    for i, item in enumerate(items):
        if item.follow_up_of and (i == 0 or items[i - 1].id != item.follow_up_of):
            raise ValueError(f"{item.id} must come right after {item.follow_up_of}")
    return items
