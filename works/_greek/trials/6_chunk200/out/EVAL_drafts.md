# Evaluation

Sample: 14 chunks evaluated of 14.

## Review outcome

- passed: 9
- first_review_pass: 0
- mech_hard: 0
- dismissed_issues: 23
- flagged: 5
- open_issues_by_agreement: {3: 1, 2: 4}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 25 · tie 12 · loss 5 (win rate 60%, loss rate 12%)
- vs b: win 26 · tie 15 · loss 1 (win rate 62%, loss rate 2%)
- vs c: win 25 · tie 16 · loss 1 (win rate 60%, loss rate 2%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 10 · tie 2 · loss 2 (win rate 71%, loss rate 14%; sign test p = 0.039)
- vs b: win 14 · tie 0 · loss 0 (win rate 100%, loss rate 0%; sign test p = 0.000)
- vs c: win 13 · tie 1 · loss 0 (win rate 93%, loss rate 0%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
