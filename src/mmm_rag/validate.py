"""Checks that a brand folder has everything the build needs, before anything is built from it.

Run:  python -m mmm_rag.validate [--brand frostleaf]     (every brand if --brand is left out)
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field

import pandas as pd

from mmm_rag.brand import Brand, get_brand, list_brands

CONFIG_KEYS = ["brand", "category", "country", "currency_unit", "currency_symbol", "currency_word",
               "model_version", "markets", "channels", "trusted_spend_range", "credible_interval"]

# Columns each output table must have; weekly_input also needs spend_<channel> for every channel
COLUMNS = {
    "weekly_input": ["week", "market", "sales"],
    "contributions_weekly": ["week", "market", "driver", "driver_type", "contribution", "model_version"],
    "decomposition_summary": ["market", "driver", "driver_type", "contribution", "share_of_sales", "model_version"],
    "channel_summary": ["period", "channel", "channel_label", "market", "spend", "contribution", "roi",
                        "roi_lower", "roi_upper", "mroi", "share_of_media_contribution", "model_version"],
    "response_curve_params": ["channel", "market", "beta", "theta", "k", "shape", "mean_weekly_spend",
                              "max_weekly_spend", "model_version"],
    "response_curves": ["channel", "market", "spend_multiplier", "spend", "contribution", "roi",
                        "within_trusted_range", "model_version"],
    "budget_scenarios": ["channel", "current_spend", "optimal_spend", "change_pct", "current_contribution",
                         "optimal_contribution", "scenario", "model_version"],
    "model_fit": ["market", "r2", "mape_pct", "n_weeks", "model_version"],
}
CHANNEL_TABLES = ["channel_summary", "response_curve_params", "response_curves", "budget_scenarios"]
MARKET_TABLES = ["weekly_input", "channel_summary", "model_fit"]


@dataclass
class Report:
    brand: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _check_config(cfg: dict, r: Report) -> None:
    missing = [k for k in CONFIG_KEYS if k not in cfg]
    if missing:
        r.errors.append(f"brand.yaml is missing {', '.join(missing)}")
    if not cfg.get("markets"):
        r.errors.append("brand.yaml lists no markets")
    for ch, c in (cfg.get("channels") or {}).items():
        if not isinstance(c, dict) or "label" not in c:
            r.errors.append(f"brand.yaml: channel {ch!r} has no label")
    rng = cfg.get("trusted_spend_range")
    if rng is not None and not (isinstance(rng, list) and len(rng) == 2 and rng[0] < 1 < rng[1]):
        r.errors.append("brand.yaml: trusted_spend_range must be [low, high] with low < 1 < high")
    ci = cfg.get("credible_interval")
    if ci is not None and not 0 < ci < 1:
        r.errors.append("brand.yaml: credible_interval must be between 0 and 1, e.g. 0.9")


def _check_tables(brand: Brand, cfg: dict, r: Report) -> None:
    channels, markets = set(cfg.get("channels") or {}), set(cfg.get("markets") or {})
    for table, columns in COLUMNS.items():
        path = brand.outputs_dir / f"{table}.csv"
        if not path.exists():
            r.errors.append(f"missing {path.relative_to(brand.root).as_posix()}")
            continue
        df = pd.read_csv(path)
        needed = columns + ([f"spend_{ch}" for ch in sorted(channels)] if table == "weekly_input" else [])
        if absent := [c for c in needed if c not in df.columns]:
            r.errors.append(f"{table}.csv is missing columns {', '.join(absent)}")
            continue
        if table in CHANNEL_TABLES and (found := set(df.channel)) != channels:
            r.errors.append(f"{table}.csv channels {_diff(found, channels)}")
        if table in MARKET_TABLES and (found := set(df.market) - {"ALL"}) != markets:
            r.errors.append(f"{table}.csv markets {_diff(found, markets)}")
        if "model_version" in df.columns and (versions := set(df.model_version) - {cfg.get("model_version")}):
            r.errors.append(f"{table}.csv has model_version {', '.join(sorted(map(str, versions)))}, "
                            f"but brand.yaml says {cfg.get('model_version')}")


def _diff(found: set, expected: set) -> str:
    parts = []
    if extra := found - expected:
        parts.append(f"not in brand.yaml: {', '.join(sorted(map(str, extra)))}")
    if missing := expected - found:
        parts.append(f"missing: {', '.join(sorted(missing))}")
    return "; ".join(parts)


def validate_brand(brand: Brand) -> Report:
    r = Report(brand.slug)
    if not brand.config_path.exists():
        r.errors.append("missing brand.yaml")
        return r
    cfg = brand.config or {}
    _check_config(cfg, r)
    _check_tables(brand, cfg, r)
    if not list(brand.docs_dir.glob("*.pptx")) and not list(brand.docs_dir.glob("*.md")):
        r.errors.append("inputs/docs has no readout deck (.pptx) or documents (.md) to search")
    for path, use in [(brand.golden_path, "agent evaluation"), (brand.retrieval_set_path, "retrieval evaluation")]:
        if not path.exists():
            r.warnings.append(f"no {path.relative_to(brand.root).as_posix()}, so {use} is skipped")
    return r


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--brand", help="brand folder name under brands/ (default: every brand)")
    args = parser.parse_args()
    slugs = [args.brand] if args.brand else list_brands()
    reports = [validate_brand(get_brand(s)) for s in slugs]
    for r in reports:
        print(f"{r.brand}: {'ok' if r.ok else 'FAILED'}")
        for e in r.errors:
            print(f"  error: {e}")
        for w in r.warnings:
            print(f"  warning: {w}")
    sys.exit(0 if all(r.ok for r in reports) else 1)


if __name__ == "__main__":
    main()
