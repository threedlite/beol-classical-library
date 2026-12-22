# Evaluation

Sample: 10 chunks evaluated of 10.

## Review outcome

- flagged: 3
- first_review_pass: 0
- mech_hard: 0
- dismissed_issues: 16
- passed: 7
- open_issues_by_agreement: {2: 5}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 22 · tie 6 · loss 2 (win rate 73%, loss rate 7%)
- vs b: win 19 · tie 11 · loss 0 (win rate 63%, loss rate 0%)
- vs c: win 18 · tie 10 · loss 2 (win rate 60%, loss rate 7%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 9 · tie 1 · loss 0 (win rate 90%, loss rate 0%; sign test p = 0.004)
- vs b: win 10 · tie 0 · loss 0 (win rate 100%, loss rate 0%; sign test p = 0.002)
- vs c: win 8 · tie 2 · loss 0 (win rate 80%, loss rate 0%; sign test p = 0.008)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
