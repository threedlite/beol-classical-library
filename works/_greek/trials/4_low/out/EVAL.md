# Evaluation

Sample: 8 chunks evaluated of 8.

## Review outcome

- unreviewed: 8
- open_issues_by_agreement: {}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs vs works/_greek/trials/3_predict8192: win 1 · tie 4 · loss 19 (win rate 4%, loss rate 79%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs vs works/_greek/trials/3_predict8192: win 0 · tie 1 · loss 7 (win rate 0%, loss rate 88%; sign test p = 0.016)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
