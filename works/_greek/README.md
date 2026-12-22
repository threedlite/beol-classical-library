# Greek catalogue

`candidates.tsv` is written by `python3 catalog.py --pta ~/data-sources/pta_data` from the three local
clones (`~/data-sources/canonical-greekLit`, `~/data-sources/First1KGreek`, and the Patristic Text
Archive `~/data-sources/pta_data`, repo `pta`, read only when `--pta` names it; GREEK_PLAN.md section 10);
re-run it after the user pulls a clone. Rules and reconciliation: GREEK_PLAN.md section 2; order: section 3.

Columns: `urn` (CTS work), `repo`, `textgroup`, `author`, `title`, `language`, `genre` (prose,
verse, drama, commentary, entries, fragments), `greek_words` (Greek-script tokens of the file
that will be translated, notes and apparatus excluded), `latin_words`, `files`
(`name:words:sha12`, `;`-separated when volumes are joined), `edition` (from the TEI
`sourceDesc`), `edition_year`, `rights` (`review` for editions after 1929, D6), `licence` (the source
file's `availability/licence`; a non-commercial or no-derivatives one quarantines the row for the user's review), `withheld_english`
(Perseus holds an English it cannot publish), `depends_on` (base text of a commentary, from the
title), `overlap` (volumes / volumes by reference / alternatives / review, rule 3; "also in" for works in both repos),
`textparts`, `cite_depth`, `levels` (citation scheme), `n_<element>` counts, `tier`, `wave`,
`batch` (one kit work; a textgroup under 400k words, else `<textgroup>_<nn>`), `rank` (order
inside the wave: smallest batch first), `free_english` (filled by hand: a public-domain English
exists elsewhere), `status` (empty = pending, `trial`, `done`, `quarantine`, `stale`), `reason` (why a row is quarantined; for a finished row, the batch's note and, when the work ran without an edition file that failed the input checks, which file and why),
`effort` (the level the batch was finished at: low, medium, high; METHOD 13) and `hours` (its
wall-clock hours), the last two written by the queue.

The queue (GREEK_PLAN.md 4.11) reads `wave`, `rank`, `status` and `effort`; editing them
reorders or pauses it. A finished batch is pending again for any pass above its level. Nothing here is a translation input: the file lists what to translate, not how.

`queue.json` is the queue's config (written with defaults on first use; `mode`, `effort` and
`passes`, planning paces per level, repo paths, pins, `models` for every generated work when a pass is to run
with other models than the kit's defaults, export and viewer settings, gate
thresholds; the runbook is docs/REPRODUCING_GREEK.md), `QUEUE.md` its log (one line per finished or quarantined batch, preflight warnings
between), `ESTIMATES.md` the time estimates (`kit.py queue estimate`; rewritten after every
batch: hours per batch at every level, pending hours per pass in queue order, totals per wave),
`queue.lock` the running queue's pid.

`trials/` holds the slice trials of GREEK_PLAN.md 6.2, one kit work each, and `TRIALS.md`
their ledger. Trial output is development-mode `trial` output and is never exported into
the clones except as a dry run.

The pilot and trial directories hold their results only (work.json, units, chunks, glossary, out/,
export/, ledgers, work/manifest.jsonl). Their per-chunk intermediates (drafts, reviews, judge files,
logs, STATUS.txt) are archived outside the repository at `~/bench/archive/translate_kit/works/_greek/`
under the same relative paths, for re-judging or auditing a chunk; nothing in the kit reads them.

The queue's passes (2026-12-22, GREEK_PLAN.md D33): the low pass over the whole catalogue is done (1,042 works, 24.1 M
words); the sampled medium and high passes run first (`sample_order` "first": the Homer scholia and the rest of
the sample list, 46 runs, about 32 days), then the high pass over canonical-greekLit alone (`pass_repos`
{"high": ["perseus"]}: 46 batches, 3.04 M words, about 53 days), skipping a work a sample run has already finished
at high. First1KGreek and the PTA have no high pass configured.
