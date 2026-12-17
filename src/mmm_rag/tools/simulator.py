"""What-if spend simulator built on the model's response curves.

Scales each channel's actual weekly spend plan by (1 + change_pct / 100) and recomputes contribution with
the same adstock and saturation transforms used to generate the data. Changes outside the trusted spend
range are refused, because the curves are not reliable there.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np

from mmm_rag.brand import get_brand
from mmm_rag.data.generate import load_config
from mmm_rag.data.transforms import media_response
from mmm_rag.tools.base import Citation, ToolResult, markdown_table


class SpendSimulator:
    name = "simulate_spend"

    def __init__(self, db_path: Path | None = None, cfg: dict | None = None):
        db_path = db_path or get_brand().db_path
        cfg = cfg or load_config()
        self.channels = list(cfg["channels"])
        self.labels = {c: v["label"] for c, v in cfg["channels"].items()}
        self.markets = list(cfg["markets"])
        self.low, self.high = cfg["trusted_spend_range"]
        self.version = cfg["model_version"]
        self.unit, self.word = cfg["currency_unit"], cfg["currency_word"]

        con = duckdb.connect(str(db_path), read_only=True)
        try:
            weekly = con.execute("SELECT * FROM weekly_input ORDER BY market, week").df()
            params = con.execute("SELECT channel, market, beta, theta, k, shape FROM response_curve_params").df()
        finally:
            con.close()
        self.spend = {(ch, m): weekly.loc[weekly.market == m, f"spend_{ch}"].to_numpy()
                      for ch in self.channels for m in self.markets}
        self.params = {(r.channel, r.market): dict(beta=r.beta, theta=r.theta, k=r.k, shape=r.shape)
                       for r in params.itertuples()}

    def spec(self) -> dict:
        return {
            "name": self.name,
            "description": (
                "Simulate the effect of changing media spend on sales over the full model period "
                f"({self.version}). Each channel's actual weekly plan is scaled by the given percentage. "
                f"Changes must keep each channel between {self.low}x and {self.high}x of its current spend "
                f"(i.e. {int((self.low - 1) * 100)}% to +{int((self.high - 1) * 100)}%); larger changes are "
                "refused because the response curves are not reliable there. Use this for 'what if we "
                f"increase/cut/move budget' questions. Money is in {self.unit}."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "changes": {
                        "type": "array",
                        "description": "Spend changes to apply. Channels not listed stay unchanged.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "channel": {"type": "string", "enum": self.channels},
                                "change_pct": {"type": "number",
                                               "description": "Percentage change, e.g. 20 for +20%, -10 for -10%."},
                            },
                            "required": ["channel", "change_pct"],
                        },
                    },
                    "market": {"type": "string", "enum": self.markets + ["ALL"],
                               "description": "Market to simulate; ALL applies the change in every market."},
                },
                "required": ["changes"],
            },
        }

    def contribution(self, channel: str, market: str, multiplier: float) -> tuple[float, float]:
        """Total (spend, contribution) for one channel over the full period at a spend multiplier."""
        markets = self.markets if market == "ALL" else [market]
        spend = sum(self.spend[(channel, m)].sum() * multiplier for m in markets)
        contrib = sum(media_response(self.spend[(channel, m)] * multiplier, **self.params[(channel, m)]).sum()
                      for m in markets)
        return float(spend), float(contrib)

    def run(self, changes: list[dict], market: str = "ALL") -> ToolResult:
        if market != "ALL" and market not in self.markets:
            return ToolResult.error(f"unknown market '{market}'; use one of {self.markets + ['ALL']}")
        if not changes:
            return ToolResult.error("no changes given")

        parsed: dict[str, float] = {}
        for item in changes:
            ch = str(item.get("channel", "")).lower()
            if ch not in self.channels:
                return ToolResult.error(f"unknown channel '{item.get('channel')}'; use one of {self.channels}")
            if ch in parsed:
                return ToolResult.error(f"channel '{ch}' listed more than once")
            try:
                pct = float(item["change_pct"])
            except (KeyError, TypeError, ValueError):
                return ToolResult.error(f"change_pct for '{ch}' must be a number")
            mult = 1 + pct / 100
            if not (self.low - 1e-9 <= mult <= self.high + 1e-9):
                return ToolResult.error(
                    f"{self.labels[ch]} change of {pct:+g}% is outside the trusted range "
                    f"({int((self.low - 1) * 100)}% to +{int((self.high - 1) * 100)}%). The response curves are "
                    "only reliable near spend levels the model has seen, so this cannot be simulated. "
                    "Suggest a change within the range or an in-market test."
                )
            parsed[ch] = mult

        rows, totals = [], np.zeros(4)
        for ch, mult in parsed.items():
            s0, c0 = self.contribution(ch, market, 1.0)
            s1, c1 = self.contribution(ch, market, mult)
            rows.append((self.labels[ch], f"{(mult - 1) * 100:+g}%", s0, s1, c0, c1, c1 - c0))
            totals += [s0, s1, c0, c1]

        d_spend, d_contrib = totals[1] - totals[0], totals[3] - totals[2]
        rows.append(("Total", "", *totals, d_contrib))
        table = markdown_table(["Channel", "Change", "Current spend", "New spend", "Current contribution",
                                "New contribution", "Change in contribution"], rows)
        summary = [f"Market: {market}. Full model period. Money in {self.unit}.",
                   f"Net change in spend: {d_spend:+,.1f}. Net change in media-driven sales: {d_contrib:+,.1f}."]
        # Rounded inputs can leave a tiny residual on a same-budget plan; treat <0.01% as unchanged
        if abs(d_spend) > 1e-4 * totals[0]:
            summary.append(f"Incremental ROI of the change: {d_contrib / d_spend:.2f} "
                           f"(change in sales per {self.word} of change in spend).")
        else:
            summary.append("Total spend is unchanged, so this is a pure reallocation.")
        locator = ", ".join(f"{ch} {(m - 1) * 100:+g}%" for ch, m in parsed.items()) + f" in {market}"
        return ToolResult(ok=True, content=table + "\n\n" + "\n".join(summary),
                          citations=[Citation("simulator", f"{locator} ({self.version} response curves)")])
