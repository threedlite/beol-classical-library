# Evaluation

`kit.py eval --work DIR [--sample N | --limit N] [--against DIR2]` writes
`out/EVAL.md` and `out/eval.json`. It needs no reference translation, so it works on any
new work, and it uses only the local models.

## What is measured

**1. Review outcome** of the final text of each chunk, from that text's own latest review:
the cross-review of the accepted repair or polish if there is one, otherwise the last
review round.

| metric | meaning |
|---|---|
| `passed` | no open issue and the mechanical checks are clean. An issue is open unless it was raised by one reviewer and rejected by every other on verification |
| `flagged` | still flagged in the final text |
| `first_review_pass` | passed at the first review, before any revision |
| `mech_hard` | chunks whose final text still fails a hard mechanical check |
| `open_issues_by_agreement` | open issues by how many reviewers raised or confirmed them |
| `dismissed_issues` | single-reviewer issues every other reviewer rejected |

An open 1/3 issue was not rejected by every other reviewer, or was never verified. Issues
at 2/3 or 3/3 are the ones to look at first.

**2. Blind pairwise judging.** For each chunk, every reviewer model compares the final text
(as it stands in the book, name spellings applied) with a rival, seeing only the source and
two unlabeled translations. It answers A, B or
TIE: fidelity first, then clarity.

- Every pair is judged **in both orders**. A win or loss counts only if the judge
  picks the same text both times; anything else is a tie. This removes position bias,
  a known weakness of model judges.
- Default rivals: **each single draft.** If the final text does not clearly beat the drafts,
  the synthesis, review and revision machinery is not earning its cost.
- `--against DIR2` compares with the final text of another run on the same chunk IDs: a
  different configuration, model set or method version. This is how changes to the
  method are A/B-tested.
- `--against DIR2 --align ref` compares two runs of a cited work that were chunked
  differently (a chunk-size trial), where no chunk IDs match. The cited passages of the
  sampled chunks are grouped, in citation order, into blocks of about `chunk.target_words`
  source words: a block closes when full, at a chapter boundary (the citation without its last
  component) once it holds half the target, and always at a book boundary; both
  works' passages come from their `out/<name>.cts.json`, so both must be assembled. The
  judges see the same blocks for both works; blocks either work lacks are skipped;
  judgments cache under `work/R<first ref>/`. The review statistics stay per chunk.

**3. Per-chunk consensus and significance.** For each chunk, the order-consistent verdicts of
all judges are summed. A chunk is a win or loss only if the balance says so; judges who
disagree make it a tie. The win/loss split gets a **two-sided exact sign test** (ties
excluded). p < 0.05 means the difference is unlikely to be noise. Otherwise the sample
cannot tell the two texts apart.

Read the p-value before concluding anything. A 7–13 split on 32 chunks looks like a
clear regression, but p = 0.26. Every rerun regenerates every text, so small samples carry
a lot of noise. Detecting small differences between method versions takes larger samples
(`--sample 16` or more), or an A/B against a snapshot of the same work, which judges only
the chunks that differ.

## How to use it

```bash
python3 kit.py all  --work works/X --sample 8      # pilot on 32 chunks across the work
python3 kit.py eval --work works/X --sample 8
```

Pass `--sample` with the same N to every command, so all of them select the same
chunks. Judgments are cached per chunk (`work/<chunk>/judge_*.json`) together with a hash
of the two texts judged. Re-running `eval` therefore judges only pairs that are new or
whose text has changed (after `repair`, for example). Identical texts count as a tie
without asking the judges, so `--against` a snapshot of the same work, without `--sample`,
judges exactly the chunks that differ.

## Quality bar used for the reference example

Treat these as a starting point, not a standard:

- Final text vs each draft: **win rate well above loss rate**, and loss rate ≤ 10%.
- Passed after revision: **≥ 70%** of chunks; open issues at 3/3 agreement: **none**.
- No chunk with a hard mechanical failure in the final text.

If a pilot misses the bar, change the **method** (prompts, stages, thresholds, model
roles) and A/B-test the change with `--against`. Never hand-edit the output: the kit has
to produce quality on its own.

## Limits

- **Some models are weak judges.** If a judge's verdict usually flips when the order is
  swapped, the protocol turns its verdicts into ties. granite4.1 behaves this way, so the
  consensus rests mostly on the other two judges.
- **The pass rule is strict.** Every review surfaces some new single-reviewer objections.
  Verification dismisses those the other reviewers reject, but an objection one other
  reviewer half-accepts keeps the chunk flagged. The pass rate therefore understates
  quality somewhat. Issues at 2/3 or 3/3 are the better signal.

The judges are the same models that translate. They share blind spots, and they may
prefer text that resembles their own style. The order-swapped protocol removes position
bias, not self-preference. A human expert reading a sample remains the strongest check,
when one is available. The quality report lists exactly where to look first.
