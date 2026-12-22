# Evaluation

Sample: 8 chunks evaluated of 8.

## Review outcome

- passed: 4
- first_review_pass: 1
- mech_hard: 0
- dismissed_issues: 17
- flagged: 4
- open_issues_by_agreement: {2: 4}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs vs works/_greek/trials/1_baseline: win 8 · tie 10 · loss 6 (win rate 33%, loss rate 25%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs vs works/_greek/trials/1_baseline: win 2 · tie 4 · loss 2 (win rate 25%, loss rate 25%; sign test p = 1.000 — not significant)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
