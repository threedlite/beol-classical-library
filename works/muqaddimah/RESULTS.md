# Results: Muqaddimah reference run

Whole book: 1,068 chunks, 245,252 source words, kit 1.3.0, model digests as in
`work/manifest.jsonl`. The published text is the third full pass of the kit over this
work; the two earlier passes are its rivals in the A/B table below.

Output: `out/muqaddimah_en.md` (378,339 words), `out/QUALITY_REPORT.md`, `out/EVAL.md`.

## Review outcome of the final text (whole book)

| measure | value |
|---|---|
| chunks with no open issue at any agreement level and clean mechanical checks | 747 of 1,068 (69.9%) |
| chunks still flagged | 321 |
| of which marked uncertain in the book (an issue agreed by 2+ reviewers, or a failing check) | 75 |
| open issues raised or confirmed by all 3 reviewers | 13 |
| open issues raised or confirmed by 2 reviewers | 90 |
| open single-reviewer issues (not rejected by every other reviewer) | 598 |
| single-reviewer issues dismissed by both other reviewers | 438 |
| chunks failing a hard mechanical check | 10 (11 checks) |
| chunks passing at the first review, before any revision | 215 |

Where the final text comes from: review and revision settled 215 chunks in round 0, 161
in round 1 and 692 in round 2; the fluency pass then changed 679 chunks (375 proposed
rewrites were reverted as less faithful); targeted repair accepted 310 edits over 8 rounds
(179, 63, 22, 13, 10, 10, 8, 5), rejecting 568 by cross-review, and ended at the
`repair_rounds` cap with the last round still accepting edits. Terminology conformance
applied 5 forced renderings and the guards rejected 46. Name spelling unified 327 of 344
variant groups (25 from the glossary), judged 16 to be different names and left 1 undecided;
366 spellings were replaced.

## Final text vs each single-model draft (64 chunks sampled across the book)

Blind, order-swapped judging by all three models; a chunk counts as a win or loss by the
balance of judges.

| final vs | win | tie | loss | sign test p |
|---|---|---|---|---|
| draft A (gemma4:31b) | 52 | 8 | 4 | < 0.001 |
| draft B (muse-glimmer) | 61 | 3 | 0 | < 0.001 |
| draft C (granite4.1:30b) | 56 | 5 | 3 | < 0.001 |

On this sample 51 of 64 chunks pass review, none fails a hard mechanical check, and one
open issue has 3/3 agreement. Draft A, the synthesis model's own draft, is preferred on 4
chunks (6%).

## Final text vs the two earlier passes (200 chunks sampled, same judging)

| final vs | win | tie | loss | sign test p |
|---|---|---|---|---|
| first pass (kit 1.1, `~/bench/snapshots/muqaddimah_r1`) | 81 | 57 | 62 | 0.13 (not significant) |
| second pass (kit 1.2.0, `~/bench/snapshots/muqaddimah_r2`) | 79 | 89 | 32 | < 0.001 |

The second pass had forced late glossary changes into chunks that had already passed
review and lost to the first pass; kit 1.3.0 removed that pass and made glossary feedback
advisory (METHOD §4). The third pass beats the second clearly and is level with the first
on the sample, while its whole-book review outcome is better than the first pass's on the
comparable measures: open 3/3 issues 37 → 13, open 2/3 issues 188 → 90, loss to draft A
12.5% → 6%. (Pass rates are not comparable across passes: since 1.2.0 a single-reviewer
issue stays open unless every other reviewer rejects it, which is why 321 chunks are
flagged but only 75 are marked in the book.)

## Where the remaining problems are

- **Colloquial strophic poetry** (the *zajal* and *muwashshaḥ* specimens at the end of the
  book, unit U042) holds 8 of the 13 issues all three reviewers agree on and 45 of the 90
  with two. The models' knowledge of Andalusian and Maghribi colloquial Arabic is thin,
  and repair edits there are usually rejected by the cross-review.
- **Letter-magic and cipher passages** (U041: 20 two-reviewer issues, 5 of the 11 failing
  checks) and **ḥadīth and dynastic material** (U040: 14 two-reviewer issues) account for
  most of the rest; U039 has 2 agreed issues and 3 failing checks.
- **Hard mechanical failures (10 chunks):** places where the repair model proposed no edit
  or every edit was rejected; `QUALITY_REPORT.md` prints the failing check under each.

`out/QUALITY_REPORT.md` lists every open issue by chunk, most-agreed first: the places a
human reader should check first.

## Time (reference hardware, three concurrent requests)

Stages of the third pass that ran on this version: fluency pass 8.5 GPU h, targeted repair
8 rounds 8.2 h (the same stage took 16.2 h with one request at a time), name spelling 0.2 h,
the three evaluations 2.6 h. Drafts, synthesis, review and revision came from the earlier
passes at one request at a time; the whole book cost about 62 GPU hours end to end
(3,950 source words per hour). `docs/REPRODUCING.md` has the per-stage budget.
