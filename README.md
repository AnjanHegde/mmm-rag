# MMM-RAG: Ask questions of a Marketing Mix Model

A retrieval-augmented assistant that answers questions about MMM results — ROI, contributions,
budget scenarios and methodology — with exact numbers and cited sources.

All data is **synthetic**: a fictional instant-coffee brand, *Brewbloom*, generated from a known
data-generating process. Because the true parameters are known, every answer the assistant gives
can be checked against ground truth.

## Status
- [x] Step 1 — Synthetic brand and MMM outputs
- [ ] Step 2 — Readout deck and supporting documents
- [ ] Step 3 — Ingestion (DuckDB + document chunks)
- [ ] Step 4 — Retrieval
- [ ] Step 5 — Tools (SQL, spend simulator)
- [ ] Step 6 — Agent
- [ ] Step 7 — Evaluation
- [ ] Step 8 — UI

## Quick start
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
pip install -e .
python -m mmm_rag.data.generate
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

See [`docs/decisions.md`](docs/decisions.md) for design choices.
