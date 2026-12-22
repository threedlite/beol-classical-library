# Evaluation

Sample: 32 chunks evaluated of 32.

## Review outcome

- flagged: 32
- first_review_pass: 0
- mech_hard: 1
- dismissed_issues: 0
- open_issues_by_agreement: {3: 4, 2: 24, 1: 152}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs a: win 54 · tie 41 · loss 1 (win rate 56%, loss rate 1%)
- vs b: win 47 · tie 42 · loss 7 (win rate 49%, loss rate 7%)
- vs c: win 58 · tie 37 · loss 1 (win rate 60%, loss rate 1%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs a: win 30 · tie 2 · loss 0 (win rate 94%, loss rate 0%; sign test p = 0.000)
- vs b: win 25 · tie 7 · loss 0 (win rate 78%, loss rate 0%; sign test p = 0.000)
- vs c: win 31 · tie 1 · loss 0 (win rate 97%, loss rate 0%; sign test p = 0.000)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
