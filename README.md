# MMM-RAG: Ask questions of a Marketing Mix Model

A retrieval-augmented assistant that answers questions about MMM results — ROI, contributions,
budget scenarios and methodology — with exact numbers and cited sources.

All data is **synthetic**: a fictional instant-coffee brand, *Brewbloom*, generated from a known
data-generating process. Because the true parameters are known, every answer the assistant gives
can be checked against ground truth.

## Status
- [x] Step 1 — Synthetic brand and MMM outputs
- [x] Step 2 — Readout deck and supporting documents
- [x] Step 3 — Ingestion (DuckDB + document chunks)
- [x] Step 4 — Retrieval
- [x] Step 5 — Tools (SQL, spend simulator, document search)
- [x] Step 6 — Agent
- [x] Step 7 — Evaluation
- [ ] Step 8 — UI

## Quick start
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
pip install -e .
python -m mmm_rag.data.generate
python -m mmm_rag.docs.build
python -m mmm_rag.ingest.build
python -m mmm_rag.retrieval.build
pytest
```

## Data (`data/outputs/`)
| File | Contents |
|---|---|
| `weekly_input.csv` | Weekly spend by channel, price, distribution, competitor promo, sales — per market |
| `contributions_weekly.csv` | Weekly contribution of every driver, per market |
| `decomposition_summary.csv` | Total contribution and share of sales by driver |
| `channel_summary.csv` | Spend, contribution, ROI with 90% interval, mROI — by period and market |
| `response_curve_params.csv` | Adstock, saturation and coefficient per channel and market |
| `response_curves.csv` | Contribution at 0–2× current spend, flagged for the trusted range |
| `budget_scenarios.csv` | Same-budget reallocation that maximises media contribution |
| `model_fit.csv` | R² and MAPE per market |
| `ground_truth.json` | True parameters used for evaluation |

## Documents (`docs/source/`)
| File | Contents |
|---|---|
| `brewbloom_mmm_readout.pptx` | 12-slide results readout with native charts and speaker notes |
| `model_card.md` | Model structure, transformations, metrics definitions, fit |
| `variable_dictionary.md` | Every variable: definition, unit, source, transformation |
| `caveats_faq.md` | Limitations and answers to common stakeholder questions |

All numbers in the deck and documents come from `src/mmm_rag/docs/facts.py`, and tests fail if any
committed document is out of date with the data.

## Ingestion (`data/`)
| Output | Contents |
|---|---|
| `mmm.duckdb` | All output tables, views (`v_channel_roi`, `v_roi_by_market`, `v_roi_by_year`) and a `schema_catalog` describing every column. Rebuilt locally, not committed |
| `chunks.jsonl` | 44 self-contained text chunks: one per slide (text, tables, chart data, speaker notes), one per document section, one per FAQ question |

## Retrieval
Hybrid search: BM25 keyword scores and `BAAI/bge-small-en-v1.5` embeddings, merged with reciprocal rank
fusion, with optional metadata filters (e.g. only caveats).

```bash
python -m mmm_rag.retrieval.search "Should we stop spending on newspaper ads?"
python -m mmm_rag.retrieval.evaluate      # scores bm25, dense and hybrid on 22 labelled questions
```
Results: [`evaluation/retrieval_results.md`](evaluation/retrieval_results.md).

## Tools
Three tools with provider-neutral JSON-schema specs, each returning content plus citations:

| Tool | Answers | Guardrail |
|---|---|---|
| `query_mmm_data` | Any number, via read-only SQL on DuckDB | Read-only, no file/network access, single SELECT only, row cap, timeout |
| `simulate_spend` | "What if we change spend?" using the response curves | Refuses changes outside 0.5×–1.5× of current spend |
| `search_docs` | Explanations, methodology, caveats | Optional document-type filter |

```bash
python -m mmm_rag.tools.registry query_mmm_data "{\"sql\": \"SELECT channel, roi, mroi FROM v_channel_roi\"}"
python -m mmm_rag.tools.registry simulate_spend "{\"changes\": [{\"channel\": \"search\", \"change_pct\": 20}]}"
```

## Agent
A LangGraph agent: Gemini chooses tools, sees their results, drafts a cited answer, and a grounding check
verifies that every number in the draft came from a tool before it is returned.

```
agent ──(tool calls)──▶ tools ──▶ agent
  └──(draft)──▶ verify ──(unsupported numbers, once)──▶ agent
                   └──▶ answer with sources
```

```bash
copy .env.example .env          # then add your Gemini API key from https://aistudio.google.com
python -m mmm_rag.agent.chat --trace
python -m mmm_rag.agent.chat -q "Should we cut Print?"
```

## Evaluation
39 golden questions across 8 categories — lookups, comparisons, what-ifs, explanations, recommendations,
refusals, adversarial prompts and follow-ups. Expected numbers are computed from ground truth at run time
(SQL or the simulator), so the set stays correct if the data is regenerated. Scoring is deterministic: numbers,
tool choice, citations, grounding, key points, refusals.

```bash
python -m mmm_rag.eval.run                    # full run (~10 min on the free tier)
python -m mmm_rag.eval.run --category what_if --delay 0
```
Latest results: [`evaluation/scorecard.md`](evaluation/scorecard.md). Every run is kept in `evaluation/runs/`
and the scorecard compares each run with the previous one.

See [`docs/decisions.md`](docs/decisions.md) for design choices.
