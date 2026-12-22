# Evaluation

Sample: 64 chunks evaluated of 64.

## Review outcome

- passed: 14
- first_review_pass: 3
- mech_hard: 0
- dismissed_issues: 0
- flagged: 50
- open_issues_by_agreement: {3: 4, 2: 26, 1: 162}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 87 · tie 81 · loss 24 (win rate 45%, loss rate 12%)
- vs b: win 81 · tie 85 · loss 26 (win rate 42%, loss rate 14%)
- vs c: win 105 · tie 73 · loss 14 (win rate 55%, loss rate 7%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 45 · tie 9 · loss 10 (win rate 70%, loss rate 16%; sign test p = 0.000)
- vs b: win 41 · tie 16 · loss 7 (win rate 64%, loss rate 11%; sign test p = 0.000)
- vs c: win 51 · tie 8 · loss 5 (win rate 80%, loss rate 8%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
