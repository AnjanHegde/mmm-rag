"""Writes the model card, variable dictionary and caveats/FAQ as Markdown.

Run:  python -m mmm_rag.docs.build_docs
"""

from __future__ import annotations

from pathlib import Path

from mmm_rag.brand import Brand, get_brand
from mmm_rag.docs.facts import build_facts, pct, ratio, story_problems


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _cut_words(change_pct: float) -> str:
    return "halves it" if round(change_pct) == -50 else f"cuts it by {abs(change_pct):.0f}%"


def model_card(f: dict) -> str:
    cfg, ch, fit, money = f["config"], f["channels"], f["fit"], f["money"]
    ci = int(f["credible_interval"] * 100)
    lo, hi = f["trusted_range"]
    media_rows = "\n".join(
        f"| {c['label']} | {c['pattern'].replace('_', ' ')} | {c['theta']} | {c['shape']} |"
        for c in cfg["channels"].values()
    )
    fit_rows = "\n".join(
        f"| {m} | {ratio(fit.loc[m, 'r2'])} | {fit.loc[m, 'mape_pct']:.1f}% |" for m in f["markets"] + ["ALL"]
    )
    return f"""# Model card: {f['brand']} Marketing Mix Model

## Overview
| Item | Value |
|---|---|
| Brand | {f['brand']} ({f['category']}, {f['country']}) |
| Model version | {f['model_version']} |
| Period | {f['start_week']} to {f['end_week']} ({f['n_weeks']} weeks) |
| Granularity | Weekly, by market |
| Markets | {', '.join(f['markets'])} |
| KPI | Sales value, {f['unit']} |
| Media channels | {', '.join(c['label'] for c in ch.values())} |
| Data | Synthetic, generated from a known process |

## Purpose
Quantify how much each marketing channel contributes to sales, how efficiently each channel converts
spend into sales, and how the media budget could be reallocated to increase sales at the same cost.

## Model structure
Sales in each market and week are the sum of:

- **Base**: sales with no media and with price and distribution at reference levels.
- **Seasonality**: a yearly cycle peaking around week {cfg['seasonality']['peak_week_of_year']} ({cfg['seasonality']['reason']}).
- **Price**: elasticity of {f['price_elasticity']} applied to the price index relative to {cfg['controls']['price']['reference_index']}.
- **Distribution**: effect of numeric distribution above a reference of {cfg['controls']['distribution']['reference_nd']}%.
- **Competitor promotions**: a fixed loss in weeks when a competitor runs a promotion.
- **Media**: one term per channel, transformed for carryover and saturation.
- **Error**: unexplained variation.

The model is additive, so contributions add up exactly to sales every week.

## Media transformations
1. **Adstock (carryover)**: geometric decay. A share θ of each week's effect carries into the next week.
2. **Saturation (diminishing returns)**: Hill function. Response is half its maximum when adstocked spend
   equals the half-saturation point. A shape above 1 gives an S-curve; a shape of 1 gives a concave curve.

| Channel | Flighting | Adstock θ | Hill shape |
|---|---|---|---|
{media_rows}

## Hierarchy
Each market's media coefficient equals the national coefficient multiplied by a market-specific factor.
This mirrors partial pooling in a hierarchical Bayesian MMM: markets share information through the
national level while keeping their own response.

## Key results
- Paid media drives {pct(f['media_share_of_sales'])} of sales; base drives {pct(f['driver_share']['base'])}.
- Highest ROI: {ch[f['by_roi'][0]]['label']} ({ratio(ch[f['by_roi'][0]]['roi'])}). Largest contributor: {ch[f['by_contrib'][0]]['label']} ({money(ch[f['by_contrib'][0]]['contribution'])}).
- Reallocating the same budget lifts media contribution by {pct(f['budget_uplift_pct'], signed=True)}.

## Metrics definitions
- **Contribution**: sales attributed to a driver, in {f['unit']}.
- **ROI**: channel contribution ÷ channel spend over the period.
- **mROI**: extra contribution from a 1% spend increase ÷ the extra spend, including carryover.
- **Credible interval**: the range that holds the true ROI with {ci}% probability.
- **Share of media contribution**: a channel's contribution ÷ total media contribution.

## Fit
| Market | R² | MAPE |
|---|---|---|
{fit_rows}

## Budget optimisation
Total media spend is held at {money(f['total_media_spend'])}. Channel budgets are scaled between {lo}× and {hi}×
of current spend to maximise total media contribution.

## Limitations
See `caveats_faq.md`. The most important: response curves are trusted only between {lo}× and {hi}× of current
spend, and the price effect is estimated from a single price change.
"""


def variable_dictionary(f: dict) -> str:
    cfg = f["config"]
    media = "\n".join(
        f"| spend_{ch} | {c['label']} media spend | {f['unit']} per week | Media agency invoices | "
        f"Adstock θ={c['theta']}, Hill shape {c['shape']} |"
        for ch, c in cfg["channels"].items()
    )
    return f"""# Variable dictionary: {f['brand']} MMM ({f['model_version']})

All variables are weekly and by market ({', '.join(f['markets'])}). Weeks start on Monday.

## Dependent variable
| Variable | Definition | Unit | Source | Transformation |
|---|---|---|---|---|
| sales | Sales value | {f['unit']} per week | Retail sell-out | None |

## Media variables
| Variable | Definition | Unit | Source | Transformation |
|---|---|---|---|---|
{media}

## Control variables
| Variable | Definition | Unit | Source | Transformation |
|---|---|---|---|---|
| price_index | Average shelf price relative to the start of the period | Index, 1.0 = reference | Retail audit | Linear, elasticity {f['price_elasticity']} |
| distribution_nd | Numeric distribution: share of stores stocking the brand | % of stores | Retail audit | Linear above {cfg['controls']['distribution']['reference_nd']}% |
| competitor_promo | Whether a main competitor ran a price promotion that week | 1 = yes, 0 = no | Competitive tracking | Fixed effect of {pct(cfg['controls']['competitor_promo']['effect_pct'])} of base |

## Derived terms
| Term | Definition |
|---|---|
| base | Sales with no media and controls at reference levels |
| seasonality | Yearly cosine cycle with amplitude {pct(cfg['seasonality']['amplitude_pct'])} of base |
| residual | Actual sales minus all modelled drivers |

## Channel labels
| Code | Label | Flighting pattern |
|---|---|---|
""" + "\n".join(f"| {ch} | {c['label']} | {c['pattern'].replace('_', ' ')} |" for ch, c in cfg["channels"].items()) + "\n"


def caveats_faq(f: dict) -> str:
    ch, b, money, media = f["channels"], f["budget"], f["money"], f["media"]
    lo, hi = f["trusted_range"]
    ci = int(f["credible_interval"] * 100)
    y0, y1 = f["years"][0], f["years"][-1]
    width = {c: ch[c]["roi_upper"] / ch[c]["roi_lower"] for c in media}
    wide = [c for c in media if width[c] > 2.5]
    one = len(wide) == 1
    narrow = sorted(media, key=width.get)[:2]
    capped = [ch[c]["label"] for c in media if abs(abs(b.loc[c, "change_pct"]) - (hi - 1) * 100) < 0.5]
    top, best = f["by_contrib"][0], f["by_roi"][0]
    cut = f["by_roi"][-1]
    grow = b.change_pct.idxmax()
    return f"""# Caveats and FAQ: {f['brand']} MMM ({f['model_version']})

## Caveats

### Response curves are only trusted near observed spend
The model has only seen spend between roughly {lo}× and {hi}× of current levels. Predictions outside that range
are extrapolation. The budget optimiser is bounded to this range for the same reason.

### Some ROIs are uncertain
{_join([ch[c]['label'] for c in wide])} {'has a wide' if one else 'have wide'} {ci}% credible {'interval' if one else 'intervals'}
({'; '.join(f"{ch[c]['label']} {ratio(ch[c]['roi_lower'])}–{ratio(ch[c]['roi_upper'])}" for c in wide)}).
{'It runs' if one else 'They run'} in few weeks and on small budgets, so the data says less about {'it' if one else 'them'}. {'Its' if one else 'Their'} ranking relative to other
channels is less certain than {ch[narrow[0]]['label']} or {ch[narrow[1]]['label']}.

### The price effect rests on one price change
Price rose {pct(f['price_hike_pct'])} on {f['price_hike_date']} and stayed there. With one change, the elasticity of
{f['price_elasticity']} cannot be separated cleanly from anything else that changed at the same time. Use it for
direction, not for precise pricing decisions.

### Years have different numbers of weeks
{y0} has {f['weeks_by_year'][y0]} model weeks and {y1} has {f['weeks_by_year'][y1]}. Compare years using average weekly
figures, not annual totals. On a weekly basis, sales changed {pct(f['avg_weekly_sales_change_pct'], signed=True)}.

### ROI is not mROI
ROI is the average return on all spend. mROI is the return on the next {f['word']}. Because of diminishing returns,
mROI is always lower. Budget decisions should use mROI.

### Optimiser limits
{_join(capped)} reached the {lo}×–{hi}× limits in the reallocation. The true optimum may lie beyond them, but the
model cannot support that claim.

### Correlation, not experiment
MMM estimates effects from historical variation. It should be validated with experiments (for example, geo tests)
before large budget shifts.

### Synthetic data
All data in this project is synthetic. The numbers are realistic in scale but do not describe a real brand.

## FAQ

**Which channel has the highest ROI?**
{ch[f['by_roi'][0]]['label']}, at {ratio(ch[f['by_roi'][0]]['roi'])} (full period, all markets).

**Which channel drives the most sales?**
{ch[f['by_contrib'][0]]['label']}, with {money(ch[f['by_contrib'][0]]['contribution'])} or {pct(ch[f['by_contrib'][0]]['share'])} of media contribution.

**Why is {ch[top]['label']}'s ROI lower than {ch[best]['label']}'s if {ch[top]['label']} drives more sales?**
{ch[top]['label']} has the largest budget ({money(ch[top]['spend'])}) and is closer to saturation, so each {f['word']} works less hard on
average. {ch[best]['label']} has a smaller budget ({money(ch[best]['spend'])}) and is far from saturation.

**Should we cut {ch[cut]['label']}?**
{ch[cut]['label']}'s mROI is {ratio(ch[cut]['mroi'])}, so additional spend loses money, and the optimiser {_cut_words(b.loc[cut, 'change_pct'])}. Its
interval is {'wide' if cut in wide else 'narrow'}, so cut in stages and monitor.

**Can we double {ch[grow]['label']} spend?**
The model does not support it. Doubling is outside the trusted range ({lo}×–{hi}×). Within the range, the
optimiser raises {ch[grow]['label']} by {b.loc[grow, 'change_pct']:.0f}%.

**Why did sales fall in {y1}?**
Average weekly sales changed {pct(f['avg_weekly_sales_change_pct'], signed=True)}, mainly because of the
{pct(f['price_hike_pct'])} price increase. Distribution gains offset part of the loss. Media ROIs were stable.

**Which market responds best to media?**
{f['roi_by_market'].mean().idxmax()}. It has the highest average channel ROI.

**How good is the model fit?**
National R² is {ratio(f['fit'].loc['ALL', 'r2'])} and MAPE is {f['fit'].loc['ALL', 'mape_pct']:.1f}%.
"""


def build_docs(facts: dict | None = None, out_dir: Path | None = None, brand: Brand | None = None) -> list[Path]:
    brand = brand or get_brand()
    out_dir = out_dir or brand.docs_dir
    f = facts or build_facts(brand=brand)
    if problems := story_problems(f):
        raise ValueError(f"{brand.slug}: the documents' storyline does not hold: {'; '.join(problems)}")
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, render in [("model_card", model_card), ("variable_dictionary", variable_dictionary),
                         ("caveats_faq", caveats_faq)]:
        path = out_dir / f"{name}.md"
        path.write_text(render(f), encoding="utf-8")
        paths.append(path)
    return paths


if __name__ == "__main__":
    for p in build_docs():
        print(f"Wrote {p}")
