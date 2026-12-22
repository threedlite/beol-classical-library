# Evaluation

Sample: 64 chunks evaluated of 64.

## Review outcome

- unreviewed: 64
- open_issues_by_agreement: {}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs vs works/_greek/pilot_tlg0562: win 17 · tie 83 · loss 92 (win rate 9%, loss rate 48%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs vs works/_greek/pilot_tlg0562: win 5 · tie 12 · loss 47 (win rate 8%, loss rate 73%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
