# Evaluation

Sample: 10 chunks evaluated of 10. Pairwise comparison on 11 citation blocks of about 300 words (2601 source words), the same blocks in both works (--align ref).

## Review outcome

- flagged: 3
- first_review_pass: 0
- mech_hard: 0
- dismissed_issues: 16
- passed: 7
- open_issues_by_agreement: {2: 5}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs vs works/_greek/trials/6_chunk200: win 12 · tie 16 · loss 5 (win rate 36%, loss rate 15%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs vs works/_greek/trials/6_chunk200: win 6 · tie 3 · loss 2 (win rate 55%, loss rate 18%; sign test p = 0.289 — not significant)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
