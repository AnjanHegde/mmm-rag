# Caveats and FAQ: Frostleaf MMM (frostleaf_v1)

## Caveats

### Response curves are only trusted near observed spend
The model has only seen spend between roughly 0.6× and 1.4× of current levels. Predictions outside that range
are extrapolation. The budget optimiser is bounded to this range for the same reason.

### Some ROIs are uncertain
Influencer has a wide 80% credible interval
(Influencer 0.42–1.17).
It runs in few weeks and on small budgets, so the data says less about it. Its ranking relative to other
channels is less certain than Search or TV.

### The price effect rests on one price change
Price rose 10.0% on 2026-02-02 and stayed there. With one change, the elasticity of
-1.4 cannot be separated cleanly from anything else that changed at the same time. Use it for
direction, not for precise pricing decisions.

### Years have different numbers of weeks
2025 has 52 model weeks and 2026 has 26. Compare years using average weekly
figures, not annual totals. On a weekly basis, sales changed -8.9%.

### ROI is not mROI
ROI is the average return on all spend. mROI is the return on the next dollar. Because of diminishing returns,
mROI is always lower. Budget decisions should use mROI.

### Optimiser limits
Search, Influencer and Retail media reached the 0.6×–1.4× limits in the reallocation. The true optimum may lie beyond them, but the
model cannot support that claim.

### Correlation, not experiment
MMM estimates effects from historical variation. It should be validated with experiments (for example, geo tests)
before large budget shifts.

### Synthetic data
All data in this project is synthetic. The numbers are realistic in scale but do not describe a real brand.

## FAQ

**Which channel has the highest ROI?**
Search, at 3.00 (full period, all markets).

**Which channel drives the most sales?**
TV, with $30,131 thousand or 31.4% of media contribution.

**Why is TV's ROI lower than Search's if TV drives more sales?**
TV has the largest budget ($18,832 thousand) and is closer to saturation, so each dollar works less hard on
average. Search has a smaller budget ($5,490 thousand) and is far from saturation.

**Should we cut Influencer?**
Influencer's mROI is 0.25, so additional spend loses money, and the optimiser cuts it by 40%. Its
interval is wide, so cut in stages and monitor.

**Can we double Search spend?**
The model does not support it. Doubling is outside the trusted range (0.6×–1.4×). Within the range, the
optimiser raises Search by 40%.

**Why did sales fall in 2026?**
Average weekly sales changed -8.9%, mainly because of the
10.0% price increase. Distribution gains offset part of the loss. Media ROIs were stable.

**Which market responds best to media?**
Northeast. It has the highest average channel ROI.

**How good is the model fit?**
National R² is 0.99 and MAPE is 1.1%.
