# Evaluation

Sample: 64 chunks evaluated of 64.

## Review outcome

- passed: 59
- first_review_pass: 3
- mech_hard: 0
- dismissed_issues: 91
- flagged: 5
- open_issues_by_agreement: {2: 5, 1: 4}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 111 · tie 73 · loss 8 (win rate 58%, loss rate 4%)
- vs b: win 96 · tie 85 · loss 11 (win rate 50%, loss rate 6%)
- vs c: win 111 · tie 76 · loss 5 (win rate 58%, loss rate 3%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 56 · tie 6 · loss 2 (win rate 88%, loss rate 3%; sign test p = 0.000)
- vs b: win 54 · tie 8 · loss 2 (win rate 84%, loss rate 3%; sign test p = 0.000)
- vs c: win 57 · tie 6 · loss 1 (win rate 89%, loss rate 2%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
