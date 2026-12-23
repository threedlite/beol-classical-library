# Reproducing the Greek pass

The Greek pass translates every Greek work without an English translation in three open
TEI corpora and writes each translation back beside its Greek as a TEI edition, so a local
[Scaife](https://github.com/scaife-viewer) viewer serves the English next to the source. It
runs unattended over a catalogue, one kit work per author corpus, at a chosen effort level, and
it is built to be run again with other or newer models: the models are one setting, every rule
the adapter applies to the editions is a shape rule with a test, and every output names the
models, options and inputs that made it. This file is the runbook; the design is in
[GREEK_PLAN.md](../GREEK_PLAN.md) (sections 2–4 and 10), the kit itself in
[METHOD.md](METHOD.md), the environment in [REPRODUCING.md](REPRODUCING.md).

## What you need

| component | note |
|---|---|
| the kit | this repository; `pip install -r requirements.txt`; `python3 -m pytest tests -q` must pass offline |
| Ollama with the models | as in [REPRODUCING.md](REPRODUCING.md): `OLLAMA_NUM_PARALLEL=3`; pull the models while online |
| the corpora | clones of `PerseusDL/canonical-greekLit`, `OpenGreekAndLatin/First1KGreek` and `PatristicTextArchive/pta_data` under `~/data-sources/` (paths in `queue.json` → `repos`); the kit writes its editions into them and never runs git, you commit to your own forks |
| the viewer (optional) | the scaife-local container serving the same clones; build and index steps in that repository's README, section 8. Without it set `viewer.enabled` to `false` in `queue.json` |
| GPU | one ~30B model resident at a time (32 GB in the reference setup) |

## Steps

```bash
python3 catalog.py --pta ~/data-sources/pta_data        # the catalogue: works/_greek/candidates.tsv
python3 runqueue.py check                                # preflight: clones, models present, Ollama, disk, viewer
python3 runqueue.py estimate                             # hours per batch and per pass -> works/_greek/ESTIMATES.md
python3 scripts/preflight.py --repo pta                  # before a repository's wave: fetch, input checks, passages against the scheme both ways
python3 scripts/preflight.py --config works/_greek_oga/queue.json   # a new repo set before its queue starts: every pending batch, no model
python3 runqueue.py run --once                           # one batch, end to end
setsid nohup bash scripts/queue_continuous.sh >> works/_greek/queue_continuous.log 2>&1 &   # the whole catalogue
# a second repo set with its own config (the OGA set, GREEK_PLAN.md 4.10): the same script with the config;
# its pid file, logs and STOP file sit beside that config
setsid nohup bash scripts/queue_continuous.sh works/_greek_oga/queue.json >> works/_greek_oga/queue_continuous.log 2>&1 &
# hand the GPU from one queue to the next without killing anything: the second starts when the first has exited
# on purpose with nothing left to do (after its `stop_after` item, or with nothing pending); a STOP file, a crash
# or a preflight failure is waited for, not replaced. Arm the hand-back too and the GPU comes back by itself.
setsid nohup bash scripts/queue_handover.sh works/_greek/queue.json works/_greek_oga/queue.json >> works/_greek_oga/queue_continuous.log 2>&1 &
HANDOVER_BEFORE="SCAIFE_DATA_SOURCES=$HOME/data-sources bash $HOME/data-sources/scaife-local/scripts/switch-corpora.sh clones" \
  setsid nohup bash scripts/queue_handover.sh works/_greek_oga/queue.json works/_greek/queue.json >> works/_greek/queue_continuous.log 2>&1 &
# (the hand-back with the viewer switched to the clones set first; the OGA queue serves `oga`, the Perseus queue the clones)
python3 scripts/deliver.py --config works/_greek_oga/queue.json --effort low --pdf-dir ~/data-sources/scaife-local/sv-data/pdf/oga-low   # the review archive of a finished level
touch works/_greek/STOP                                  # exit between batches (the file is consumed); a plain stop, not a hand-over
python3 runqueue.py requeue tlg5026-iliad-scholia-1 --redo --stage draft --last --config works/_greek/queue.json   # a served run made again under a new rule, after every other pending sample
# `stop_after` in a config ends a queue by itself: a batch, a sample, one part of a split sample ("tlg5026-iliad-scholia-2a")
# or a whole full pass ("pass:low"); the hand-over script fires on that exit and on a queue that ran out of work
# `pass_repos` limits a full pass to named repositories ({"high": ["perseus"]}: canonical-greekLit alone, GREEK_PLAN.md D33);
# `sample_order` "first" runs the sampled passes before the full ones; a work a sample run finished at a level is not run again by that pass
```

`catalog.py` reads the clones on disk (never the network), applies the rules of GREEK_PLAN.md
section 2 (which works count as untranslated, which file of a work is the text, which rows are
quarantined for Latin share or licence) and orders the rows into tiers, waves and batches
(section 3). Re-running it after a clone changed keeps the queue's state columns (`status`,
`reason`, `effort`, `hours`); the columns and the quarantine reasons are described in
[works/_greek/README.md](../works/_greek/README.md).

`runqueue.py run` takes the pending batches in wave and rank order, pass by pass. For each batch
it generates `works/<batch>-<effort>/work.json` from the catalogue rows (no template is edited by a
person), then runs fetch → input checks → chunk → glossary → all → eval → export → viewer refresh (with `viewer.pdf_out` set, the refresh also collects the facing-page PDF of each served edition under a time budget, and with `viewer.pdf_backlog` set launches the backlog build beside the queue for what the budget left; scaife-local README "PDF export"),
writes `RESULTS.md` and the batch's row in `works/_greek/QUEUE.md`, and sets the row's status
(`trial` in development mode, `done` in production). Every stage resumes from its files, so the
queue can be stopped and started at any point; a failed step is retried once and a second failure
quarantines the batch with the log excerpt. The config `works/_greek/queue.json` is re-read between
batches: passes, sample, deadline and models can change while it runs (a sample entry's optional
`levels`, `split_level` and `not_before` are described in `runqueue.py DEFAULT_CONFIG`; a split work
is exported one book at a time into one translation file whose books follow the work's numbering,
whatever the order of the Greek edition files, and whose header lists the books held and those
still to come, or says the file is complete: `export.py merge_ranged`, `ordered_roots`, `coverage_note`). The kit stages are
subprocesses and take new code at the next batch; `runqueue.py` (with `kit.py` and `util.py`,
which it imports) restarts itself in place between batches when it was edited and compiles, so a
rule change reaches the next batch too. An edit that does not compile is logged and ignored until
it does. Nothing running is ever interrupted for a code change.

## Models, and running with other ones

The kit's models are a `work.json` setting, `models`: three drafters `a`, `b`, `c`, a `synth` model
(synthesis, revision, repair, glossary adjudication) and `reviewers` (`"drafters"` for the same
three). The defaults are the reference run's (`gemma4:31b`, `muse-glimmer:latest`,
`granite4.1:30b`, REPRODUCING.md). For the Greek pass set `models` once in `queue.json`; every
work the queue generates carries it. Effort `low` drafts with the `synth` model alone (one draft, the
mechanical checks, redrafts), its drafters being the fallback models for a chunk that keeps failing the
passage check and the judges of `eval`; `medium` and `high` use all three (METHOD.md 13).

```json
"models": {"drafters": {"a": "model-a:tag", "b": "model-b:tag", "c": "model-c:tag"},
           "synth": "model-a:tag", "reviewers": "drafters"}
```

What else changes with the models:

- **Pace.** The ETAs plan with the kit's per-model seconds per item (`kit.py`, `PACE`, with a
  `*` row for a model it does not know) and the queue's `pace_words_per_hour` per level, and
  replace both with measured values as stages finish (`work/pace.json`, METHOD.md 14; the queue's
  measured words per hour in `QUEUE.md`). A new model starts with planning figures and is measured
  within its first batch.
- **Context and output length.** `queue.json` → `ollama_options` (`num_predict` 8192 for Greek)
  and the kit's `options_by_model` per tag (METHOD.md 11) when a model needs a smaller window.
- **Pins.** In `production` mode the preflight refuses to start unless the model digests match
  `pins.models`; `python3 runqueue.py pin` records the current digests, kit commit and clone
  commits. In `development` mode a mismatch is a warning in `QUEUE.md`.
- **Quality record.** Every exported TEI header carries the run's figures and a relative quality score
  (METHOD 9), and the viewer's library line repeats the rates and the score; a reader weighs the text,
  the file passes no verdict. The figures that count are those of the **independent reading** of the
  finished text (METHOD 10, `kit.py retest`, the last stage of `all` at medium and high): the counts at
  which the repair loop stopped are given beside them and understate the rate, since the loop re-reads a
  passage until a reading finds nothing left. The score is the reference rate of open all-reviewer
  issues per 1,000 source words divided by the reading's rate (1.00 = the reference, higher is better)
  and is given only against a reference that is itself an independent reading: `python3 kit.py retest
  --work works/muqaddimah` then `python3 runqueue.py reference works/muqaddimah` writes the reference
  run's rate into `queue.json` (`gate.open_33_per_1000_words`, `basis` "independent", the provenance in
  `reference`); until then the headers say no score is given yet. Finished runs made before the reading
  was a stage get theirs with `python3 runqueue.py audit [--effort L] [<name>…]` (reading, assemble,
  export, the gate verdict redone on the reading in `SAMPLES.md`, one viewer refresh; a STOP file ends
  it between works; it prints the hour it ends at the slowest pace so far after each work). After a
  change to the exporter or the reports alone, `python3 runqueue.py reexport [--effort L] [<name>…]`
  reassembles and re-exports every finished run (or the named ones) in place and refreshes the viewer
  once; no model runs. While a queue works, add `--defer-refresh`: the re-exported texts wait in
  `viewer_pending.json` and ride along with the queue's next refresh instead of restarting the viewer
  and building PDFs under it.
- **Provenance.** Every exported TEI header names the effort level and the kit; `work/manifest.jsonl`
  holds the digests, options and input checksums of every invocation, `work/calls.jsonl` every
  model call. A translation made with other models is a different edition: export it under its own
  label (`export.label`, or `label_by_effort` per level) and the viewer shows the editions side by
  side.
- **Choosing models.** GREEK_PLAN.md 4.9 gives the benchmark protocol (chunks of three genres
  drafted by the candidates, judged blind in pairs by `kit.py eval`); `docs/EVALUATION.md` says
  how to read the numbers. Nothing a published translation contains is ever an input, to any
  model in any role (D4, docs/COPYRIGHT.md).

## The input checks and the rules behind them

Before a batch is translated the fetched text passes the queue's checks (`runqueue.input_checks`,
thresholds in `queue.json` → `input_checks`): the share of Latin-script words and of digit runs per
unit (a commentary's line addresses, "174. …" before a Greek word, are not counted), apparatus abbreviations and manuscript sigla per unit, a minimum of Greek words per edition,
and the word count against the catalogue. A work that fails is quarantined on its own with the
reason in the catalogue and the batch goes on; a work failing in some of its edition files runs
without them, its row saying which and why; one failing in its only file runs with the next
alternative edition the catalogue lists (`alternatives`), its row saying which replaced which.

A failure names a shape of editorial matter the adapter let through: footnote marks, page
references, an apparatus running on as text, the editor's label as a heading. The fix is always a
rule over the shape in `sources.py` (a regex, a label vocabulary, a threshold), justified by a
survey of the clones whose counts stand in the rule's docstring, with a test on invented text in
the shape of the case (`tests/test_cts.py`) and a sentence in GREEK_PLAN.md 4.1 and
[NEW_WORK.md](NEW_WORK.md). No rule names a work or quotes a passage, and no input or output is
ever edited by hand. After a rule that changes the adapter's text the catalogue is rebuilt and the
finished batches holding the shape are set back with `python3 runqueue.py requeue <batch>… --redo`,
which re-fetches, re-chunks and translates again only the chunks whose text changed. A quarantined
batch, once its cause is fixed, is set back with `requeue <batch>`. A sampled run is set back the
same way by its sample name; `--redo` repeats its finished levels, the hours of both runs count,
and the queue's verdict, reports and export are written again by the current code. A medium run
asked for once high has resumed from its drafts runs afresh in `works/<batch>-medium/`. After a
fix to one stage's logic, `requeue <name>… --redo --stage repair [--effort high]` first sets the
finished work back to before that stage (`kit.py retire`: the stage's files and those of the
stages after it removed, nothing edited) so the run redoes repair, names, reports, evaluation
and export from the drafts, reviews and polish it keeps; `--stage title` removes only the
work's English names (`titles.json`, METHOD 8d), so the run asks for them again and re-exports
without touching a chunk; after a stricter mechanical check,
`--stage draft` retires only the chunks whose final text the current checks reject, and the run
translates those again from the start; `--effort` limits the requeue to the runs finished at that
level (METHOD 8b). A redo is not held to the queue's deadline: it brings a file the viewer already
serves up to date, so it runs whenever its turn comes, like an item marked `not_before`; the pending
rows carry the reason `redo` until the run finishes.

## What comes out

- `~/data-sources/<clone>/data/<group>/<work>/<group>.<work>.kit-eng1.xml`: the translation as a
  TEI edition following the Greek file's citation scheme, with the kit's uncertainty notes, and an
  entry in the work's `__cts__.xml`; medium and high passes under `kit-eng1-medium` and
  `kit-eng1-high`. The exporter refuses to write anything the viewer would silently drop (a
  passage the scheme cannot find, a Greek passage with words and no English, passages out of order,
  an `xml:id` defined twice) and writes the text group's `__cts__.xml` when the clone has none;
  after the viewer refresh the queue checks the library and quarantines a batch whose translation
  is not listed.
- `works/<batch>-low/` and `works/<batch>/` (medium and high share it): `out/` (the translation,
  `QUALITY_REPORT.md`, `EVAL.md`), `RESULTS.md`, `work/manifest.jsonl`, `work/calls.jsonl`;
  `COMMIT_MSG.txt` drafts the commit the user makes; `levels/medium/` keeps the medium reports once
  the high run has rewritten them; `works/<batch>-medium/` holds a medium run repeated after that.
- `works/_greek/QUEUE.md` (one line per batch), `ESTIMATES.md` (hours per batch and pass),
  `SAMPLES.md` (the current state of the sampled medium and high runs: status, gate verdict, hours,
  pace, and what still fits before the deadline), the catalogue's `status`, `reason`, `effort` and
  `hours` columns.

## What to expect

- **Pace** on the reference GPU: about 120,000 Greek words per hour at `low` with `gemma4:31b`
  (the runnable catalogue of about 25 million Greek words in some 210 hours), the planning figures for `medium`
  and `high` 3,800 and 1,900 words per hour (`queue.json` → `pace_words_per_hour`; the slice
  trials of GREEK_PLAN.md 6.2 measured them; the first sampled runs came in at about 3,000 and
  2,000, and a measured figure replaces the planning one as soon as a run has finished at that
  level). `ESTIMATES.md` and the queue log give the whole-run ETA with a wall-clock finish after
  every batch.
- **Text.** As for the reference run (REPRODUCING.md, Determinism): a rerun gives a similar
  translation, not the same one; the targets are the evaluation numbers and a complete, well-formed
  edition for every work.
- **Quality gates** (`queue.json` → `gate`) are reported per batch in `RESULTS.md` and `QUEUE.md`;
  a failing batch is still exported (`export.on_gate_fail`) with its figures and score in its header,
  so the reader sees where it stands rather than a pass or fail. A report
  the queue cannot read a needed count from fails the gate; nothing is assumed zero.
- **A stalled run** (the run's log stops, the GPU shows 0% and `ollama ps` lists a model the run is not
  calling): ollama keeps a model another client loaded for its `keep_alive` even after that client has gone,
  and will not load the run's model while the two do not fit in memory together. `ollama stop <that model>`
  frees it and the run goes on by itself (the kit's requests wait up to 30 minutes and are retried); nothing
  of the run needs restarting. When it recurs after every reload (the server's scheduler is damaged and a tiny
  direct request hangs too), `scripts/ollama_nudge.sh` applies that unload automatically and the cure is
  restarting the ollama service. Running a second kit command against the same ollama while the queue works
  is what causes this, so `kit.py retest`, `runqueue.py audit`, probes and the like are run when the queue is empty
  (write the STOP file, wait for `queue exited` in `works/_greek/queue_continuous.log`, then start them).
