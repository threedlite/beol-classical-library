# Evaluation

Sample: 8 chunks evaluated of 8.

## Review outcome

- flagged: 4
- first_review_pass: 0
- mech_hard: 1
- dismissed_issues: 11
- passed: 4
- open_issues_by_agreement: {2: 4}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 10 · tie 9 · loss 5 (win rate 42%, loss rate 21%)
- vs b: win 12 · tie 10 · loss 2 (win rate 50%, loss rate 8%)
- vs c: win 15 · tie 8 · loss 1 (win rate 62%, loss rate 4%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 4 · tie 2 · loss 2 (win rate 50%, loss rate 25%; sign test p = 0.688 — not significant)
- vs b: win 6 · tie 1 · loss 1 (win rate 75%, loss rate 12%; sign test p = 0.125 — not significant)
- vs c: win 8 · tie 0 · loss 0 (win rate 100%, loss rate 0%; sign test p = 0.008)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
