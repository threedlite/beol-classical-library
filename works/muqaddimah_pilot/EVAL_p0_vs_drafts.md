# Evaluation

Sample: 40 chunks evaluated of 40.

## Review outcome

- passed: 37
- first_review_pass: 10
- mech_hard: 0
- dismissed_issues: 33
- flagged: 3
- open_issues_by_agreement: {2: 3}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 59 · tie 54 · loss 7 (win rate 49%, loss rate 6%)
- vs b: win 74 · tie 44 · loss 2 (win rate 62%, loss rate 2%)
- vs c: win 71 · tie 42 · loss 7 (win rate 59%, loss rate 6%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 30 · tie 8 · loss 2 (win rate 75%, loss rate 5%; sign test p = 0.000)
- vs b: win 37 · tie 3 · loss 0 (win rate 92%, loss rate 0%; sign test p = 0.000)
- vs c: win 34 · tie 5 · loss 1 (win rate 85%, loss rate 2%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
