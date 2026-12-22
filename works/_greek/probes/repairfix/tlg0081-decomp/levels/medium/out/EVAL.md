# Evaluation

Sample: 32 chunks evaluated of 32.

## Review outcome

- flagged: 32
- first_review_pass: 0
- mech_hard: 3
- dismissed_issues: 0
- open_issues_by_agreement: {3: 1, 2: 13, 1: 101}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 41 · tie 53 · loss 2 (win rate 43%, loss rate 2%)
- vs b: win 49 · tie 41 · loss 6 (win rate 51%, loss rate 6%)
- vs c: win 51 · tie 42 · loss 3 (win rate 53%, loss rate 3%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 23 · tie 8 · loss 1 (win rate 72%, loss rate 3%; sign test p = 0.000)
- vs b: win 26 · tie 5 · loss 1 (win rate 81%, loss rate 3%; sign test p = 0.000)
- vs c: win 27 · tie 3 · loss 2 (win rate 84%, loss rate 6%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
