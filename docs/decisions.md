# Design decisions

## Step 1 — Synthetic data

**Synthetic, not real client data.** Real MMM outputs are confidential. A known data-generating
process also gives ground truth, so the assistant's answers can be scored exactly.

**Outputs written from the true process, not from a fitted model.** The project is about the
retrieval and agent layer. Fitting a Bayesian MMM would add days without changing what the
assistant has to do. Credible intervals are simulated around the true ROI with channel-specific
uncertainty (wider for low-spend channels like Print and OOH).

**Additive model.** Contributions add up exactly to sales each week, so decomposition questions
have one correct answer. Multiplicative (log-log) models need a decomposition method on top;
that is out of scope here.

**Betas calibrated to target ROIs.** The config states each channel's true national ROI; the
generator solves for the coefficient that produces it. This makes the ground truth readable.

**Hierarchy.** Each market's media coefficient is the national coefficient times a lognormal
multiplier, mirroring partial pooling in a hierarchical Bayesian MMM.

**Transforms.** Geometric adstock (carryover) followed by Hill saturation (diminishing returns).
TV uses an S-shaped curve (shape 2); digital channels use concave curves (shape 1).

**mROI.** Extra contribution from a 1% spend increase divided by the extra spend, including
carryover into later weeks. Under saturation mROI is below ROI — this drives the reallocation.

**Trusted range 0.5×–1.5×.** Response curves are only reliable near observed spend. The optimizer
is bounded to this range, and the simulator (Step 5) will refuse to answer outside it.
