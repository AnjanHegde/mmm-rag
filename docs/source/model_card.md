# Model card: Brewbloom Marketing Mix Model

## Overview
| Item | Value |
|---|---|
| Brand | Brewbloom (Instant Coffee, India) |
| Model version | brewbloom_v1 |
| Period | 2024-01-01 to 2025-12-22 (104 weeks) |
| Granularity | Weekly, by market |
| Markets | North, South, East, West |
| KPI | Sales value, INR lakh |
| Media channels | TV, YouTube, Meta, Search, Print, OOH |
| Data | Synthetic, generated from a known process |

## Purpose
Quantify how much each marketing channel contributes to sales, how efficiently each channel converts
spend into sales, and how the media budget could be reallocated to increase sales at the same cost.

## Model structure
Sales in each market and week are the sum of:

- **Base**: sales with no media and with price and distribution at reference levels.
- **Seasonality**: a yearly cycle peaking around week 2 (winter demand for hot beverages).
- **Price**: elasticity of -1.2 applied to the price index relative to 1.0.
- **Distribution**: effect of numeric distribution above a reference of 70.0%.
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
| TV | flighted | 0.6 | 2.0 |
| YouTube | always on | 0.3 | 1.0 |
| Meta | always on | 0.2 | 1.0 |
| Search | always on | 0.0 | 1.0 |
| Print | sporadic | 0.3 | 1.5 |
| OOH | flighted | 0.4 | 1.5 |

## Hierarchy
Each market's media coefficient equals the national coefficient multiplied by a market-specific factor.
This mirrors partial pooling in a hierarchical Bayesian MMM: markets share information through the
national level while keeping their own response.

## Key results
- Paid media drives 25.8% of sales; base drives 71.5%.
- Highest ROI: Search (3.50). Largest contributor: TV (₹6,281 lakh).
- Reallocating the same budget lifts media contribution by +3.2%.

## Metrics definitions
- **Contribution**: sales attributed to a driver, in INR lakh.
- **ROI**: channel contribution ÷ channel spend over the period.
- **mROI**: extra contribution from a 1% spend increase ÷ the extra spend, including carryover.
- **Credible interval**: the range that holds the true ROI with 90% probability.
- **Share of media contribution**: a channel's contribution ÷ total media contribution.

## Fit
| Market | R² | MAPE |
|---|---|---|
| North | 0.95 | 2.0% |
| South | 0.94 | 1.7% |
| East | 0.98 | 1.5% |
| West | 0.95 | 1.8% |
| ALL | 0.99 | 0.9% |

## Budget optimisation
Total media spend is held at ₹8,387 lakh. Channel budgets are scaled between 0.5× and 1.5×
of current spend to maximise total media contribution.

## Limitations
See `caveats_faq.md`. The most important: response curves are trusted only between 0.5× and 1.5× of current
spend, and the price effect is estimated from a single price change.
