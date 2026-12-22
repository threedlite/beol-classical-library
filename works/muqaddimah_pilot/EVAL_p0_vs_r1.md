# Evaluation

Sample: 40 chunks evaluated of 40.

## Review outcome

- passed: 37
- first_review_pass: 10
- mech_hard: 0
- dismissed_issues: 33
- flagged: 3
- open_issues_by_agreement: {2: 3}

## Blind pairwise judging (final text vs rival; all reviewer models, both orders)

A win/loss counts only when a judge picks the same text in both orders.

- vs vs /home/claude/bench/snapshots/muqaddimah_r1: win 25 · tie 67 · loss 28 (win rate 21%, loss rate 23%)

## Per-chunk consensus (sum of all judges' verdicts per chunk)

A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.

- vs vs /home/claude/bench/snapshots/muqaddimah_r1: win 14 · tie 9 · loss 17 (win rate 35%, loss rate 42%; sign test p = 0.720 — not significant)

p is the chance of a split at least this lopsided if both texts were equally good (two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; otherwise the sample cannot tell the two apart — use a larger --sample.
