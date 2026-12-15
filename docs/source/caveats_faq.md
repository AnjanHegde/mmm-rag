# Caveats and FAQ: Brewbloom MMM (brewbloom_v1)

## Caveats

### Response curves are only trusted near observed spend
The model has only seen spend between roughly 0.5× and 1.5× of current levels. Predictions outside that range
are extrapolation. The budget optimiser is bounded to this range for the same reason.

### Some ROIs are uncertain
Print and OOH have wide 90% credible intervals
(Print 0.45–1.42; OOH 0.67–1.80).
They run in few weeks and on small budgets, so the data says less about them. Their ranking relative to other
channels is less certain than Search or TV.

### The price effect rests on one price change
Price rose 8.0% on 2025-02-24 and stayed there. With one change, the elasticity of
-1.2 cannot be separated cleanly from anything else that changed at the same time. Use it for
direction, not for precise pricing decisions.

### Years have different numbers of weeks
2024 has 53 model weeks and 2025 has 51. Compare years using average weekly
figures, not annual totals. On a weekly basis, sales changed -1.7%.

### ROI is not mROI
ROI is the average return on all spend. mROI is the return on the next rupee. Because of diminishing returns,
mROI is always lower. Budget decisions should use mROI.

### Optimiser limits
Search, Print and OOH reached the 0.5×–1.5× limits in the reallocation. The true optimum may lie beyond them, but the
model cannot support that claim.

### Correlation, not experiment
MMM estimates effects from historical variation. It should be validated with experiments (for example, geo tests)
before large budget shifts.

### Synthetic data
All data in this project is synthetic. The numbers are realistic in scale but do not describe a real brand.

## FAQ

**Which channel has the highest ROI?**
Search, at 3.50 (full period, all markets).

**Which channel drives the most sales?**
TV, with ₹6,281 lakh or 34.8% of media contribution.

**Why is TV's ROI lower than Search's if TV drives more sales?**
TV has the largest budget (₹3,489 lakh) and is closer to saturation, so each rupee works less hard on
average. Search has a smaller budget (₹1,047 lakh) and is far from saturation.

**Should we cut Print?**
Print's mROI is 0.30, so additional spend loses money, and the optimiser halves it. Its
interval is wide, so cut in stages and monitor.

**Can we double Search spend?**
The model does not support it. Doubling is outside the trusted range (0.5×–1.5×). Within the range, the
optimiser raises Search by 50%.

**Why did sales fall in 2025?**
Average weekly sales changed -1.7%, mainly because of the
8.0% price increase. Distribution gains offset part of the loss. Media ROIs were stable.

**Which market responds best to media?**
East. It has the highest average channel ROI.

**How good is the model fit?**
National R² is 0.99 and MAPE is 0.9%.
