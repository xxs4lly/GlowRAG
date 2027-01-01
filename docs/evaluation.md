# Evaluation

Results live in [`evals/results`](../evals/results). To reproduce them, ingest the real corpus,
set `GLOWRAG_LLM_BASE_URL` and run `just eval`.

## Questions

[`evals/questions.jsonl`](../evals/questions.jsonl) has 64 questions, written before the system was
first run on the real corpus:

| Split | Answerable | Should be declined | Used for |
| --- | --- | --- | --- |
| `dev` | 10 | 4 | prompt changes |
| `test` | 40 | 10 | reported numbers |

Questions to decline are off topic, about products that are not makeup, or carry an impossible
budget such as "Mascara under $0.25".

## Relevance judgments

[`evals/qrels.json`](../evals/qrels.json) was built by pooling, as in TREC:

1. `glowrag eval pool` collects the top 10 of all four systems for each answerable question: 1,211
   question and review pairs.
2. Pairs are sorted by review id, so the judge cannot see which system found them or at what rank.
3. An LLM (`claude-haiku-5-5`) grades each pair: **2** if the review directly says the product meets
   the need, **1** if it only hints at it, **0** otherwise.
4. Budgets are enforced by code. Products over budget, or with no price, get a 0.

Precision, recall and MRR count only grade 2 as relevant. nDCG uses all grades. One test question has
no grade 2 review and is left out of retrieval metrics, which leaves 39.

`glowrag eval retrieval` fails if a system returns a review nobody judged, so a ranking change cannot
be scored against stale judgments by accident.

## Answers

`glowrag eval answers` runs the whole pipeline and counts when it answers and when it declines. The
quality of picks was graded separately, by the same LLM judge:

| Version | Test picks | Graded on | Passed |
| --- | --- | --- | --- |
| Model explains picks in its own words | 89 | every claim is supported by the cited reviews | 36 |
| Model selects verified quotes | 71 | the quotes show the product meets the need | 57 |

These two rows ask different questions, so they are not a before and after of one metric. With
verified quotes the first question no longer applies: the text shown is the review itself.

## Limits

- **The judge is a model.** No person has checked its grades systematically.
- **Recall is relative to the pool.** Relevant reviews that no system found are unknown.
- **The test split was run four times** while the prompt changed. Changes were chosen on `dev`, except
  for the move to verified quotes, which came from reading test explanations. Treat the answer numbers
  as slightly optimistic.
- **Fifty questions is a small set.** A difference of one or two answers is noise.
