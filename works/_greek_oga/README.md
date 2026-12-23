# The OGA set: translations sourced from Opera Graeca Adnotata's texts

Running since 2026-12-09 17:50 (the user's order of that day: the OGA set before the rest of the
scholia): the low pass over the whole catalogue first (`sample_order: "after_passes"`), then the
queue stops by itself (`stop_after: ["pass:low"]`) for the one-stage title redo of the finished batches,
a confirming run of the PDF set and the review archive for the academics (`python3 scripts/deliver.py
--config works/_greek_oga/queue.json --effort low --pdf-dir ~/data-sources/scaife-local/sv-data/pdf/oga-low`:
every finished work's TEI files and PDFs in one zip under `~/deliveries/`, with manifest, README and an
`index.html` listing every work with author, title, edition, words, pages, date and quality and linking its
files by relative path, so the unzipped folder opens offline from the index, and a `contents.html` with the same
rows grouped by the catalogue's kind of text (prose, commentaries, lexica and collections in entries, verse,
drama); the user's orders of 2026-12-13, 2026-12-17 and 2026-12-20). Then the coverage pass (the user's decision of 2026-12-14: a complete OGA
set at low, every work aligned to the treebank sentences, as a convenience for the student), under way
since 2026-12-19 13:21 after the gap pass ended that morning at 10:40: with the
queue stopped, the catalogue was rebuilt with `python3 catalog.py --with-english --perseus
~/data-sources/oga-corpora/canonical-greekLit --first1k ~/data-sources/oga-corpora/First1KGreek --pta
~/data-sources/oga-corpora/pta_data --out works/_greek_oga/candidates.tsv`, which keeps every row and
its state and adds the Greek works the gap rule left out because the set holds an English translation
of them (wave 8, batches `<tg>-english`, `free_english` saying where the English is; a dry run on
2026-12-16: 753 works with English of 2,016, 7,076,935 words scheduled in 71 batches, about 66 h at the measured low
pace of 108,000 words an hour, about three days; the existing English is never read, the kit's rules on inputs are unchanged), and the queue was
started again with the same `stop_after`, so it stops once more when wave 8 is done; it first ran the
title redo of the 215 batches finished before the title vote (`requeue --redo --stage title`; ended
2026-12-20 01:51), and ran wave 8 from 01:53 to 2026-12-22 14:36 (609 rows in 52 batches, 6.39 M words); started again at 14:54
for the medium and high checks, with the hand-back to the Perseus queue armed;
the confirming PDF run of the redo's complete list and the review archive of the low level followed the redo
(`~/deliveries/oga-low-2026-12-20.zip`, remade 07:24 after the second, smaller title redo under the Latin-run rule
of 2026-12-20: 1,087 works, 1,067 MB; remade again on 2026-12-21 09:32 after the viewer's pairing fixes for eight books served blank
and the New Testament and Appian redos: `~/deliveries/oga-low-2026-12-21.zip`, 1,364 books, 1,203 MB); the complete set's
confirming run and archive followed wave 8's end: `~/deliveries/oga-low-2026-12-22.zip` (2026-12-22 16:34, 1,695 books,
134 volume parts, 1,691 of the catalogue's 2,008 works: 90 are the same work translated under another repository's
copy, 51 are quarantined by the input checks, 176 fragment collections are deferred). On the evening of 2026-12-22 the user paused the GPU queues until further notice (a STOP file here ends this queue after the high check in hand; nothing restarts it or the Perseus queue, and the armed hand-over acts only after a restart), and every PDF was re-rendered to the half-inch margin rule (scaife-local printrules.MARGIN_MIN_IN, measured on every file) through the pipeline's backlog launcher in four runs (half-inch margins, then equal margins with the paced spreads and two pairing rules), until the set passed scaife-local's check-pdf-set.py whole and its blank-page check was run, and the review archive was remade from the result. Its medium and high checks
(one work each) run after that, and the Perseus queue then resumes the Homer scholia (GREEK_PLAN.md
4.10, decision D32). Quarantined works (Latin share, licence) and the deferred fragment groups stay
out of both passes. This directory is the queue configuration, catalogue and logs of the kit's second
repo set. Its sources are the 2024 snapshot of canonical-greekLit, First1KGreek and pta_data that
Opera Graeca Adnotata (v0.2.0, CC BY-SA 4.0) tokenised, sentence-segmented and parsed, as
`~/data-sources/oga-corpora/<corpus>/data` (built once by scaife-local's
`scripts/build-oga-corpora.py` from OGA's `original_Greek_files.zip`; not git clones, so the
catalogue's per-file digests are the pin). The purpose is the treebank: OGA's sentence division
refers to exactly these texts, so translations made from them align to it sentence by sentence
(docs/SENTENCE_PLAN.md). Translations the kit made from the live clones are not part of this set.

- `queue.json`: `repos` on the set's three directories, `works_dir` `works_oga`, `catalog` and
  `queue_md` here, no clone pins, no deadline; `passes: ["low"]` over the catalogue, and first
  (`sample_order: "first"`) two checks at the other levels: `tlg2003-misopogon` at medium and
  `tlg0081-decomp` at high. `viewer.index` is `scaife-viewer-oga`: the viewer refresh runs when
  scaife-local serves this set (`SCAIFE_CORPORA=oga`, as it does for the whole pass) and is
  recorded as pending otherwise, the edition remembered in `viewer_pending.json` here and refreshed
  with the next refresh that runs. `viewer.pdf_out` is `/sv-data/pdf/oga-{effort}`: after each
  refresh the viewer collects the facing-page PDF of every edition this queue exported (QUEUE.md's
  rows) with the level's label into that directory (`~/data-sources/scaife-local/sv-data/pdf/oga-low/`
  on the host for the low pass: the set handed to the academics, GREEK_PLAN.md 4.10), keeping what
  is already up to date and holding nothing else. The list it passes is written to `exported_urns.txt`
  here at every refresh; a build beside the queue in a side container passes that same file (scaife-local
  README "PDF export"), never a list made by hand, since the folder becomes exactly the set given. The step holds the queue while it builds (the GPU
  waits), so it runs with `viewer.pdf_budget` (180 s: `build_pdfs --budget`): a translation without a
  book is built first, a stale book after, and what the budget leaves is deferred: the refresh then
  launches the backlog build beside the queue (`viewer.pdf_backlog`: the scaife-local
  `scripts/pdf-backlog.sh` launcher, four side containers on the viewer's volume fed this queue's
  `exported_urns.txt`; a launch while they run adds nothing). The books are made to Amazon KDP's
  paperback rules and to the half-inch margin every print-on-demand service accepts (5.5 × 8.5 in, no
  ink nearer the trim than 0.5 in on any side, measured on every file, a cover beside each printable
  file, volumes for a book over 828 pages: the viewer's PDF-EXPORT-PLAN.md §4.1).
  Exports land in the set (`kit.py export --into <set directory>`).
- `WORKS_WITHOUT_ENGLISH.md`: the catalogue's works as a readable list by author, with each work's
  URN, corpus, word count and queue state (`python3 scripts/works_without_english.py`, rerun after a
  catalogue rebuild). Its criterion is the catalogue's, no English translation in the three corpora;
  whether a work was translated elsewhere is not known to the project, and the file says so.
- Editions whose CTS declaration stops above their text (numbered divisions nested under the declared
  leaves; 21 of 1,285 on 2026-12-13) are cited by the kit's extended scheme (`sources.cts_patterns`);
  `python3 scripts/undeclared_levels.py works/_greek_oga/candidates.tsv` lists them with batch and export
  state. A batch exported before the rule is brought up to date with `runqueue.py requeue --redo`: the
  re-fetch cites the work finer, and only its chunks are translated again (renumbered chunks keep their files).
- `candidates.tsv`: `catalog.py` over the set (rebuilt 2026-12-12: the `alternatives` column holds the shorter
  alternative editions of 45 works, which the queue falls back on when the chosen file fails its input
  checks; the word counts follow the reader's table-of-contents rule, under which a Greek index standing
  before the text is the work's own and is read, two works gained words): 1,285 works, 26,613,970 Greek words. The
  queue picks 1,074 of them (24,716,944 words): 68 rows are quarantined by the catalogue's own checks
  (Latin share) and 173 rows (1,234,730 words; fragments and the deferred text groups, `wave`
  `deferred`) have no wave and are never picked. Against the clones' catalogue: 6 of its scheduled
  works are not in the snapshot (five editions added to the clones after 2024, and the Anthologia
  Graeca, whose Greek files OGA's snapshot does not hold, only their tracking files), and 26 works are
  scheduled here only because Perseus has translated them since 2024 (the snapshot has no English
  for them).
- Checked before the start (2026-12-09, `python3 scripts/preflight.py --config
  works/_greek_oga/queue.json`: 320 pending batches, 1,079 editions, no model): every scheduled work
  fetches through the adapter; the 679 works whose edition file is byte-identical to the clone's give
  identical units and check results, and of the 407 whose text differs since 2024 none fails a check
  the clone's text passes; no edition owes a passage the units lack and no reference is unresolved by
  its scheme, so no export refusal waits in the set. The exporter's catalogue-entry merge was tried in
  memory on all 1,112 work `__cts__.xml` files (1,111 with the `ti:` prefix, one with `cts:`), each
  result well-formed and idempotent; every edition file is a hard link into the snapshot, which the
  exporter never opens for writing (it writes the kit's own files and the copied `__cts__.xml`). The
  input checks quarantine works at run time for Latin share, digit runs, apparatus abbreviations or
  manuscript sigla (the reasons are on the rows and in QUEUE.md; seven works so far, and a second edition
  file of one more). The Greek-word minimum holds an edition back only when its count falls short of the
  catalogue's for the work: a work the catalogue counts as short too (an epitaph, an epigram) is its true
  size and runs as one passage.
- `queue_continuous.log`, `queue_run.log`, `QUEUE.md`, `SAMPLES.md`, `sample_state.json`,
  `viewer_pending.json`: written by the queue as it runs; `STOP` here ends it between batches.

Start or restart by hand (one queue on the GPU at a time):

    setsid nohup bash scripts/queue_continuous.sh works/_greek_oga/queue.json >> works/_greek_oga/queue_continuous.log 2>&1 &

Every other command takes `--config works/_greek_oga/queue.json` (`estimate`, `reexport`, `audit`,
`requeue`).
