# Evaluation

Sample: 8 chunks evaluated of 8.

## Review outcome

- unreviewed: 8
- open_issues_by_agreement: {}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 0 · tie 0 · loss 0 (win rate 0%, loss rate 0%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 0 · tie 8 · loss 0 (win rate 0%, loss rate 0%; sign test p = 1.000 — not significant)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
