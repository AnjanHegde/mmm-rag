# Retrieval evaluation

24 questions · embedder `BAAI/bge-small-en-v1.5` · hit = any relevant chunk retrieved

| Mode | hit@1 | hit@3 | hit@5 | mrr |
|---|---|---|---|---|
| bm25 | 0.46 | 0.79 | 0.96 | 0.64 |
| dense | 0.75 | 0.92 | 0.96 | 0.84 |
| hybrid | 0.67 | 1.00 | 1.00 | 0.82 |

## Rank of first relevant chunk per question

| Question | bm25 | dense | hybrid |
|---|---|---|---|
| q01: What is adstock and how is it modelled? | 4 | 1 | 1 |
| q02: Which channel gives the best return per dollar? | miss | 1 | 1 |
| q03: Why did sales drop this year? | 1 | 1 | 1 |
| q04: Should we stop paying creators to post about us? | 4 | 1 | 2 |
| q05: What happens if we spend twice as much on search? | 3 | 1 | 2 |
| q06: How reliable is the influencer ROI estimate? | 3 | 1 | 2 |
| q07: What is the difference between ROI and marginal ROI? | 1 | 1 | 1 |
| q08: Which region responds best to advertising? | 1 | 1 | 1 |
| q09: How well does the model fit the data? | 1 | 1 | 1 |
| q10: How is numeric distribution measured? | 2 | 4 | 3 |
| q11: What constraints does the budget optimiser use? | 5 | 2 | 2 |
| q12: How much extra sales can we get without increasing the budget? | 1 | 2 | 1 |
| q13: What share of sales comes from media versus base? | 2 | 1 | 1 |
| q14: Can we trust the price elasticity? | 1 | 1 | 1 |
| q15: Is this causal or just correlation? | 1 | 1 | 1 |
| q16: What are the main recommendations? | 2 | 1 | 1 |
| q17: How do markets share information in the model? | 1 | 1 | 1 |
| q18: Which channel contributes the most sales in total? | 2 | 1 | 2 |
| q19: Why is 2025 not directly comparable with 2026? | 2 | 1 | 2 |
| q20: What does the spend_retail_media column mean? | 3 | miss | 3 |
| q21: Is TV saturated? | 1 | 1 | 1 |
| q22: Is this real client data? | 1 | 2 | 1 |
| q23: Are our Amazon and Walmart ads worth it? | 4 | 2 | 1 |
| q24: When is the seasonal peak? | 1 | 1 | 1 |
