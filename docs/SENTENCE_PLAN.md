# Plan: sentence-by-sentence translation of the whole catalogue on OGA's sentence divisions

Status: a plan, not built. Nothing here runs and nothing is scheduled; the queue keeps translating
as it does today until the user takes the decisions in section 7. Figures are measured on the local
copies on 2026-12-08 with the source named; where something is not measured it says so.

**What is asked.** Use the sentence segmentation of *Opera Graeca Adnotata* (OGA, Celano 2024,
v0.2.0, CC BY-SA 4.0) as the division of every Greek text in the catalogue into sentences, and
have the kit produce, for all of it, a translation in which every Greek sentence has its own
English rendering, so that the two can be read and served sentence by sentence ("line by line").
Verse is already translated and exported line by line (one `l[@n]` per Greek line, GREEK_PLAN 4.6);
this plan adds the same for prose, with the sentence as the line, and keeps the verse line where
an OGA sentence spans several lines.

**Shape of the answer.** The kit already carries a *passage* boundary through every stage as a
citation marker (`⟦3.12.4⟧`, GREEK_PLAN 4.3): the chunker writes it, the prompts say to copy it,
hard checks and deterministic repairs keep it, assembly splits the final text at it, the exporter
turns it into the TEI structure and the viewer aligns the two texts at it. A sentence boundary is
the same thing one level down. The plan therefore (1) reads OGA's sentence ends onto the kit's own
text of each work by token alignment, (2) writes a *sentence marker* into the chunk text at each
sentence start, carried by the same machinery as the citation marker, (3) exports each sentence as
a `seg` inside its passage, with a reference to the Greek tokens it renders, and (4) for the
translations already finished, places the sentence boundaries into the existing English by a
deterministic in-passage alignment checked by the models where it is uncertain, so that nothing
already translated is thrown away and every work is covered on the first pass. All of it is a
process change with tests; no text of any work enters code or tests (invented text only).

## 1. What exists today

### 1.1 Opera Graeca Adnotata

- **Release and local copy.** `~/data-sources/oga/opera_graeca_adnotata_v0.2.0.zip` (8.6 GB, the
  whole Zenodo release, DOI 10.5281/zenodo.14206061) and `~/data-sources/oga/conllu.zip` (504 MB,
  the `workspace/conllu` part: 1,999 files, 2.75 GB unpacked). Only 35 of the 1,999 CoNLL-U files
  are unpacked today (`conllu/conllu/`, 123 MB, the treebank probes' sample). Downloads are read with
  `python3 -I` and kept in their own directory (the standing rule).
- **What a file is.** `<edition stem>.tok01_sentence-seg01_annotated_lemma.conllu`, e.g.
  `tlg0060.tlg001.perseus-grc4.tok01_…`: the edition's whole text as tokens, one sentence per
  blank-line-separated block, columns ID FORM LEMMA UPOS XPOS(AGDT postag) FEATS HEAD DEPREL DEPS
  MISC, the MISC column holding OGA's token id (`t_17`, or `e_1` for an inserted elliptical node
  whose form is a placeholder). There is **no `# sent_id`, no `# text` line and no CTS reference in
  the CoNLL-U**: the passage of each token is a separate standoff layer (`<stem>.tok01_cts01.xml`,
  token id → passage reference such as `1_1`) inside `workspace/oga/oga.zip` (3.2 GB, PAULA XML in
  five directories; `annotation_example/` shows one work unpacked: base text, `tok01` character
  offsets, `cts01`, lemma, postag, dependencies, IPA). The base text OGA tokenised is the TEI of
  our three corpora after OGA's own normalisation (`workspace/merge.zip`, 4,387 files), so the
  printed passage numbers of First1K editions are tokens in OGA ("1 ." opens the example work as a
  two-token sentence) and `del`-text is kept where the kit drops it.
- **Coverage of the kit's catalogue** (`works/_greek/candidates.tsv`, 1,267 works, 26,353,574
  Greek words, matched by the edition file names in its `files` column against the 1,999 stems):

  | | works | Greek words | share of words |
  |---|---|---|---|
  | same edition in OGA | 1,219 (first1k 950, perseus 158, pta 111) | 25,076,223 | 95.2 % |
  | same work, another edition version in OGA (perseus-grc4 vs grc3, 1st1K-grc2 vs grc1, …) | 31 | 630,493 | 2.4 % |
  | not in OGA | 17 (pta 12, perseus 2, first1k 3) | 646,858 | 2.5 % |

  OGA's own editions: 932 `1st1K-grc`, 741 `perseus-grc`, 182 `pta-grc`, 141 `opp-grc`, 3 others.
  The edition files are pinned by digest in the catalogue (`files` = name:words:sha12); the
  release OGA tokenised is of 2024, ours of 2026, so even a "same edition" text can differ in
  places. That is why the plan aligns tokens rather than trusting positions. OGA's release also
  holds that 2024 snapshot of the three corpora as TEI (`original_Greek_files.zip`, unpacked at
  `~/data-sources/oga/original_Greek_files/`), and the viewer can serve it in place of the live
  clones (`SCAIFE_CORPORA=oga`, scaife-local README "Corpus sets"). The kit has that snapshot as its
  own repo set, `~/data-sources/oga-corpora`, with a queue configuration of its own
  (`works/_greek_oga/queue.json`, GREEK_PLAN 4.10): a run sourced from it matches OGA's tokens
  exactly, which is the user's intent for future works (2026-12-08; D30).
- **Sentence convention, measured.** OGA ends a sentence at the full stop, the Greek question mark
  and the *ano teleia*: in the Diodorus file (184,098 word tokens, 8,462 sentences) 6,592 sentences
  end at `.`, 1,806 at `·`, 63 at `;`. The kit's `langs.Greek.sent_end` splits only after `. ; ! ?`
  (`·` is a clause end for the chunker's clause cut, not a sentence end). On book 11 of Diodorus as
  the kit holds it (23,282 words in 524 cited passages) the kit's regex gives 817 sentences, the
  regex with `·` added 1,026, and OGA's rate on the whole work is 46.0 sentences per 1,000 words
  (1,070 for the book): OGA's division is close to "the kit's regex plus the ano teleia", with
  OGA's tokeniser deciding the hard cases (abbreviations, numbers, elision, crasis: its
  `tokenize/` and `elision/` lists). The plan takes OGA's division as given, as asked, and uses
  the regex with `·` only as the fallback where OGA is missing.
- **Sentence lengths** over the 35 unpacked files (95,183 sentences, 1,571,093 word tokens):
  median 14 words, 90th percentile 32, 99th 62, longest 173; 1,027 sentences over 60 words, 86
  over 100; 6,335 (6.7 %) of three words or fewer, many of them printed section numbers and
  headings OGA tokenised as sentences. A sentence always fits a chunk (chunk `max_words` 360).
- **Verse.** Theocritus' epigrams: 265 cited lines in the kit, 136 OGA sentences; an OGA sentence
  spans lines routinely, so for verse the line stays the unit and the sentence is metadata.
- **Quality of the division** is not measured here (OGA's paper reports tokenisation and parsing
  figures, not segmentation accuracy); section 6 phase 1 measures it on the sample works by
  reading a sample of boundaries, as the kit measures everything else.

### 1.2 The kit

- **Chunks** (`kit.build_chunks`, METHOD §2): the cts adapter yields units of blocks `(kind, text,
  ref)` (`p` prose, `v` verse line or speech, `h` heading); the chunker groups whole blocks to about
  250 words (`chunk.target_words`), cuts a block longer than `max_words` at `sent_end` and then at
  a clause boundary, and when `cite_marks` is set writes `⟦ref⟧` at each passage start and records
  the chunk's `refs`. Over-long passages continue as `⟦ref+⟧`.
- **Markers through the stages:** the prompt rule ("copy every marker exactly where the passage
  begins"), `cites_ok` and the passage checks, the deterministic repairs `restore_marks`,
  `realign_line_marks` (verse: relabel by line position), `heading_after_marks`, `force_marks`
  (fold a lost run into a range so no passage disappears), `drop_foreign_marks`; assembly
  (`add_passages`) splits the final text at the markers into the passages of `out/<name>.cts.json`
  (`ref`, `text`, `kind`, `notes`), each uncertainty item placed under the passage holding the
  phrase the reviewers quoted (`place_uncertainty`).
- **Export** (`export.py`): the passages become the edition's `div[@type='textpart']` tree; a
  passage's paragraphs are `p`, verse `lg/l`, notes `note[@type='kit-uncertain']`;
  `validate` refuses a file whose references the edition does not resolve.
- **Viewer** (scaife-local): the reader shows two versions side by side aligned at the citation
  leaf; `sv_pdl/tei.xsl` already renders `seg` as `span.seg[value=@n]`; the PDF export packs
  spreads aligned at the deepest common citation level and sets the translation's notes as
  footnotes. The ATLAS package has a token-level `TextAlignment` importer (ducat-cex only, no
  reader widget in this build): not used by this plan.
- **Finished work:** 352 runs with a `cts.json` (322 low, 10 medium, the rest samples), all
  exported passage by passage; the queue runs the catalogue at low (`passes: ["low"]`) with
  medium/high on samples; planning paces 100,000 / 3,800 / 1,900 words per hour (low / medium /
  high, `works/_greek/queue.json`).

## 2. Design

### 2.1 Reading OGA's sentences onto the kit's text: `sentences.py`

A new module beside `sources.py`, run by the adapter step (`kit.py source`, or `sources.py cts`)
after `sources.py cts` has written `src/units.json`, and re-runnable alone
(`python3 sentences.py --work DIR`). Generic: it knows nothing about any work.

1. **Locate.** For each edition URN of the work (`src/units.json` sources), the OGA CoNLL-U file
   whose stem is the edition's (`tlg0060.tlg001.perseus-grc4`), else the file of the same work
   with another edition version (the 31 works), else nothing (the 17). The OGA root is a setting
   (`sentences.oga_dir`, default `~/data-sources/oga/conllu/conllu`); the files are read with the
   download rule (`-I`, own directory, never executed).
2. **Align tokens.** The kit's text of the work (every block of every unit, in order, tokenised
   with the profile's word regex plus punctuation) against OGA's token forms, both normalised as
   the treebank probe does (`scripts/probe_treebank_questions.align`: NFC, accents and breathings
   stripped, lower-cased, elision marks removed). The probe aligns whole streams with difflib;
   for a 200,000-token work the plan anchors first on exact 8-token shingles (as `catalog.py`
   already does for overlap) and runs difflib inside the windows between anchors, so the pass
   is linear in practice. Tokens OGA has and the kit lacks (printed section numbers, `del`
   text, apparatus the adapter cut) and the reverse (lacuna marks) stay unmatched; nothing is
   guessed.
3. **Place the ends.** Every OGA sentence end whose last word token is matched becomes a sentence
   boundary at that token's end in the kit's block; an end whose token is unmatched is dropped
   and the stretch up to the next matched end is split by the fallback regex (`sent_end` with
   the ano teleia added for this purpose). A boundary can never fall inside a word, can never
   split a verse line (a `v` block is one line; OGA sentence ids are recorded on it, nothing is
   inserted), and a "sentence" with no alphabetic token (a tokenised number or punctuation run)
   is merged into the following one by rule. A block ends a sentence whether OGA says so or not
   (a passage boundary is always a boundary; the kit's passages end on block ends already).
4. **Write** `src/sentences.json`: per block (`unit id`, block index, `ref`) the list of
   `[start, end, id]` character spans, `id` being `oga:<stem>#<sentence number>` for an OGA
   sentence and `kit:<n>` for a fallback split, plus the edition-level figures: OGA file used
   (name, size, sha), tokens aligned / total on both sides, sentence ends taken from OGA /
   from the fallback / merged. The figures go into the manifest and the TEI header (section 2.7).
5. **Threshold rule** (generic, from the measurement in phase 1): when fewer than a set share of
   a block's tokens align (another edition version, a text OGA normalised differently), the
   block takes the fallback entirely and is counted; the share is a setting, not a per-work
   decision.

### 2.2 The sentence marker through the pipeline

- **Marker.** A second marker pair in the work's settings, `sent_marks` (e.g. `⟨` `⟩`), distinct
  from `cite_marks` and the heading marker; numbered from 1 within each passage, so a sentence
  is identified by (passage ref, n): `⟦11.1.1⟧ ⟨1⟩ … ⟨2⟩ … ⟦11.1.2⟧ ⟨1⟩ …`. Short, so the models
  copy it reliably, and the pair is exactly the TEI the exporter writes (`div[@n]/p/seg[@n]`).
  A continuation chunk (`⟦ref+⟧`) continues the numbering of its passage. Verse blocks carry no
  sentence marker (the line is the line); drama speeches (a `p` block whose first line is the
  speaker) take markers inside the speech, after the label line.
- **Chunker.** `build_chunks` reads `src/sentences.json` and inserts the markers at the span
  starts when `sent_marks` is set; a block longer than `max_words` is now cut at OGA's sentence
  ends first (never inside a sentence) and at a clause boundary only when one sentence alone
  exceeds `max_words` (does not happen in the measured 35 files; counted if it does). The chunk
  record gains `sents`: per ref, the count and the ids.
- **Prompts.** The marker rule of every stage that produces or edits text (drafts, synthesis,
  revision, conform, polish, repair, names) gains one clause: each `⟨n⟩` begins the English of
  the Greek sentence that begins at `⟨n⟩`, in the same order, one marker each, nothing between
  a marker and the English of its sentence that belongs to another sentence. The fidelity rule
  already says "sentence by sentence in source order"; this makes it checkable. The prompts
  still allow an English sentence to be split in two inside its marker (a long Greek period
  rendered as two English sentences stays one segment), and forbid merging two Greek sentences
  into one English sentence (that is what "line by line" means; it is the one real constraint
  the product puts on style, and the trial in phase 2 measures its cost).
- **Checks** (`mechanical`, beside `cites_ok`): the set and order of sentence markers inside each
  passage equal the source's (`sents_ok`); every segment non-empty; a per-sentence length ratio
  outside the chunk's bounds (`ratio_bounds`) is an advisory issue listed for the reviewers,
  not a failure (a Greek sentence can legitimately be short in English). The glossary, script
  and heading checks ignore the markers as they ignore citation markers (`ignore_marks`).
- **Deterministic repairs**, the counterparts of the passage ones: a marker written as a label
  ("(2)", "**2**", "2.") is restored (`restore_marks`); a passage with the right count of
  markers in the wrong order is renumbered by position; a passage with fewer markers than its
  source keeps the English unsplit and its missing markers folded into the last kept one as a
  *range segment* (`seg[@n='3-5']`, as `force_marks` folds passages into a range), so no
  sentence disappears from the map and the file still exports; a passage with more markers than
  its source loses the foreign ones (`drop_foreign_marks`). Every repair is counted in the
  report.
- **Review and repair stages.** Reviewers see the markers in both texts and may quote a segment
  by its number; `place_uncertainty` places an item under the *sentence* (not only the passage)
  holding the quoted phrase, and the exporter writes the note after that `seg`. The targeted
  repair (`kit.py repair`) already edits by exact replacement; a replacement may not remove or
  move a marker (a hard check on the edit, like the citation one).
- **Assembly.** `add_passages` splits each passage's text at the sentence markers into
  `sentences: [{n, text, ids}]` in `cts.json` (the passage `text` stays as today, so every
  consumer of the current format keeps working); `ids` are the OGA sentence ids (or `kit:` ones).

### 2.3 Output

- **TEI.** Inside each passage, `<p><seg type="sentence" n="1" corresp="…">…</seg> <seg … n="2">
  …</seg></p>`; a paragraph break inside a passage closes and reopens `p` as today. `corresp`
  names what the segment renders: the OGA sentence id as a URI-shaped string
  (`oga:tlg0060.tlg001.perseus-grc4#2113`) and, when the Greek edition is served, a CTS
  subreference of the sentence's first and last word in the Greek passage
  (`urn:…:perseus-grc4:11.1.1@τάδε[1]-βίβλων[1]`, the CTS `@word[n]` form; written from the
  kit's own tokens, no text copied). A range segment is `n="3-5"`. A fallback split carries
  `source="kit"` so a reader can tell OGA's division from the regex's. The `__cts__.xml` entry
  and header are unchanged in form; the header gains the provenance paragraph of 2.7.
- **Verse** stays `l[@n]` per line; each `l` gains `corresp` to its OGA sentence id(s), so a
  reader or tool can group the lines of one sentence. Nothing in the English changes.
- **The Greek side (decision D27).** The reader aligns at the citation leaf because that is all
  the Greek edition has; a *sentence-segmented copy of the Greek edition* built by the kit
  (same CTS scheme, same text, `seg` at OGA's sentences, `kit-grc1` as a further version of the
  work under `~/data-sources/kit-texts`, which is an allowed export target; CC BY-SA inherited
  from the edition and from OGA) would let the viewer and the PDF align sentence to sentence
  with no change to the Perseus files. Without it, the English alone is segmented and the
  `corresp` subreferences carry the pairing. `make_source_edition` already builds editions for
  uncited sources; this is a variant of it.

### 2.4 The finished translations (352 runs, everything served today)

Nothing finished is re-run for this alone. A new assembly-time step, `kit.py sentences`
(part of `runqueue.py reexport`), places the sentence boundaries into the existing English of
each passage:

1. **Count match.** English sentence ends by the base profile's sentence regex (`langs.Lang.sent_end`); when a passage has
   exactly as many English sentences as Greek ones, the pairing is one to one.
2. **Length alignment** otherwise: Gale–Church alignment of the two sentence sequences inside the
   passage (1:1, 1:2, 2:1 moves, cost by character-length ratio with the work's own measured
   ratio as the prior), the passage boundary as the anchor on both ends. Deterministic, CPU,
   milliseconds a passage. A 2:1 move (two Greek sentences rendered as one English) becomes a
   range segment `n="3-4"`; a 1:2 stays one segment.
3. **Confidence and the models.** A passage whose alignment is not the trivial one, or whose
   best path is close in cost to the second best (a set margin), is *open*; open passages are
   put to the synthesis model with a short question (the Greek with markers, the English, "write
   the first three words of the English of each marked sentence"), answered in a few tokens,
   and its answer must name words present in the English, in order, else it is discarded; the
   two other models vote only where the answer and the aligner disagree. A passage no answer
   settles stays one segment (`n="1-k"`), counted as open, never guessed. Only the queue runs
   this (never a second kit process against ollama).
4. **Measurement.** The works that go through the marked pipeline (section 2.2, phase 2) give a
   gold for this aligner: the same passages re-aligned from their markerless text, boundary
   accuracy by sentence and by passage, reported in `works/_greek/SENTENCES.md`; the margin
   and the model step are tuned on that figure once, as settings. A medium or high run with
   markers replaces the aligned segmentation in place, as medium and high replace low today.

### 2.5 Viewer and PDF (scaife-local; separate work, planned here for the shape only)

- **Reader.** `seg` already renders as `span.seg[value=n]`; a few lines of CSS and reader script
  highlight the segment with the same `value` under the same passage in the other panel on
  hover or click, and a toggle sets the translation one segment per line ("line by line"). With
  D27 the Greek panel has segments too and the pairing is visible both ways.
- **PDF.** The packer aligns at the deepest common citation level; with D27 the segment is one
  level deeper and the measuring and packing need no new idea, only `seg` as a unit. A third
  layout, *interlinear* (each Greek sentence followed by its English, one column), is the
  cheapest "line by line" print product and needs the English `seg` only; the uncertainty
  footnotes attach to the sentence.
- Nothing in ATLAS: its alignment model is token-level ducat-cex with no reader widget here.

### 2.6 What the sentence level gives the quality work

- Reviewers quote phrases; with segments the kit knows the sentence an issue is in, so
  uncertainty notes land on the sentence, the open-issue rate can be given per sentence, and
  the repair stage's "same place" test (`same_place`) becomes exact.
- `kit.py eval --align` gains `sentence` beside `chunk` and `ref`: the pairwise
  judgement of two runs on the same sentence is sharper than on a 250-word block, and cheaper
  to sample. The sign test is unchanged.
- The treebank plan (docs/TREEBANK_PLAN.md) needs the kit's translation of each *sentence* as a
  witness for adjudication; this plan produces exactly that, on OGA's sentences, which are also
  the treebank's.

### 2.7 Licence and provenance

OGA is CC BY-SA 4.0; a sentence division derived from it is a derivative and the kit's outputs
are CC BY-SA 4.0 already (export.py `output_licence`), so nothing changes in the licence line.
The TEI header's `sourceDesc` gains a `bibl` for OGA (title, Celano, version v0.2.0, DOI, licence)
whenever a file has at least one OGA-derived boundary, and the `encodingDesc` states the division
in a sentence of the method text: which share of sentence ends came from OGA, which from the
fallback, how many segments are ranges, how many passages the aligner left open (2.4). Figures,
never a verdict, as the quality header does. No copyrighted translation is an input anywhere;
the only inputs are the Greek editions, OGA's token and sentence layers, and the kit's own
English.

## 3. Rules kept

- Process-only: every rule above is generic and justified by a survey figure in section 1; no
  per-work exception, no sentence or passage of any work in code, tests or docstrings.
- The queue is the only process that calls the models; the sentence aligner (2.1) and the
  deterministic placement (2.4 steps 1–2) are CPU work that can run beside it.
- Nothing is committed, tagged or pushed by the kit; exports go to the allowed clones only;
  OGA's archives are read, never modified or re-fetched without the user.
- All three models stay; no quality-for-speed trade: the marked pipeline is adopted only if the
  trial of phase 2 shows no loss by the kit's own gate.

## 4. Tests (invented text, as all kit tests)

- `tests/test_sentences.py`: alignment of two invented token streams with insertions on both
  sides (section numbers, a lacuna, an elided form split differently); ends placed at word ends
  only; the no-alphabetic-token merge; the fallback on an unmatched stretch; the threshold rule;
  verse blocks untouched; the written figures.
- `tests/test_cite.py` additions: markers inserted per passage and renumbered across a `ref+`
  continuation; `sents_ok` on order, count and emptiness; each repair (label restore, reorder by
  position, range fold, foreign drop) on a three-sentence invented chunk; assembly producing
  `sentences` with ids; `place_uncertainty` on the sentence.
- `tests/test_export.py` additions: `seg` with `n`, `corresp`, range `n`, `source="kit"`; a
  paragraph break inside a passage; verse `l[@corresp]`; validation still refusing a bad ref;
  the OGA `bibl` present only when used.
- `tests/test_sentence_align.py`: Gale–Church on invented sequences (1:1, 2:1, 1:2, a long
  outlier), the margin rule, the model answer validator (words present and in order), the open
  passage left whole.
- Viewer: `sv_pdl/tests` for the `seg` rendering hook and, with D27, the packer's segment unit;
  run with `bash scripts/run-tests.sh` in the container after a rebuild (the app is baked into
  the image).

## 5. Cost, worst reasonable case

| step | runs on | pace assumed | whole catalogue (26.35 M words, ~1.6 M sentences at 16.5 words, ~600,000 passages at ~44 words) |
|---|---|---|---|
| unpack `conllu.zip` | disk | — | 2.75 GB once |
| OGA → kit token alignment (2.1) | CPU, beside the queue | not measured here; the treebank probe aligned 2.05 M OGA tokens against 0.55 M gold tokens in one run (works/_greek/probes/treebank_questions/RESULTS.md) | hours for all 1,250 works, no GPU |
| deterministic placement in finished translations (2.4 steps 1–2) | CPU | milliseconds a passage | under an hour |
| model check of open passages (2.4 step 3) | GPU, queue | worst case every passage open, ~5 s a short answer from the synthesis model, the other two only on disagreement (say one in three): ~8 s a passage | **~1,330 h (55 days) worst case**; at a measured open share of 25 % about 14 days; the trial in phase 1 measures the share before anything is scheduled |
| marked pipeline for new runs (2.2) | GPU, queue | the same stage paces as today; the markers add about 14 tokens a chunk | no extra cost beyond the runs already planned (medium/high replacing low in catalogue order); a full low re-run instead would be 26.35 M / 100,000 = 264 h (11 days) |
| sentence-segmented Greek editions (D27) | CPU | — | minutes a work; one re-index of the viewer (an hour) |

The worst case of the model check is the only large figure and it is bounded by design: one
short call a passage, never a re-translation; a passage that is not open costs nothing.

## 6. Phases (nothing scheduled; each ends with figures in `works/_greek/SENTENCES.md`)

1. **Measure (CPU only, a day).** Unpack the CoNLL-U; run the aligner over the catalogue and
   report per work: tokens aligned, ends from OGA / fallback / merged, blocks under the
   threshold. Read 200 sampled OGA boundaries on the sample works by hand (the user and the
   kit's reviewers' questions) to put a figure on the division itself; measure the count-match
   share and the open share of the deterministic placement on the 352 finished runs. This sets
   the settings of 2.1 and 2.4 and the real cost of the model check.
2. **Trial of the marked pipeline (GPU, the sample works at the sample passes).** The same works
   the queue already samples at medium and high, run with `sent_marks`, judged against their
   unmarked runs by `kit.py eval` with the sign test (GREEK_PLAN 6.2: the marked run must not
   lose; marker loss and repair counts reported). Adopt the markers for every later run or not
   (D26).
3. **Finished translations.** `runqueue.py reexport` with the placement step; the model check of
   open passages queued as a stage between batches (STOP-file discipline as today); re-export;
   the viewer refreshed. Every served work then has sentence segments, each marked as OGA,
   fallback, range or open.
4. **Viewer.** Reader highlight and line-by-line toggle; PDF interlinear layout; with D27 the
   Greek side segmented and the packer at segment level.
5. **Docs** in the same pass as each step: METHOD §2 and §9 (markers, assembly), §11 settings,
   EVALUATION (`align="sentence"`), REPRODUCING_GREEK (OGA copy and `-I` reading), the viewer
   README's reader and PDF paragraphs, and GREEK_PLAN §13 pointing here. Current state only.

## 7. Decisions for the user

- **D26 — markers in the pipeline.** Adopt `sent_marks` for every run from the trial on (this
  plan's default, if phase 2 shows no loss), or only for medium/high.
- **D27 — a sentence-segmented Greek edition per work** (`kit-grc1` under kit-texts) so the
  viewer and the PDF align sentence to sentence on both sides, or the English side only with
  `corresp` subreferences.
- **D28 — the model check** of open passages in finished translations: run it (bounded as in
  section 5) or leave open passages as one range segment until the work is re-run at medium or
  high with markers.
- **D29 — the ano teleia.** Take OGA's division as is (this plan's default, as asked), or treat an
  OGA sentence ending at `·` as a clause and merge it with the next (a generic rule; it would
  lower the segment count by about a fifth and lengthen the "lines").
- **D30 — the Greek source, and the 48 works without an exact match.** The user's direction
  (2026-12-08): future kit-translated works are sourced from OGA's snapshot (the kit's OGA repo set),
  so new runs match OGA's tokens exactly and the alignment of 2.1 is the identity for them; the
  alignment and its fallback remain for the translations already made from the clones (2.4) and
  for the 17 works OGA lacks. Open: whether those 17 are translated from the clones in the OGA set
  or left out of it.
- **D31 — the interlinear PDF layout** and the reader toggle: wanted now, or after the data is in
  place.

## 8. Risks

- **Marker loss by the models** on 14 markers a chunk where today there are 2–3: the repairs of
  2.2 bound the damage (range segments, never a lost sentence), the trial measures it, and the
  drafts' marker-loss rate is part of the report.
- **Fluency cost of one-English-per-Greek-sentence**: measured by the trial's sign test; if the
  marked run loses, D26 is "no" and only 2.4 (placement) is used.
- **Edition drift** between OGA's 2024 base texts and our pinned 2026 clones: handled by token
  alignment and the fallback, and reported per work; the figure from phase 1 says how much it
  matters.
- **OGA's tiny sentences** (6.7 % of three words or fewer) are mostly tokenised numbers and
  headings that the kit's text does not contain; the merge rule handles the rest. The
  remaining short true sentences are what the Greek has.
- **The aligner on finished translations** is only as good as its measured accuracy; its open
  share is reported and every open passage is visibly a range, never a wrong pairing presented
  as certain.
