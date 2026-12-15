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

## Step 2 — Readout deck and documents

**One facts module feeds everything.** `facts.py` computes every figure once from the output tables.
The deck, notes and documents only format those figures, so they cannot disagree with the data or
with each other. Tests rebuild the documents and fail if the committed copies are stale.

**Native charts, not images.** Chart values live inside the .pptx as data, so ingestion (Step 3) can
read exact numbers from a slide instead of relying on OCR or a vision model.

**Speaker notes carry the reasoning.** Slides hold the headline; notes hold the "why" a consultant
would say out loud. This gives the assistant interpretive material, not just numbers to look up.

**Action titles.** Each slide title states the finding ("Media works hardest in East"), as in a
consulting readout. Titles are computed from the data where the finding could change.

**Weekly averages for year-on-year.** 2024 has 53 model weeks and 2025 has 51. Annual totals would
overstate the decline (−5.4%); average weekly sales show the real change (−1.7%).

**Markdown for supporting documents.** Readable on GitHub, easy to diff, and simple to chunk by
heading. The deck covers the "client deliverable" format.

**python-pptx instead of a JavaScript library.** The whole pipeline stays in Python, so one
environment regenerates data, deck and documents.
