# Evaluation

Sample: 32 chunks evaluated of 32.

## Review outcome

- flagged: 32
- first_review_pass: 0
- mech_hard: 4
- dismissed_issues: 0
- open_issues_by_agreement: {3: 4, 2: 42, 1: 170}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 42 · tie 43 · loss 11 (win rate 44%, loss rate 11%)
- vs b: win 40 · tie 45 · loss 11 (win rate 42%, loss rate 11%)
- vs c: win 48 · tie 44 · loss 4 (win rate 50%, loss rate 4%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 23 · tie 5 · loss 4 (win rate 72%, loss rate 12%; sign test p = 0.000)
- vs b: win 21 · tie 7 · loss 4 (win rate 66%, loss rate 12%; sign test p = 0.001)
- vs c: win 27 · tie 3 · loss 2 (win rate 84%, loss rate 6%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
