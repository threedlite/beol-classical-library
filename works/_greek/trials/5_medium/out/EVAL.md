# Evaluation

Sample: 8 chunks evaluated of 8.

## Review outcome

- passed: 1
- first_review_pass: 0
- mech_hard: 1
- dismissed_issues: 0
- flagged: 7
- open_issues_by_agreement: {2: 4, 1: 44}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs vs works/_greek/trials/3_predict8192: win 5 · tie 13 · loss 6 (win rate 21%, loss rate 25%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs vs works/_greek/trials/3_predict8192: win 2 · tie 3 · loss 3 (win rate 25%, loss rate 38%; sign test p = 1.000 — not significant)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
