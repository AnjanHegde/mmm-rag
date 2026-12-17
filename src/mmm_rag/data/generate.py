"""Synthetic MMM generator for the Brewbloom brand.

Simulates weekly spend, controls and sales from a known additive data-generating
process, then writes the tables an MMM engagement would normally hand over:
weekly inputs, contribution decomposition, channel ROI/mROI with credible
intervals, response curves, a budget scenario and fit metrics.

Run:  python -m mmm_rag.data.generate
"""

from __future__ import annotations

import argparse
import copy
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.optimize import minimize
from scipy.stats import norm

from mmm_rag.brand import Brand, get_brand
from mmm_rag.data.transforms import geometric_adstock, hill, media_response


@dataclass
class ChannelParams:
    beta: float
    theta: float
    k: float
    shape: float


def load_config(path: Path | None = None, brand: Brand | None = None) -> dict:
    """A brand's configuration: from path if given, else from the brand (default: the active brand)."""
    if path is None:
        return copy.deepcopy((brand or get_brand()).config)
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


# ---------------------------------------------------------------- simulation

def _flight_mask(n_weeks: int, flights_per_year: int, flight_length: int, rng) -> np.ndarray:
    mask = np.zeros(n_weeks, dtype=bool)
    n_years = int(np.ceil(n_weeks / 52))
    for year in range(n_years):
        slot = 52 // flights_per_year
        for f in range(flights_per_year):
            start = year * 52 + f * slot + int(rng.integers(0, max(1, slot - flight_length)))
            mask[start:min(start + flight_length, n_weeks)] = True
    return mask


def simulate_spend(cfg: dict, rng) -> dict[str, dict[str, np.ndarray]]:
    """Weekly spend per market per channel (INR lakh)."""
    n = cfg["calendar"]["n_weeks"]
    spend: dict[str, dict[str, np.ndarray]] = {m: {} for m in cfg["markets"]}
    for ch, c in cfg["channels"].items():
        if c["pattern"] == "flighted":
            mask = _flight_mask(n, c["flights_per_year"], c["flight_length"], rng)
        elif c["pattern"] == "sporadic":
            per_year = c["active_weeks_per_year"]
            mask = np.zeros(n, dtype=bool)
            mask[rng.choice(n, size=int(per_year * n / 52), replace=False)] = True
        else:
            mask = np.ones(n, dtype=bool)
        for m, size in cfg["markets"].items():
            noise = rng.lognormal(0.0, 0.15, n)
            spend[m][ch] = np.where(mask, c["weekly_spend"] * size * noise, 0.0)
    return spend


def simulate_controls(cfg: dict, rng) -> dict[str, np.ndarray]:
    n = cfg["calendar"]["n_weeks"]
    ctl = cfg["controls"]
    price = np.full(n, ctl["price"]["reference_index"])
    price[ctl["price"]["hike_week"]:] *= 1 + ctl["price"]["hike_pct"]
    price = price + rng.normal(0, 0.005, n)
    nd = np.linspace(ctl["distribution"]["start_nd"], ctl["distribution"]["end_nd"], n) + rng.normal(0, 0.5, n)
    promo = (rng.random(n) < ctl["competitor_promo"]["probability"]).astype(int)
    return {"price_index": price, "distribution_nd": nd, "competitor_promo": promo}


def calibrate_media(cfg: dict, spend, rng) -> dict[tuple[str, str], ChannelParams]:
    """Set betas so each channel's national ROI equals its configured true_roi."""
    sigma = cfg["hierarchy"]["market_sigma"]
    params: dict[tuple[str, str], ChannelParams] = {}
    for ch, c in cfg["channels"].items():
        mults, hill_sums, total_spend = {}, {}, 0.0
        ks = {}
        for m in cfg["markets"]:
            x = spend[m][ch]
            ad = geometric_adstock(x, c["theta"])
            ks[m] = c["k_mult"] * ad[ad > 0].mean()
            hill_sums[m] = hill(ad, ks[m], c["shape"]).sum()
            mults[m] = float(rng.lognormal(0.0, sigma))
            total_spend += x.sum()
        beta_national = c["true_roi"] * total_spend / sum(mults[m] * hill_sums[m] for m in cfg["markets"])
        for m in cfg["markets"]:
            params[(ch, m)] = ChannelParams(beta_national * mults[m], c["theta"], ks[m], c["shape"])
    return params


def media_contributions(spend, params, channels, markets) -> dict[str, dict[str, np.ndarray]]:
    return {
        m: {ch: media_response(spend[m][ch], **vars(params[(ch, m)])) for ch in channels}
        for m in markets
    }


# ---------------------------------------------------------------- outputs

def _period_masks(weeks: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    masks = {str(y): (weeks.year == y) for y in sorted(weeks.year.unique())}
    masks["FULL"] = np.ones(len(weeks), dtype=bool)
    return masks


def _scaled(spend, ch, factor, week_mask=None):
    """Copy of spend with one channel scaled (optionally only inside week_mask)."""
    out = {m: dict(chs) for m, chs in spend.items()}
    for m in out:
        x = out[m][ch].copy()
        if week_mask is None:
            x = x * factor
        else:
            x[week_mask] = x[week_mask] * factor
        out[m][ch] = x
    return out


def generate(cfg: dict) -> dict[str, pd.DataFrame | dict]:
    rng = np.random.default_rng(cfg["seed"])
    markets = list(cfg["markets"])
    channels = list(cfg["channels"])
    n = cfg["calendar"]["n_weeks"]
    weeks = pd.date_range(cfg["calendar"]["start_date"], periods=n, freq="W-MON")
    version = cfg["model_version"]

    spend = simulate_spend(cfg, rng)
    controls = simulate_controls(cfg, rng)
    params = calibrate_media(cfg, spend, rng)
    media = media_contributions(spend, params, channels, markets)

    # Non-media drivers
    woy = weeks.isocalendar().week.to_numpy().astype(float)
    season_shape = np.cos(2 * np.pi * (woy - cfg["seasonality"]["peak_week_of_year"]) / 52)
    ctl = cfg["controls"]

    weekly_rows, contrib_rows = [], []
    for m, size in cfg["markets"].items():
        base = cfg["base"]["weekly_base_sales"] * size
        drivers = {
            "base": np.full(n, base),
            "seasonality": base * cfg["seasonality"]["amplitude_pct"] * season_shape,
            "price": base * ctl["price"]["elasticity"] * (controls["price_index"] - ctl["price"]["reference_index"]),
            "distribution": base * ctl["distribution"]["coefficient"]
            * (controls["distribution_nd"] - ctl["distribution"]["reference_nd"]) / 100,
            "competitor_promo": base * ctl["competitor_promo"]["effect_pct"] * controls["competitor_promo"],
        }
        drivers.update(media[m])
        drivers["residual"] = rng.normal(0, cfg["base"]["noise_pct"] * base, n)
        sales = sum(drivers.values())

        for t in range(n):
            row = {"week": weeks[t].date(), "market": m}
            row.update({f"spend_{ch}": spend[m][ch][t] for ch in channels})
            row.update({k: v[t] for k, v in controls.items()})
            row["sales"] = sales[t]
            weekly_rows.append(row)

        types = {"base": "base", "seasonality": "seasonality", "price": "control",
                 "distribution": "control", "competitor_promo": "control", "residual": "residual"}
        for d, vals in drivers.items():
            for t in range(n):
                contrib_rows.append({"week": weeks[t].date(), "market": m, "driver": d,
                                     "driver_type": types.get(d, "media"), "contribution": vals[t]})

    weekly = pd.DataFrame(weekly_rows)
    contrib = pd.DataFrame(contrib_rows)
    contrib["model_version"] = version

    # Decomposition summary (share of sales by driver)
    dec = contrib.groupby(["market", "driver", "driver_type"], as_index=False)["contribution"].sum()
    dec_all = dec.groupby(["driver", "driver_type"], as_index=False)["contribution"].sum().assign(market="ALL")
    dec = pd.concat([dec, dec_all], ignore_index=True)
    dec["share_of_sales"] = dec["contribution"] / dec.groupby("market")["contribution"].transform("sum")
    dec["model_version"] = version

    # Channel summary: ROI, credible interval, mROI per period and market
    z = norm.ppf(0.5 + cfg["credible_interval"] / 2)
    week_idx = pd.DatetimeIndex(weeks)
    rows = []
    for period, pmask in _period_masks(week_idx).items():
        for ch in channels:
            sd = cfg["channels"][ch]["roi_uncertainty"]
            bumped = _scaled(spend, ch, 1.01, pmask)
            for scope in markets + ["ALL"]:
                ms = markets if scope == "ALL" else [scope]
                s = sum(spend[m][ch][pmask].sum() for m in ms)
                c = sum(media[m][ch][pmask].sum() for m in ms)
                # mROI counts carryover into later weeks, so sum the full series
                base_c = sum(media[m][ch].sum() for m in ms)
                new_c = sum(media_response(bumped[m][ch], **vars(params[(ch, m)])).sum() for m in ms)
                ds = sum(bumped[m][ch].sum() - spend[m][ch].sum() for m in ms)
                roi = c / s if s > 0 else np.nan
                total_media = sum(media[m][k][pmask].sum() for m in ms for k in channels)
                rows.append({
                    "period": period, "channel": ch, "channel_label": cfg["channels"][ch]["label"],
                    "market": scope, "spend": s, "contribution": c, "roi": roi,
                    "roi_lower": roi * np.exp(-z * sd), "roi_upper": roi * np.exp(z * sd),
                    "mroi": (new_c - base_c) / ds if ds > 0 else np.nan,
                    "share_of_media_contribution": c / total_media,
                })
    summary = pd.DataFrame(rows)
    summary["model_version"] = version

    # Response curve parameters and curves
    param_rows = []
    for (ch, m), p in params.items():
        x = spend[m][ch]
        param_rows.append({"channel": ch, "market": m, **vars(p),
                           "mean_weekly_spend": x.mean(), "max_weekly_spend": x.max()})
    curve_params = pd.DataFrame(param_rows).assign(model_version=version)

    lo, hi = cfg["trusted_spend_range"]
    curve_rows = []
    for ch in channels:
        for mult in np.round(np.arange(0.0, 2.01, 0.1), 2):
            per_market = {m: (spend[m][ch].sum() * mult,
                              media_response(spend[m][ch] * mult, **vars(params[(ch, m)])).sum())
                          for m in markets}
            per_market["ALL"] = (sum(v[0] for v in per_market.values()), sum(v[1] for v in per_market.values()))
            for scope, (s, c) in per_market.items():
                curve_rows.append({"channel": ch, "market": scope, "spend_multiplier": mult, "spend": s,
                                   "contribution": c, "roi": c / s if s > 0 else np.nan,
                                   "within_trusted_range": bool(lo <= mult <= hi)})
    curves = pd.DataFrame(curve_rows).assign(model_version=version)

    # Budget optimisation: same total spend, channel multipliers within trusted range
    totals = np.array([sum(spend[m][ch].sum() for m in markets) for ch in channels])

    def total_media(mults):
        return sum(media_response(spend[m][ch] * k, **vars(params[(ch, m)])).sum()
                   for ch, k in zip(channels, mults) for m in markets)

    # Adstock is linear, so scaling a channel's spend by k scales its adstock by k: the exact gradient is
    # sum over weeks of beta * hill'(k * adstock) * adstock
    adstocked = {(ch, m): geometric_adstock(spend[m][ch], params[(ch, m)].theta) for ch in channels for m in markets}

    def media_gradient(mults):
        grad = []
        for ch, k in zip(channels, mults):
            g = 0.0
            for m in markets:
                p, a = params[(ch, m)], adstocked[(ch, m)]
                x = k * a
                g += (p.beta * p.shape * x ** (p.shape - 1) * p.k ** p.shape / (x ** p.shape + p.k ** p.shape) ** 2
                      * a).sum()
            grad.append(g)
        return np.array(grad)

    # Objective as a share of current contribution and the budget as spend shares, so both are near 1, and
    # an exact gradient: with finite differences on raw units SLSQP's line search is fragile and its answer
    # varies by platform
    base, weights = total_media(np.ones(len(channels))), totals / totals.sum()
    res = minimize(lambda k: -total_media(k) / base, x0=np.ones(len(channels)), method="SLSQP",
                   jac=lambda k: -media_gradient(k) / base, bounds=[(lo, hi)] * len(channels),
                   constraints=[{"type": "eq", "fun": lambda k: k @ weights - 1.0, "jac": lambda k: weights}],
                   options={"ftol": 1e-15, "maxiter": 500})
    opt = np.clip(res.x, lo, hi)
    budget = pd.DataFrame({
        "channel": channels,
        "current_spend": totals,
        "optimal_spend": totals * opt,
        "change_pct": (opt - 1) * 100,
        "current_contribution": [sum(media[m][ch].sum() for m in markets) for ch in channels],
        "optimal_contribution": [sum(media_response(spend[m][ch] * k, **vars(params[(ch, m)])).sum()
                                     for m in markets) for ch, k in zip(channels, opt)],
    })
    budget["scenario"] = "same_budget_reallocation"
    budget["model_version"] = version

    # Fit metrics: fitted = sales minus residual
    fit_rows = []
    resid = contrib[contrib["driver"] == "residual"].set_index(["week", "market"])["contribution"]
    for scope in markets + ["ALL"]:
        w = weekly if scope == "ALL" else weekly[weekly["market"] == scope]
        actual = w.set_index(["week", "market"])["sales"]
        fitted = actual - resid.loc[actual.index]
        if scope == "ALL":
            actual, fitted = actual.groupby("week").sum(), fitted.groupby("week").sum()
        r2 = 1 - ((actual - fitted) ** 2).sum() / ((actual - actual.mean()) ** 2).sum()
        mape = (np.abs(actual - fitted) / actual).mean() * 100
        fit_rows.append({"market": scope, "r2": r2, "mape_pct": mape, "n_weeks": n})
    fit = pd.DataFrame(fit_rows).assign(model_version=version)

    ground_truth = {
        "brand": cfg["brand"], "model_version": version,
        "true_roi": {ch: c["true_roi"] for ch, c in cfg["channels"].items()},
        "params": {f"{ch}|{m}": vars(p) for (ch, m), p in params.items()},
        "optimizer_success": bool(res.success),
    }

    return {
        "weekly_input": weekly, "contributions_weekly": contrib, "decomposition_summary": dec,
        "channel_summary": summary, "response_curve_params": curve_params,
        "response_curves": curves, "budget_scenarios": budget, "model_fit": fit,
        "ground_truth": ground_truth,
    }


def write_outputs(outputs: dict, out_dir: Path | None = None) -> None:
    out_dir = out_dir or get_brand().outputs_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, obj in outputs.items():
        if isinstance(obj, pd.DataFrame):
            # Optimiser results to 2 decimals: last-digit noise between platforms must not change the file
            obj.round(2 if name == "budget_scenarios" else 4).to_csv(out_dir / f"{name}.csv", index=False)
        else:
            (out_dir / f"{name}.json").write_text(json.dumps(obj, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--brand", help="brand folder name under brands/")
    brand = get_brand(parser.parse_args().brand)
    outputs = generate(load_config(brand=brand))
    write_outputs(outputs, brand.outputs_dir)
    s = outputs["channel_summary"]
    full = s[(s.period == "FULL") & (s.market == "ALL")]
    print(full[["channel_label", "spend", "contribution", "roi", "mroi"]].round(2).to_string(index=False))
    print(f"Wrote {len(outputs)} files to {brand.outputs_dir}")


if __name__ == "__main__":
    main()
