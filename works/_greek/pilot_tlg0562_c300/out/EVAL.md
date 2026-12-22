# Evaluation

Sample: 64 chunks evaluated of 64. Pairwise comparison on 93 citation blocks of about 300 words (16551 source words), the same blocks in both works (--align ref).

## Review outcome

- passed: 55
- first_review_pass: 0
- mech_hard: 0
- dismissed_issues: 77
- flagged: 9
- open_issues_by_agreement: {3: 1, 2: 9}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs vs works/_greek/pilot_tlg0562: win 67 · tie 148 · loss 64 (win rate 24%, loss rate 23%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs vs works/_greek/pilot_tlg0562: win 34 · tie 28 · loss 31 (win rate 37%, loss rate 33%; sign test p = 0.804 — not significant)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
