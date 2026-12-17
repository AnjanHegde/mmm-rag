"""Brands: each one is a folder under brands/ with a brand.yaml, its inputs, its evaluation and its build.

    brands/<slug>/
      brand.yaml              identity, channels, markets, currency (and generator settings if synthetic)
      inputs/model_outputs/   MMM output tables (CSV)
      inputs/docs/            readout deck (.pptx) and documents (.md)
      evaluation/             golden set, retrieval set, runs, scorecard
      build/                  DuckDB, chunks and search index, rebuilt from inputs

Any folder with a brand.yaml is a brand, so adding one needs no code change.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
BRANDS_DIR = ROOT / "brands"
BRAND_ENV = "MMM_BRAND"


@dataclass(frozen=True)
class Brand:
    slug: str
    root: Path

    @property
    def config_path(self) -> Path:
        return self.root / "brand.yaml"

    @property
    def outputs_dir(self) -> Path:
        return self.root / "inputs" / "model_outputs"

    @property
    def docs_dir(self) -> Path:
        return self.root / "inputs" / "docs"

    @property
    def build_dir(self) -> Path:
        return self.root / "build"

    @property
    def db_path(self) -> Path:
        return self.build_dir / "mmm.duckdb"

    @property
    def chunks_path(self) -> Path:
        return self.build_dir / "chunks.jsonl"

    @property
    def index_dir(self) -> Path:
        return self.build_dir / "index"

    @property
    def eval_dir(self) -> Path:
        return self.root / "evaluation"

    @property
    def golden_path(self) -> Path:
        return self.eval_dir / "golden_set.yaml"

    @property
    def retrieval_set_path(self) -> Path:
        return self.eval_dir / "retrieval_set.yaml"

    @property
    def retrieval_results_path(self) -> Path:
        return self.eval_dir / "retrieval_results.md"

    @property
    def runs_dir(self) -> Path:
        return self.eval_dir / "runs"

    @property
    def scorecard_path(self) -> Path:
        return self.eval_dir / "scorecard.md"

    @cached_property
    def config(self) -> dict:
        with open(self.config_path, encoding="utf-8") as f:
            return yaml.safe_load(f)


def list_brands(brands_dir: Path = BRANDS_DIR) -> list[str]:
    """Slugs of every folder under brands/ that has a brand.yaml, sorted."""
    return sorted(p.parent.name for p in brands_dir.glob("*/brand.yaml"))


def get_brand(slug: str | None = None, brands_dir: Path = BRANDS_DIR) -> Brand:
    """The named brand; else the MMM_BRAND environment variable; else the only brand there is."""
    available = list_brands(brands_dir)
    slug = slug or os.environ.get(BRAND_ENV)
    if not slug:
        if len(available) != 1:
            raise ValueError(f"Several brands found ({', '.join(available)}); choose one with --brand or "
                             f"{BRAND_ENV}." if available else f"No brands found in {brands_dir}.")
        slug = available[0]
    if slug not in available:
        raise ValueError(f"Unknown brand {slug!r}. Available: {', '.join(available) or 'none'}.")
    return Brand(slug, brands_dir / slug)


def is_synthetic(brand: Brand) -> bool:
    """True if the brand's outputs come from the synthetic generator (its brand.yaml has generator settings)."""
    return "seed" in brand.config


if __name__ == "__main__":
    # Prints one slug per line for scripts; --synthetic lists only brands the generator can rebuild
    import sys

    synthetic_only = "--synthetic" in sys.argv
    for s in list_brands():
        if not synthetic_only or is_synthetic(get_brand(s)):
            print(s)
