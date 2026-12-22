# Evaluation

Sample: 8 chunks evaluated of 8.

## Review outcome

- passed: 4
- first_review_pass: 1
- mech_hard: 0
- dismissed_issues: 17
- flagged: 4
- open_issues_by_agreement: {2: 4}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 12 · tie 8 · loss 4 (win rate 50%, loss rate 17%)
- vs b: win 15 · tie 9 · loss 0 (win rate 62%, loss rate 0%)
- vs c: win 16 · tie 8 · loss 0 (win rate 67%, loss rate 0%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 4 · tie 3 · loss 1 (win rate 50%, loss rate 12%; sign test p = 0.375 — not significant)
- vs b: win 8 · tie 0 · loss 0 (win rate 100%, loss rate 0%; sign test p = 0.008)
- vs c: win 8 · tie 0 · loss 0 (win rate 100%, loss rate 0%; sign test p = 0.008)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
