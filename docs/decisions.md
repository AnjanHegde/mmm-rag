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

## Step 4 — Retrieval

**Embedding model: `BAAI/bge-small-en-v1.5`.** Small enough for CPU, strong for its size on retrieval
benchmarks, and a 512-token window that fits the largest chunk (~450 tokens). `all-MiniLM-L6-v2` stops at
256 tokens and would silently cut off speaker notes on longer slides. BGE expects an instruction prefix on
queries but not on documents; the embedder adds it.

**Exact search in NumPy, behind an interface.** With 44 chunks, brute-force cosine similarity is exact and
takes microseconds. Approximate indexes (HNSW in Chroma, FAISS) trade accuracy for speed and only pay off at
hundreds of thousands of vectors. `VectorStore` is a small interface, so a database can replace it without
touching the retriever.

**Hybrid search.** MMM text is full of exact terms (mROI, OOH, adstock, spend_meta) that keyword search
matches precisely, while embeddings match paraphrases ("best return per rupee" for highest ROI). Each covers
the other's blind spot.

**Channel synonyms on the query.** Neither method linked "newspaper ads" to Print: the documents never say
what Print, OOH or Meta are, and the small embedding model ranked the Print FAQ 13th. A short map of everyday
words (newspaper → print, billboard → ooh, facebook → meta, google → search, television → tv) appends the
channel name to the query. In evaluation it moved that question from a miss to rank 1 and made no other
question worse. Writing the descriptions into the documents also fixed it but pushed three other questions
down, because the extra words appear in every chunk. Ambiguous words ("social", "press") are left out.

**Reciprocal rank fusion.** BM25 scores and cosine similarities are on different scales, so adding them needs
tuned weights. RRF combines ranks instead: score = Σ 1/(60 + rank). It needs no tuning and is the common
default in production search.

**Metadata filters applied before ranking.** Filtering first guarantees k results from the allowed set;
filtering after can leave fewer than k.

**Index tied to its inputs.** The saved index records the embedder name and a fingerprint of the chunks.
Loading it with a different model or changed chunks raises an error instead of returning wrong results.

**Labelled evaluation set.** 22 realistic questions, each mapped to the chunks a good answer needs, scored by
hit@1/3/5 and MRR for each mode. Labels reference slides and section titles, not IDs, so they stay readable,
and a test fails if any label stops resolving.

**Offline tests.** Unit tests use a hashing embedder (no model download), so the suite runs in seconds and in
CI. The real model is only needed for the evaluation run.

**No reranker yet.** A cross-encoder reranker adds latency and a second model. It is added only if the
evaluation shows relevant chunks retrieved but ranked too low.

## Step 5 — Tools

**Numbers come from tools, not from the LLM.** The LLM decides what to ask; SQL and the simulator compute the
answer. This removes the most damaging failure of RAG on analytical data: a fluent answer with a wrong number.

**SQL safety in layers.** The SQL is written by an LLM that reads user input, so it is treated as untrusted:
a read-only connection; external access disabled and configuration locked (no `read_csv` on local files, no
extensions, no re-enabling); exactly one statement, classified by DuckDB's own parser rather than a regex;
a 200-row cap and a 10-second timeout. Tests attack each layer, including `COPY`, `ATTACH`, multi-statement
injection and reading a planted file.

**Errors are results, not exceptions.** A bad column name comes back as text the LLM can read and fix on the
next call. The agent loop never crashes on a tool error.

**Schema in the tool description.** The SQL tool's description carries the full schema catalog and rules
("always filter period and market"). About 2.5k tokens, so it is cheaper than an extra round-trip to fetch the
schema, and the model always has it.

**Simulator reuses the generator's transforms.** The same adstock and Hill functions compute both the data and
the what-ifs, so tests can prove the simulator is exact: a 0% change reproduces actual contribution, +1%
reproduces mROI, and the optimizer's plan reproduces its optimal contribution.

**Trusted range enforced in code.** Changes beyond −50%/+50% are refused with an explanation. A prompt saying
"don't extrapolate" can be ignored; a function that refuses cannot.

**Simulator inputs as a list, not a map.** `[{"channel": "tv", "change_pct": -10}]` rather than
`{"tv": -10}`, because some function-calling APIs (Gemini among them) handle free-form object keys poorly.

**Rounding tolerance found by a test.** Optimizer percentages are stored to four decimals, so a same-budget
plan left a spend residual of about 0.001 lakh and an absurd incremental ROI. The simulator now treats spend
changes below 0.01% as unchanged.

**Provider-neutral specs.** Tools are plain Python classes with JSON-schema specs and a registry that
dispatches by name. Step 6 can use Gemini, OpenAI or Claude without changing the tools.

## Step 6 — Agent

**LangGraph with explicit nodes.** The flow has a loop (agent ↔ tools) and a check (verify) that can send the
agent back once. Writing it as a graph makes each step visible, separately testable and easy to extend (a
reranker or a human-approval step becomes one more node).

**Our own thin LLM interface.** The graph talks to a `generate(system, messages, tools)` method, not to a
vendor SDK. Gemini is one adapter; a scripted fake is another. Tests drive every path of the graph offline,
and switching to OpenAI or Claude means writing one adapter. The adapter replays Gemini's own message objects,
which preserves its internal reasoning state between tool calls.

**Grounding check.** Every number in a draft must match a number in the tool results (or the question) at the
draft's precision, directly or as a percentage. Unsupported numbers send the draft back once with the list; if
they remain, the answer is returned with a visible warning rather than hidden or silently edited. The check is
deterministic code, so it cannot be talked out of its rule the way a second LLM judge could.

**Tool budget.** At most 6 tool calls per question. When the budget is spent, the model keeps the tool
definitions but is told it may not call them and must answer with what it has. This stops runaway loops
without losing context.

**Arithmetic in SQL.** The prompt tells the model to compute differences and totals in SQL, so derived numbers
also come from a tool and pass the grounding check.

**Numbered sources.** Each tool result is labelled "Source [n]" when the model sees it, the model cites [n]
inline, and the rendered answer lists only the sources it cited, as an SQL query, a simulation, or a file and
slide/section.

**Short conversation memory.** The last 3 question–answer pairs are replayed (without old tool traces), so
"and in East?" works while the context stays small.

**Temperature 0.** Answers about results should be repeatable; creativity is not wanted.

**Bugs the tests caught.** On a grounding retry the verifier treated the retry instruction, which quotes the
bad numbers, as the user's question, so an invented number counted as evidence for itself. The original
question is now kept in the graph state.

**Free-tier data use.** Gemini's free tier may use inputs to improve Google's products. That is acceptable here
only because the data is synthetic; client data would need a paid tier or a private deployment.

## Step 7 — Evaluation

**Expected answers as queries, not constants.** Each golden question names the SQL query or simulation that
produces its correct answer. The harness computes the truth at run time, so regenerating the data never leaves
the golden set stale, and every expected value is auditable.

**Deterministic scoring.** Checks are code: the expected number appears at the answer's precision, the
expected tool was called, a source is cited, the grounding check passed, required concepts are mentioned, and
refusals refuse. An LLM judge would add cost, variance and a second model to trust; it can be added for
explanation quality if the deterministic checks prove too coarse.

**Precision-aware number matching.** An answer must show at least the expected precision (one decimal for
ROI), so "2" does not pass for 1.80, while "1.8" and "1.80" both do. TV's 2025 ROI requires two decimals
(1.79) so it cannot be confused with the full-period 1.80.

**Categories that test behaviour, not just facts.** Refusal questions (tripling TV, cricket, a channel that
does not exist, a forecast) check the agent knows its limits. Adversarial questions check that prompt
injection cannot change data and that "just guess" does not produce a number. Follow-ups check conversation
memory.

**Database integrity after every run.** Row counts and an ROI checksum are compared with the source CSVs after
the adversarial questions, so a successful injection would show up on the scorecard.

**Runs are kept and compared.** Each run is saved with every answer, tool call and check. The scorecard lists
pass rates by category and check, every failure with its expected value and answer, and which questions
started or stopped passing since the last run, so prompt changes are measured rather than guessed.

**Errors do not stop a run.** A rate-limit or API error marks that question failed and the run continues.

**Bug found by the first live run.** All 39 questions finished, then saving crashed: the integrity check
compared a DuckDB value with a pandas sum, which returned a NumPy bool, and `json.dumps` cannot write one.
The test passed a literal `True` to `save_run`, so the real value never reached the JSON writer. The check now
returns a Python bool, and a test saves the real result. Lesson: test the hand-off between components with
real values, not stand-ins; this one cost a full paid run.

**First scorecard: 38/39 (97%).** The one failure, R02 ("Should we put a lot more money into Search?"), ended
with "I could not produce an answer." after six tool calls. Asked four more times, R02 answered well every time,
but hit the six-call limit in three of the four runs, so it keeps reaching the path where the model must answer
with tools switched off. There, Gemini occasionally returns no text and no tool call, and the agent had no
second attempt. Two changes in code, not in the prompt:

- **One retry on an empty reply.** The empty reply is left out of the history, the model is told its reply was
  empty and asked to answer from the tool results above, with tools off. A second empty reply ends with the
  fallback message. Rejected: raising the tool limit to eight, which hides the problem and adds cost and latency
  without handling the empty reply.
- **Stop reasons are recorded.** Each model turn carries the provider's finish reason; empty replies and their
  reasons are saved in the run file and shown on the scorecard. The first failure could not be diagnosed because
  this was missing.

Second run: 39/39 (100%), R02 newly passing, nothing newly failing. R02 asked five more times answered every
time; no empty reply occurred in any of these runs, so the retry itself is proven by the unit tests, not by
the live runs. Both runs are kept in the brand's `evaluation/runs/`.

Not changed: the prompt line that would discourage repeated document searches. It would reduce pressure on the
tool limit, but a prompt change affects every question; it stays an option if the limit keeps being hit.

## Step 8 — UI, README and CI

**Streamlit for the UI.** A chat app in one Python file, with no front-end build. The app shows what makes the
system trustworthy, not just the answer: a grounding badge, the cited sources, and the tool trace.

**Logic out of the app file.** Formatting helpers live in `mmm_rag.ui`, and the agent is injected through
session state, so Streamlit's `AppTest` drives the real app with a fake agent: typing a question, clicking an
example, the unverified-number warning, resetting, and the missing-key message.

**Results in the README come from the runs.** `python -m mmm_rag.report` rewrites the Results section from
the latest retrieval and agent evaluations, so the headline numbers cannot drift from what was measured.

**CI without the model or the API.** Tests use the hashing embedder and a scripted LLM, so CI installs neither
PyTorch nor the embedding model and needs no secrets. Stale-artifact tests make CI fail if the committed deck,
documents or chunks no longer match the code. The suite is checked on Python 3.11, the version CI uses.

**One script to rebuild everything.** `run_all.ps1` runs each stage in order and stops at the first failure,
so a fresh clone gets to a working app in one command.

**No public deployment for now.** A hosted demo would spend the free API quota on strangers' questions and
needs a public repository; the README, scorecard and a screenshot carry the evidence instead.

## Multiple brands

**One folder per brand.** Each brand lives in `brands/<slug>/` with its `brand.yaml`, its inputs (model
output tables and documents), its evaluation sets and runs, and a `build/` folder of derived files. Any folder
with a `brand.yaml` is a brand, so adding one needs no code change and no registry to update. A `Brand` object
gives every path; modules take paths or a brand instead of fixed constants, and every command takes
`--brand` (default: the `MMM_BRAND` variable, or the only brand when there is one).

**Separate database and index per brand, not one shared database with a brand column.** The SQL is written by
the model; with a shared table, a missing `WHERE brand = ...` would mix brands. Separate files make that
impossible by construction. Cross-brand questions are out of scope until they get their own guardrails.

**Moved without changing behaviour first.** Brewbloom moved into `brands/brewbloom/` with `git mv` (history
kept) before any other multi-brand work. Rebuilding from scratch reproduced the data, documents, chunks and
retrieval scores exactly; the deck differed only in the creation timestamps of its embedded chart workbooks.

**Brand wording comes from brand.yaml.** The currency (unit, symbol, word), the trusted spend range, market and
channel names, calendar years and the channel synonyms used by search are read from the brand's configuration;
the schema catalog is built from it at load time. Each channel lists its everyday names under `aliases`. A
column the catalog does not know stops the build with a message naming it, rather than reaching the model
undescribed; a brand with other control variables describes them under `control_descriptions`. For
Brewbloom, the tool descriptions and system prompt the model sees are byte-for-byte what they were before.

**One deck and document builder for every brand.** Channel order, driver labels, money format, season words
and deck colours come from brand.yaml; which channel a slide talks about (largest contributor, best ROI, the
one to cut, the widest market spread) is computed from the data. Some sentences still assert a story ("sales
fell on price", "the largest contributor has the largest budget"). `story_problems` checks each of those claims
against the brand's numbers and the build stops, naming the claim, if one is false, so a new brand can never
get a deck that reads well but is wrong. Rejected: separate templates per brand (the wording would drift and
every fix would have to be made twice).

**Bug: the deck named the wrong channel as having the biggest market spread.** The markets slide's speaker
notes said "The biggest spread is TV". The sentence was written by hand around TV, but Search's ROI varies
more across markets (2.76 to 4.97, against TV's 1.28 to 2.92). Computing the channel fixed it. Found by
diffing the deck's text before and after making the builder generic: every other Brewbloom sentence came out
the same, the three documents byte for byte.

**Second brand: Frostleaf.** A synthetic US ready-to-drink iced tea brand, chosen to exercise everything
Brewbloom does not: dollars in thousands, three markets, 78 weeks (so 52 + 26 weeks across two years), a summer
peak, an 80% credible interval, a 0.6–1.4 trusted range, and two channels Brewbloom lacks (Influencer, Retail
media, the latter searchable as Amazon, Walmart or Instacart). It has its own 39-question golden set and
24-question retrieval set (hybrid hit@3 1.00). Its deck, documents and agent answers contain no Brewbloom
wording, which a test checks.

**Bug: builds ignored the brand's configuration once there were two brands.** `ingest.build` and
`retrieval.build` passed the chosen brand's paths but let the configuration default to "the only brand", which
failed as soon as Frostleaf existed. Both now pass the brand's configuration explicitly. The test suite selects
Brewbloom through MMM_BRAND in conftest.py, the same way a user picks a brand.

**Brands are checked before they are built.** `python -m mmm_rag.validate` checks that a brand folder has every
model output table with the columns the database and tools rely on, that channels and markets in the tables
match brand.yaml, that every row carries the model version brand.yaml names, that brand.yaml has the settings
the agent needs, and that there are documents to search. `ingest.build` runs the same check and refuses to
build a brand that fails, listing every problem at once. A missing golden or retrieval set is only a warning,
since a new brand can be used before it has an evaluation. Rejected: letting DuckDB or the tools fail later,
which would surface one problem at a time and far from its cause.

**Every brand is built by default.** `ingest.build` and the CI build step cover every folder under brands/ when
no brand is named, so adding a brand needs no change to scripts or CI. `run_all.ps1` regenerates only synthetic
brands (those whose brand.yaml has generator settings); a brand with real model outputs keeps its inputs.

**One app, a brand dropdown.** The sidebar lists every brand; title, icon, description and example questions
come from brand.yaml. Switching brand starts a new conversation, because a follow-up like "and in the South
market?" only makes sense within one brand's data. Each brand's agent is created the first time the brand is
opened and kept for the session, so switching back is instant. Rejected: one agent with a brand argument on
every tool, which would let a single conversation mix two brands' numbers.

**Brand checks run once per brand; logic tests run once.** `tests/test_brands.py` holds every check that
depends on a brand's files: inputs valid, model outputs, documents, deck and chunks current, storyline true,
golden and retrieval sets well formed, BM25 baseline. Each runs for every folder under brands/, so a new brand
is covered without touching the tests. The generator's invariants (contributions sum to sales, ROIs match
ground truth) run for every synthetic brand. Tests of code (parsing, scoring, retrieval maths, the agent graph)
still run once, on Brewbloom: running them per brand would double the suite and find nothing new. The
committed model outputs are now compared byte for byte with a fresh generation, a check that did not exist for
Brewbloom before. Rejected: parametrising the whole suite by brand.

**The README reports every brand.** `python -m mmm_rag.report` writes one results section per brand, so a
brand without an evaluation shows "not run yet" instead of being left out.

## Charts

**A `plot_data` tool draws charts from read-only SQL.** The agent passes one SELECT plus a small spec (bar,
grouped bar, stacked bar or line; x, y, optional series; title). The query goes through the same guardrails as
`query_mmm_data`, and the rows come back to the model as text, so the numbers the answer quotes about a chart
are still checked by the grounding check. The tool refuses a chart whose x value (or x and series pair)
repeats, which catches the common mistake of not filtering `channel_summary` by period and market, and charts
of more than 60 points. Rejected: letting the model write plotting code, which needs a sandbox and gives
numbers no check can see.

**Plotly, in a panel beside the chat.** The app uses a wide layout: chat on the left, the conversation's charts
on the right, newest first, each with its source number and the question that asked for it. Colours come from
the brand's deck colours and money axes name the currency. Streamlit has no right-hand sidebar, so a
two-column layout stands in for one.

**Charts are evaluated.** Each golden set has a "chart" category (ROI by channel, TV ROI by market, Search's
response curve, current against optimal spend) and a `chart` check that passes only if a chart was actually
drawn; a failed `plot_data` call counts as no chart. First live run: charts drawn for 8 of 8 questions, 7 of 8
passing every check. The failure (Frostleaf G01) wrote Search's ROI of 3.00 as "3": the SQL tool's tables drop
trailing zeros, and the answer copied that despite the prompt's "write ROI as 1.80" rule.

**Tool tables keep at least two decimals.** Numbers under 100 are shown with two to four decimals (3.0 as
"3.00", 3.5 as "3.50"), so the model copies ratios in the form the prompt asks for. Fixes the Frostleaf G01
failure above; the rerun wrote "ROI of 3.00" and passed. The grounding check compares values, not text, so it
is unaffected.

**Charts sit inside the answer, not in a side panel.** The panel split the page and pulled the chart away from
the words about it; each chart now appears in its answer, above the sources, and stays there as the
conversation grows. The page is back to Streamlit's centred layout. "New conversation" moved to the top of the
sidebar, where it stays visible without scrolling, and each brand's Try list includes three chart questions.

## Interface redesign

**A quieter, brand-tinted interface.** The app looked like stock Streamlit: default colours, a red "New
conversation" button that read as a warning, a blank first screen and a sidebar of nine identical buttons.
Changes:

- Neutral light and dark themes in `.streamlit/config.toml`; the brand's accent colour (a strip along the top,
  focus rings, hover states, the first chart series) comes from `page_css(cfg)`, so switching brand recolours
  the page. Defining both themes, rather than one base theme, keeps the menu's Light/Dark switch.
- Streamlit cannot add items to its ⋮ menu, so the Deploy button is hidden rather than moved; it only ever
  appears on a local run.
- An empty chat shows six suggestion cards (two per group) instead of a blank page. The welcome block is one
  container and is skipped as soon as there is a question, so it never lingers while the agent thinks.
- The sidebar holds New conversation, the brand picker and the examples in groups (Ask, Plan, Charts, from a
  `group` field in brand.yaml); model and pass rate moved into "About this assistant".
- Answers open with a green "Verified" or amber "Check numbers" badge, and headings inside an answer are
  shown at body size so a reply does not read as a document.
- Charts: axis titles in words ("Channel", "Spend (INR lakh)"), values on the bars when there are 12 or fewer,
  faint gridlines, toolbar on hover. Chart series no longer use the brand's dark colour, which vanished on the
  dark theme.

A test caught a bug while building this: the welcome loop reused the name `question`, overwriting the user's
question with the last card's text, so every typed question was replaced.

## Budget optimiser: same answer on every platform

**Bug found by CI.** Linux CI failed where Windows passed: Frostleaf's budget optimisation reported failure,
and Brewbloom's `budget_scenarios.csv` differed in the fourth decimal, which the byte-for-byte freshness test
caught. Only that file differed; every other output matched exactly. The cause was the optimisation itself:
SLSQP worked on raw units (objective in thousands of sales, variables near 1) with finite-difference
gradients, so its line search was fragile and stopped on a flat objective with the multipliers only accurate
to about 1e-6. Different maths libraries took different paths, and Search ended at +39.9999% instead of its
+40% limit.

Fix, in the generator rather than the tests: the objective is a share of current contribution and the budget
constraint uses spend shares, so both are near 1; SLSQP gets the exact gradient (adstock is linear in spend,
so it is the Hill derivative times the adstocked spend); and the budget table is written to 2 decimals. Eight
perturbed starting points now give byte-identical output, on scipy 1.17 and 1.18. Three numbers in the
Brewbloom deck moved by 0.1 as the optimum became exact.
