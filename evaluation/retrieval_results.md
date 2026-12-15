# Retrieval evaluation

22 questions · embedder `BAAI/bge-small-en-v1.5` · hit = any relevant chunk retrieved

| Mode | hit@1 | hit@3 | hit@5 | mrr |
|---|---|---|---|---|
| bm25 | 0.45 | 0.77 | 0.91 | 0.62 |
| dense | 0.77 | 0.86 | 0.91 | 0.82 |
| hybrid | 0.73 | 0.91 | 0.95 | 0.81 |

## Rank of first relevant chunk per question

| Question | bm25 | dense | hybrid |
|---|---|---|---|
| q01: What is adstock and how is it modelled? | 4 | 1 | 1 |
| q02: Which channel gives the best return per rupee? | miss | 1 | 3 |
| q03: Why did sales drop last year? | 1 | 1 | 1 |
| q04: Should we stop spending on newspaper ads? | miss | miss | miss |
| q05: What happens if we spend twice as much on search? | 3 | 1 | 2 |
| q06: How reliable is the OOH ROI estimate? | 3 | 1 | 1 |
| q07: What is the difference between ROI and marginal ROI? | 1 | 1 | 1 |
| q08: Which region responds best to advertising? | 1 | 1 | 1 |
| q09: How well does the model fit the data? | 1 | 1 | 1 |
| q10: How is numeric distribution measured? | 2 | 5 | 3 |
| q11: What constraints does the budget optimiser use? | 5 | 2 | 2 |
| q12: How much extra sales can we get without increasing the budget? | 1 | 3 | 1 |
| q13: What share of sales comes from media versus base? | 3 | 1 | 1 |
| q14: Can we trust the price elasticity? | 1 | 1 | 1 |
| q15: Is this causal or just correlation? | 1 | 1 | 1 |
| q16: What are the main recommendations? | 2 | 1 | 1 |
| q17: How do markets share information in the model? | 1 | 1 | 1 |
| q18: Which channel contributes the most sales in total? | 2 | 1 | 1 |
| q19: Why is 2024 not directly comparable with 2025? | 2 | 1 | 1 |
| q20: What does the spend_meta column mean? | 4 | miss | 5 |
| q21: Is TV saturated? | 1 | 1 | 1 |
| q22: Is this real client data? | 1 | 1 | 1 |
