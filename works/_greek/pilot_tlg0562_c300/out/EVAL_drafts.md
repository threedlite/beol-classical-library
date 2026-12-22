# Evaluation

Sample: 64 chunks evaluated of 64.

## Review outcome

- passed: 55
- first_review_pass: 0
- mech_hard: 0
- dismissed_issues: 77
- flagged: 9
- open_issues_by_agreement: {3: 1, 2: 9}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 117 · tie 69 · loss 6 (win rate 61%, loss rate 3%)
- vs b: win 110 · tie 72 · loss 10 (win rate 57%, loss rate 5%)
- vs c: win 122 · tie 69 · loss 1 (win rate 64%, loss rate 1%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 57 · tie 5 · loss 2 (win rate 89%, loss rate 3%; sign test p = 0.000)
- vs b: win 56 · tie 8 · loss 0 (win rate 88%, loss rate 0%; sign test p = 0.000)
- vs c: win 63 · tie 1 · loss 0 (win rate 98%, loss rate 0%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
