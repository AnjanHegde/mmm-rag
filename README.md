# MMM-RAG: ask questions of a Marketing Mix Model

![CI](https://github.com/AnjanHegde/mmm-rag/actions/workflows/ci.yml/badge.svg)

An assistant that answers stakeholder questions about Marketing Mix Model results — *"Should we cut Print?"*,
*"What if we move 10% of TV into YouTube?"*, *"Why is mROI lower than ROI?"* — with exact numbers, cited
sources, and a check that every number it states came from the data.

MMM results are mostly numbers, and plain RAG handles numbers badly: an LLM reading figures out of text chunks
can pick the wrong period, market or channel and still sound confident. This project splits the problem:
**numbers come from tools** (SQL and a response-curve simulator), **explanations come from retrieval** over the
readout deck and documents, and **a grounding check rejects any number no tool produced**.

All data is synthetic: a fictional instant-coffee brand, *Brewbloom*, generated from a known process. Because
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
    A --> V{"Grounding<br/>check"}
    V -- "unsupported numbers<br/>(retry once)" --> A
    V --> R(["Answer + sources"])
```

| Layer | What it does | Key choice |
|---|---|---|
| Data | Weekly spend, sales and MMM outputs for 6 channels × 4 markets × 104 weeks | Known ground truth; ROIs calibrated to config |
| Documents | 12-slide readout (native charts, speaker notes), model card, variable dictionary, caveats/FAQ | Every figure from one facts module; tests fail if a document goes stale |
| Ingestion | DuckDB tables + views + a described schema; 44 self-contained chunks | Numbers to SQL, prose to retrieval |
| Retrieval | BM25 + `bge-small-en-v1.5`, merged with reciprocal rank fusion | Exact NumPy search — right-sized for 44 chunks |
| Tools | SQL, spend simulator, document search | Guardrails in code: read-only SQL, trusted spend range |
| Agent | LangGraph: agent ↔ tools → verify → answer | Deterministic grounding check; tool budget; follow-ups |
| Evaluation | 39 golden questions in 8 categories | Expected answers computed from ground truth at run time |

## Results

<!-- RESULTS:START -->

### Retrieval

22 questions · embedder `BAAI/bge-small-en-v1.5` · hit = any relevant chunk retrieved

| Mode | hit@1 | hit@3 | hit@5 | mrr |
|---|---|---|---|---|
| bm25 | 0.50 | 0.82 | 0.95 | 0.67 |
| dense | 0.77 | 0.86 | 0.95 | 0.83 |
| hybrid | 0.77 | 0.95 | 1.00 | 0.86 |

### Agent (end to end)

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
.\run_all.ps1                     # data → deck & docs → DuckDB & chunks → index → tests
streamlit run app.py
```

Command line:

```bash
python -m mmm_rag.agent.chat --trace -q "Should we cut Print?"
python -m mmm_rag.retrieval.search "newspaper ads"
python -m mmm_rag.eval.run                  # end-to-end evaluation (~10 min on the free tier)
python -m mmm_rag.retrieval.evaluate        # retrieval evaluation
python -m mmm_rag.report                    # refresh the Results section above
```

## Project layout

```
brands/<brand>/               one folder per brand; any folder with a brand.yaml is picked up
  brand.yaml                  identity and ground-truth parameters (true ROIs, adstock, saturation, markets)
  inputs/model_outputs/       MMM output tables (CSV)
  inputs/docs/                readout deck and documents
  evaluation/                 golden set, retrieval set, run history, scorecard
  build/                      DuckDB, chunks and search index, rebuilt from inputs
src/mmm_rag/brand.py          brand discovery and every per-brand path
src/mmm_rag/data/             synthetic data generator and media transforms
src/mmm_rag/docs/             readout deck and document builders (one facts module)
src/mmm_rag/ingest/           DuckDB loader with schema catalog; document chunker
src/mmm_rag/retrieval/        embedders, BM25 and vector stores, hybrid retriever, retrieval eval
src/mmm_rag/tools/            SQL, simulator and document-search tools with JSON-schema specs
src/mmm_rag/agent/            LLM interface, Gemini adapter, LangGraph agent, grounding check
src/mmm_rag/eval/             golden-set loader, deterministic scoring, runner and scorecard
app.py                        Streamlit chat UI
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
- One brand and one model version; the design supports more through metadata filters and versioned views.
- Gemini's free tier may use inputs to improve Google's products — acceptable only because the data is
  synthetic.

## License

MIT
