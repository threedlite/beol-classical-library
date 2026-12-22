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

- vs vs works/_greek/pilot_tlg0562_medium: win 73 · tie 98 · loss 21 (win rate 38%, loss rate 11%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs vs works/_greek/pilot_tlg0562_medium: win 34 · tie 24 · loss 6 (win rate 53%, loss rate 9%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
