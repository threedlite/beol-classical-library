# Evaluation

Sample: 64 chunks evaluated of 64.

## Review outcome

- passed: 51
- first_review_pass: 16
- mech_hard: 0
- dismissed_issues: 15
- flagged: 13
- open_issues_by_agreement: {3: 1, 1: 20}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 96 · tie 84 · loss 12 (win rate 50%, loss rate 6%)
- vs b: win 138 · tie 51 · loss 3 (win rate 72%, loss rate 2%)
- vs c: win 116 · tie 68 · loss 8 (win rate 60%, loss rate 4%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 52 · tie 8 · loss 4 (win rate 81%, loss rate 6%; sign test p = 0.000)
- vs b: win 61 · tie 3 · loss 0 (win rate 95%, loss rate 0%; sign test p = 0.000)
- vs c: win 56 · tie 5 · loss 3 (win rate 88%, loss rate 5%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
