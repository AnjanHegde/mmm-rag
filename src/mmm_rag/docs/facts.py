"""Single source of numbers for the deck and documents.

Every figure that appears in a slide, speaker note or document is computed here
from the Step 1 output tables, so regenerating the data regenerates the story.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from mmm_rag.brand import Brand, get_brand
from mmm_rag.data.generate import load_config

MEDIA_ORDER = ["tv", "youtube", "meta", "search", "print", "ooh"]
DRIVER_LABELS = {
    "base": "Base", "seasonality": "Seasonality", "price": "Price",
    "distribution": "Distribution", "competitor_promo": "Competitor promo",
    "tv": "TV", "youtube": "YouTube", "meta": "Meta", "search": "Search",
    "print": "Print", "ooh": "OOH", "residual": "Unexplained",
}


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

    s = t["channel_summary"]
    full = s[(s.period == "FULL") & (s.market == "ALL")].set_index("channel").loc[MEDIA_ORDER]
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
    media_share = dec_all.loc[MEDIA_ORDER, "share_of_sales"].sum()

    weekly = t["weekly_input"].assign(year=lambda d: d.week.str[:4])
    sales_by_year = weekly.groupby("year")["sales"].sum()
    weeks_by_year = weekly.groupby("year")["week"].nunique()
    avg_weekly_sales = sales_by_year / weeks_by_year
    years = list(sales_by_year.index)

    contrib = t["contributions_weekly"].assign(year=lambda d: d.week.str[:4])
    by_year = contrib.groupby(["year", "driver"])["contribution"].sum().unstack("year")

    roi_by_year = (s[(s.market == "ALL") & (s.period.isin(years))]
                   .pivot(index="channel", columns="period", values="roi").loc[MEDIA_ORDER])
    roi_by_market = (s[(s.period == "FULL") & (s.market != "ALL")]
                     .pivot(index="channel", columns="market", values="roi").loc[MEDIA_ORDER])
    markets = list(cfg["markets"])
    roi_by_market = roi_by_market[markets]

    b = t["budget_scenarios"].set_index("channel").loc[MEDIA_ORDER]
    uplift = b.optimal_contribution.sum() / b.current_contribution.sum() - 1

    hike_week = pd.Timestamp(cfg["calendar"]["start_date"]) + pd.Timedelta(weeks=cfg["controls"]["price"]["hike_week"])

    fit = t["model_fit"].set_index("market")

    by_roi = sorted(MEDIA_ORDER, key=lambda c: channels[c]["roi"], reverse=True)
    by_contrib = sorted(MEDIA_ORDER, key=lambda c: channels[c]["contribution"], reverse=True)

    return {
        "brand": cfg["brand"], "category": cfg["category"], "country": cfg["country"],
        "unit": cfg["currency_unit"], "model_version": cfg["model_version"],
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


# ---------------------------------------------------------------- formatting

def money(x: float) -> str:
    return f"₹{x:,.0f} lakh"


def pct(x: float, signed: bool = False) -> str:
    return f"{x * 100:+.1f}%" if signed else f"{x * 100:.1f}%"


def ratio(x: float) -> str:
    return f"{x:.2f}"
