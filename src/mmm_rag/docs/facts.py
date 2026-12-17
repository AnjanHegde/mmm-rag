"""Single source of numbers for the deck and documents.

Every figure that appears in a slide, speaker note or document is computed here
from the Step 1 output tables, so regenerating the data regenerates the story.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from mmm_rag.brand import Brand, get_brand
from mmm_rag.data.generate import load_config

CONTROLS = ["price", "distribution", "competitor_promo"]


def driver_labels(cfg: dict) -> dict[str, str]:
    """Display name of every driver in the decomposition: base, seasonality, controls, channels, residual."""
    return {"base": "Base", "seasonality": "Seasonality",
            **{c: c.replace("_", " ").capitalize() for c in CONTROLS},
            **{ch: c["label"] for ch, c in cfg["channels"].items()}, "residual": "Unexplained"}


def money_formatter(cfg: dict):
    """Formats an amount the way the brand writes money: "INR lakh" -> ₹1,234 lakh, "USD thousand" -> $1,234 thousand."""
    scale = "".join(f" {w}" for w in cfg["currency_unit"].split()[1:])
    return lambda x: f"{'-' if round(x) < 0 else ''}{cfg['currency_symbol']}{abs(x):,.0f}{scale}"


def load_tables(out_dir: Path | None = None) -> dict[str, pd.DataFrame]:
    out_dir = out_dir or get_brand().outputs_dir
    names = ["weekly_input", "contributions_weekly", "decomposition_summary", "channel_summary",
             "response_curve_params", "response_curves", "budget_scenarios", "model_fit"]
    return {n: pd.read_csv(out_dir / f"{n}.csv") for n in names}


def build_facts(tables: dict[str, pd.DataFrame] | None = None, cfg: dict | None = None,
                brand: Brand | None = None) -> dict:
    brand = brand or get_brand()
    t = tables or load_tables(brand.outputs_dir)
    cfg = cfg or load_config(brand=brand)
    labels = {ch: c["label"] for ch, c in cfg["channels"].items()}
    media = list(cfg["channels"])

    s = t["channel_summary"]
    full = s[(s.period == "FULL") & (s.market == "ALL")].set_index("channel").loc[media]
    channels = {
        ch: {
            "label": labels[ch], "spend": r.spend, "contribution": r.contribution, "roi": r.roi,
            "roi_lower": r.roi_lower, "roi_upper": r.roi_upper, "mroi": r.mroi,
            "share": r.share_of_media_contribution,
        }
        for ch, r in full.iterrows()
    }

    dec = t["decomposition_summary"]
    dec_all = dec[dec.market == "ALL"].set_index("driver")
    media_share = dec_all.loc[media, "share_of_sales"].sum()

    weekly = t["weekly_input"].assign(year=lambda d: d.week.str[:4])
    sales_by_year = weekly.groupby("year")["sales"].sum()
    weeks_by_year = weekly.groupby("year")["week"].nunique()
    avg_weekly_sales = sales_by_year / weeks_by_year
    years = list(sales_by_year.index)

    contrib = t["contributions_weekly"].assign(year=lambda d: d.week.str[:4])
    by_year = contrib.groupby(["year", "driver"])["contribution"].sum().unstack("year")

    roi_by_year = (s[(s.market == "ALL") & (s.period.isin(years))]
                   .pivot(index="channel", columns="period", values="roi").loc[media])
    roi_by_market = (s[(s.period == "FULL") & (s.market != "ALL")]
                     .pivot(index="channel", columns="market", values="roi").loc[media])
    markets = list(cfg["markets"])
    roi_by_market = roi_by_market[markets]

    b = t["budget_scenarios"].set_index("channel").loc[media]
    uplift = b.optimal_contribution.sum() / b.current_contribution.sum() - 1

    hike_week = pd.Timestamp(cfg["calendar"]["start_date"]) + pd.Timedelta(weeks=cfg["controls"]["price"]["hike_week"])

    fit = t["model_fit"].set_index("market")

    by_roi = sorted(media, key=lambda c: channels[c]["roi"], reverse=True)
    by_contrib = sorted(media, key=lambda c: channels[c]["contribution"], reverse=True)

    return {
        "brand": cfg["brand"], "category": cfg["category"], "country": cfg["country"],
        "unit": cfg["currency_unit"], "model_version": cfg["model_version"],
        "money": money_formatter(cfg), "word": cfg["currency_word"], "media": media,
        "driver_labels": driver_labels(cfg),
        "start_week": weekly.week.min(), "end_week": weekly.week.max(),
        "n_weeks": cfg["calendar"]["n_weeks"], "markets": markets, "years": years,
        "channels": channels, "by_roi": by_roi, "by_contrib": by_contrib,
        "total_sales": weekly.sales.sum(), "total_media_spend": full.spend.sum(),
        "total_media_contribution": full.contribution.sum(),
        "media_share_of_sales": media_share,
        "driver_share": dec_all["share_of_sales"].to_dict(),
        "driver_contribution": dec_all["contribution"].to_dict(),
        "sales_by_year": sales_by_year.to_dict(),
        "weeks_by_year": weeks_by_year.to_dict(),
        "avg_weekly_sales_by_year": avg_weekly_sales.to_dict(),
        "avg_weekly_sales_change_pct": avg_weekly_sales.iloc[-1] / avg_weekly_sales.iloc[0] - 1,
        "driver_by_year": by_year.to_dict(),
        "avg_weekly_driver_by_year": (by_year / weeks_by_year).to_dict(),
        "roi_by_year": roi_by_year, "roi_by_market": roi_by_market,
        "budget": b, "budget_uplift_pct": uplift,
        "price_hike_date": hike_week.date().isoformat(),
        "price_hike_pct": cfg["controls"]["price"]["hike_pct"],
        "price_elasticity": cfg["controls"]["price"]["elasticity"],
        "trusted_range": cfg["trusted_spend_range"],
        "credible_interval": cfg["credible_interval"],
        "fit": fit, "config": cfg,
    }


# ---------------------------------------------------------------- storyline

def story_problems(f: dict) -> list[str]:
    """Claims the deck and documents make in words that this brand's data does not support.

    The wording is shared by every brand, so each claim it states rather than computes is checked here and
    the build stops if one is false.
    """
    ch, b, avg = f["channels"], f["budget"], f["avg_weekly_driver_by_year"]
    y0, y1 = f["years"][0], f["years"][-1]
    top, grow = f["by_contrib"][0], b.change_pct.idxmax()
    change = {d: avg[y1][d] - avg[y0][d] for d in avg[y1]}
    checks = {
        f"{top} (largest contributor) has the largest budget": top == max(f["media"], key=lambda c: ch[c]["spend"]),
        f"{top} has a lower ROI than {f['by_roi'][0]}": top != f["by_roi"][0],
        f"average weekly sales fell in {y1}": f["avg_weekly_sales_change_pct"] < 0,
        f"price is the largest drag on sales in {y1}": min(change, key=change.get) == "price",
        f"distribution rose in {y1}": change["distribution"] > 0,
        "at least one channel has mROI below 1": any(ch[c]["mroi"] < 1 for c in f["media"]),
        f"{f['by_roi'][-1]} (lowest ROI) has mROI below 1": ch[f["by_roi"][-1]]["mroi"] < 1,
        f"{grow} (most increased) has the highest mROI": grow == max(f["media"], key=lambda c: ch[c]["mroi"]),
        f"{grow} is raised to the top of the trusted range":
            abs(b.loc[grow, "change_pct"] - (f["trusted_range"][1] - 1) * 100) < 0.5,
        f"{len(f['years'])} calendar years": len(f["years"]) == 2,
        "at least one channel has a wide credible interval (upper/lower above 2.5)":
            any(ch[c]["roi_upper"] / ch[c]["roi_lower"] > 2.5 for c in f["media"]),
        "channel ROIs stable year on year (within 15%)":
            bool(((f["roi_by_year"][y1] / f["roi_by_year"][y0] - 1).abs() < 0.15).all()),
        "a channel with mROI below 1 is cut to the bottom of the trusted range": any(
            ch[c]["mroi"] < 1 and abs(b.loc[c, "change_pct"] - (f["trusted_range"][0] - 1) * 100) < 0.5
            for c in f["media"]),
    }
    return [claim for claim, holds in checks.items() if not holds]


# ---------------------------------------------------------------- formatting

def pct(x: float, signed: bool = False) -> str:
    return f"{x * 100:+.1f}%" if signed else f"{x * 100:.1f}%"


def ratio(x: float) -> str:
    return f"{x:.2f}"
