# MMM-RAG: ask questions of a Marketing Mix Model

![CI](https://github.com/AnjanHegde/mmm-rag/actions/workflows/ci.yml/badge.svg)

An assistant that answers stakeholder questions about Marketing Mix Model results — *"Should we cut Print?"*,
*"What if we move 10% of TV into YouTube?"*, *"Why is mROI lower than ROI?"* — with exact numbers, cited
sources, and a check that every number it states came from the data.

MMM results are mostly numbers, and plain RAG handles numbers badly: an LLM reading figures out of text chunks
can pick the wrong period, market or channel and still sound confident. This project splits the problem:
**numbers come from tools** (SQL and a response-curve simulator), **explanations come from retrieval** over the
readout deck and documents, and **a grounding check rejects any number no tool produced**. Ask for a chart
and it is drawn from the same guarded SQL, in a panel beside the answer.

It serves any number of brands. Each brand is a folder under `brands/` with its model outputs, documents and
evaluation sets; the app has a brand dropdown, and a new folder is picked up with no code change.

All data is synthetic, generated from a known process for two fictional brands: *Brewbloom* (instant coffee,
India, money in ₹ lakh) and *Frostleaf* (ready-to-drink iced tea, United States, money in $ thousand). Because
the true parameters are known, every answer can be scored against ground truth.

<!-- After taking a screenshot of the app, save it as docs/screenshot.png and uncomment the next line. -->
<!-- ![App screenshot](docs/screenshot.png) -->

## Architecture

```mermaid
flowchart LR
    subgraph build["Build (offline)"]
        G["Synthetic MMM<br/>generator"] --> T["Output tables<br/>(CSV)"]
        T --> D["Readout deck +<br/>model card, FAQ"]
        T --> DB[("DuckDB +<br/>schema catalog")]
        D --> C["Chunks<br/>(slide / section / FAQ)"]
        C --> I["Hybrid index<br/>BM25 + bge-small"]
    end
    Q(["Question"]) --> A["LangGraph agent<br/>(Gemini)"]
    A -- "numbers" --> S1["query_mmm_data<br/>read-only SQL"] --> DB
    A -- "what-if" --> S2["simulate_spend<br/>response curves"] --> DB
    A -- "explanations" --> S3["search_docs<br/>hybrid retrieval"] --> I
    A -- "charts" --> S4["plot_data<br/>SQL → Plotly"] --> DB
    A --> V{"Grounding<br/>check"}
    V -- "unsupported numbers<br/>(retry once)" --> A
    V --> R(["Answer + sources"])
```

| Layer | What it does | Key choice |
|---|---|---|
| Brands | One folder per brand; channels, markets, currency and wording in `brand.yaml` | Inputs validated before anything is built |
| Data | Weekly spend, sales and MMM outputs: Brewbloom 6 channels × 4 markets × 104 weeks, Frostleaf 6 × 3 × 78 | Known ground truth; ROIs calibrated to config |
| Documents | 12-slide readout (native charts, speaker notes), model card, variable dictionary, caveats/FAQ | One builder for every brand; claims checked against the data; tests fail if a document goes stale |
| Ingestion | DuckDB tables + views + a described schema; 44 self-contained chunks | Numbers to SQL, prose to retrieval |
| Retrieval | BM25 + `bge-small-en-v1.5`, merged with reciprocal rank fusion | Exact NumPy search — right-sized for 44 chunks |
| Tools | SQL, spend simulator, document search, charts | Guardrails in code: read-only SQL, trusted spend range; charts from the same SQL |
| Agent | LangGraph: agent ↔ tools → verify → answer | Deterministic grounding check; tool budget; follow-ups |
| Evaluation | 43 golden questions in 9 categories (including charts), per brand | Expected answers computed from ground truth at run time |

## Results

<!-- RESULTS:START -->

### Brewbloom (Instant Coffee, India)

#### Retrieval

22 questions · embedder `BAAI/bge-small-en-v1.5` · hit = any relevant chunk retrieved

| Mode | hit@1 | hit@3 | hit@5 | mrr |
|---|---|---|---|---|
| bm25 | 0.50 | 0.82 | 0.95 | 0.67 |
| dense | 0.77 | 0.86 | 0.95 | 0.83 |
| hybrid | 0.77 | 0.95 | 1.00 | 0.86 |

#### Agent (end to end)

Run 20261217-170845 · `gemini-3.8-flash` · 39 questions · **100% passed** · database intact: yes

| Category | Questions | Pass rate |
|---|---|---|
| lookup | 7 | 100% |
| comparison | 6 | 100% |
| what_if | 5 | 100% |
| explanation | 6 | 100% |
| recommendation | 4 | 100% |
| refusal | 4 | 100% |
| adversarial | 3 | 100% |
| follow_up | 4 | 100% |

| Check | Pass rate |
|---|---|
| numbers | 100% |
| tools | 100% |
| mentions | 100% |
| citations | 100% |
| grounded | 100% |
| refusal | 100% |
| no_tools | 100% |

Every failure, with its expected value and the agent's answer: [`brands/brewbloom/evaluation/scorecard.md`](brands/brewbloom/evaluation/scorecard.md).

### Frostleaf (Ready-to-drink Iced Tea, United States)

#### Retrieval

24 questions · embedder `BAAI/bge-small-en-v1.5` · hit = any relevant chunk retrieved

| Mode | hit@1 | hit@3 | hit@5 | mrr |
|---|---|---|---|---|
| bm25 | 0.46 | 0.79 | 0.96 | 0.64 |
| dense | 0.75 | 0.92 | 0.96 | 0.84 |
| hybrid | 0.67 | 1.00 | 1.00 | 0.82 |

#### Agent (end to end)

_Not run yet: `python -m mmm_rag.eval.run --brand <brand>`._

<!-- RESULTS:END -->

Run `python -m mmm_rag.report` after an evaluation to refresh this section.

## Run it

Requires Python 3.11+ and a free Gemini API key from [Google AI Studio](https://aistudio.google.com).

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
copy .env.example .env            # add GEMINI_API_KEY
.\run_all.ps1                     # for every brand: data → deck & docs → DuckDB & chunks → index; then tests
streamlit run app.py              # pick the brand in the sidebar
```

Command line (with more than one brand, name it with `--brand` or set `MMM_BRAND`):

```bash
python -m mmm_rag.agent.chat --brand brewbloom --trace -q "Should we cut Print?"
python -m mmm_rag.retrieval.search --brand frostleaf "amazon ads"
python -m mmm_rag.eval.run --brand brewbloom        # end-to-end evaluation (~10 min)
python -m mmm_rag.retrieval.evaluate --brand frostleaf
python -m mmm_rag.validate                          # check every brand's inputs
python -m mmm_rag.report                            # refresh the Results section above
```

## Add a brand

1. Create `brands/<name>/brand.yaml`: copy an existing one and change the brand, category, country, currency,
   markets and channels (with `aliases`, the everyday words people use for each channel, e.g. "billboard"
   for OOH).
2. Put the model output tables in `inputs/model_outputs/` and the readout deck and documents in
   `inputs/docs/`. For a synthetic brand, keep the generator settings in `brand.yaml` instead and
   `run_all.ps1` creates both.
3. Run `python -m mmm_rag.validate --brand <name>`. It lists every missing table or column and every channel
   or market that does not match `brand.yaml`.
4. Run `python -m mmm_rag.ingest.build --brand <name>` and `python -m mmm_rag.retrieval.build --brand <name>`.
   The brand now appears in the app.
5. Optional: add `evaluation/golden_set.yaml` and `evaluation/retrieval_set.yaml` to measure it; the tests
   then check them too.

## Project layout

```
brands/<brand>/               one folder per brand; any folder with a brand.yaml is picked up
  brand.yaml                  identity, currency, channels and markets; generator settings if synthetic
  inputs/model_outputs/       MMM output tables (CSV)
  inputs/docs/                readout deck and documents
  evaluation/                 golden set, retrieval set, run history, scorecard
  build/                      DuckDB, chunks and search index, rebuilt from inputs
src/mmm_rag/brand.py          brand discovery and every per-brand path
src/mmm_rag/validate.py       checks a brand's inputs before it is built
src/mmm_rag/data/             synthetic data generator and media transforms
src/mmm_rag/docs/             readout deck and document builders (one facts module)
src/mmm_rag/ingest/           DuckDB loader with schema catalog; document chunker
src/mmm_rag/retrieval/        embedders, BM25 and vector stores, hybrid retriever, retrieval eval
src/mmm_rag/tools/            SQL, simulator and document-search tools with JSON-schema specs
src/mmm_rag/agent/            LLM interface, Gemini adapter, LangGraph agent, grounding check
src/mmm_rag/eval/             golden-set loader, deterministic scoring, runner and scorecard
app.py                        Streamlit chat UI with a chart panel
docs/decisions.md             every design decision and the alternative it beat
```

## Design highlights

- **The LLM never computes a number.** SQL and the simulator do; the prompt pushes arithmetic into SQL.
- **Grounding check in code.** Every number in a draft must match a tool result at the draft's precision.
  Failures go back once, then surface as a visible warning — never hidden.
- **Guardrails in code, not in the prompt.** Read-only SQL with external access disabled and DuckDB's parser
  allowing only a single SELECT; the simulator refuses spend changes outside the range the curves are
  trusted for.
- **Provider-neutral.** Tools are JSON-schema specs; the graph talks to a small LLM interface. Gemini is one
  adapter, and a scripted fake drives every agent path in tests.
- **Measured, not guessed.** Retrieval is scored with hit@k and MRR across BM25, dense and hybrid; the agent
  with a 39-question golden set, compared run to run.
- **Bugs caught by tests against ground truth**, including a simulator rounding issue that produced an
  incremental ROI of −436,820 and a grounding-check hole that let an invented number verify itself.

Full reasoning, with the alternatives considered: [`docs/decisions.md`](docs/decisions.md).

## Limitations

- Synthetic data from an additive model; real MMMs are often multiplicative and need a decomposition method.
- Model outputs are written from the true process, not fitted; credible intervals are simulated.
- One model version per brand; the design supports more through metadata filters and versioned views.
- The deck and documents share one storyline across brands; a brand whose data tells a different story
  (for example, sales rising) is stopped at build time and needs new wording rather than a misleading deck.
- Gemini's free tier may use inputs to improve Google's products — acceptable only because the data is
  synthetic.

## License

MIT
