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

## Step 3 — Ingestion

**Two stores, split by question type.** Numbers go to DuckDB and are answered with SQL. Explanations go to
text chunks and are answered with retrieval. An LLM that reads a number from a text chunk can misread it or
mix up periods; an SQL query returns it exactly.

**DuckDB.** Embedded and file-based like SQLite, but built for analytical queries and reads CSVs
directly. No server to run, so the project works on any laptop.

**A described schema.** `schema_catalog` gives every table, view and column a plain-English description
(units, allowed values, how to filter). Text-to-SQL fails most often on column meaning, not syntax; the
catalog is what the SQL tool will show the LLM. A test fails if any column lacks a description.

**Views for common questions.** `v_channel_roi` returns headline ROI without the LLM having to remember to
filter `period = 'FULL' AND market = 'ALL'`, which is the easiest query to get subtly wrong.

**One chunk per slide, notes included.** A slide's number and the reasoning behind it stay together.
Splitting them would let retrieval return a figure without its caveat.

**Chart data in chunk text.** Native charts are read as tables, so a question like "which channel has the
lowest ROI" can match the slide. The agent still prefers SQL for the exact figure.

**One chunk per FAQ question.** Users ask questions one at a time; a chunk holding one question and its
answer matches them closely.

**Contextual headers.** Each chunk starts with its location ("Model card > Fit"), so it makes sense when
read alone and embeds with its context.

**Stable chunk IDs.** IDs are a hash of file and location, so rebuilding gives identical IDs. Evaluation
(Step 7) can then check "did retrieval return the right chunk?" across runs.

**Ingestion separate from embedding.** Step 3 writes plain JSONL; Step 4 embeds it. Each can be inspected
and tested on its own, and the embedding model can change without re-parsing documents.

**Chunk size.** The largest chunk is about 1,750 characters (roughly 450 tokens), inside the 512-token
window of common small embedding models. A test enforces a ceiling.
