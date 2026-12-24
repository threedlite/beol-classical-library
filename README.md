Beol Classical Library (Bilingual Editions Of Literature)

Aligned, local model AI-generated translations of OGA dataset (https://zenodo.org/records/14206061)

PDF and TEI formats included

To get the built files after cloning, run `./download.sh` (downloads the zip from the latest release).

---

# translate_kit

**Book-length, translation of texts with local open-weight
models: no cloud APIs and no human in the loop.**

translate_kit takes a source text and three local models served by
[Ollama](https://ollama.com), and produces a complete translation. Two reports come
with it: one says how the text was made, and one lists every passage still in doubt; the
book itself marks those passages.
The kit decides the work's terminology itself, checks its own output with several
independent model critics, revises what they flag, and measures the result.

The reference example is Ibn Khaldūn's *Muqaddimah* (classical Arabic, 245,000 words),
included as a reproducible work in [`works/muqaddimah/`](works/muqaddimah/).

## How it works

```
source text ─▶ chunks (~250 words, paragraph-bounded)
            ─▶ glossary: the models discover terms, formulas and names across the work
               and vote on one rendering for each
            ─▶ 3 independent drafts per chunk (one per model)
            ─▶ synthesis: final text decided sentence by sentence from the source,
               drafts used as witnesses
            ─▶ cross-validated review: all 3 models check fidelity independently;
               issues merged with an agreement count, plus mechanical checks
            ─▶ revision of real problems (up to 2 rounds); renderings the reviewers keep
               objecting to go back to the glossary adjudicator (after the first and the
               last round), and the text is conformed to the updated glossary
            ─▶ fluency pass: rewrite only the sentences an editor finds unclear;
               keep a rewrite only if a fresh fidelity review is not worse
            ─▶ verification: each single-reviewer issue is checked by the other
               reviewers; confirmed issues count as agreed, rejected ones are dismissed
            ─▶ targeted repair: exact edits for agreed issues (a glossary term they
               object to, or one a sense vote finds used in another sense, is released
               for that passage); kept only if a fresh, verified cross-review
               shows fewer agreed problems (rounds repeat until the gain
               falls below 5%, at most 8)
            ─▶ name spelling: spellings that differ only in diacritics, apostrophes or
               hyphens are unified work-wide, to the glossary's form where it has one,
               else to the form the models vote for under the language's convention
            ─▶ book (passages still in doubt carry a note) + QUALITY_REPORT.md + EVAL.md
```

The design and the rationale for each step are in [docs/METHOD.md](docs/METHOD.md);
results of the reference run are in
[works/muqaddimah/RESULTS.md](works/muqaddimah/RESULTS.md).

## Quick start

Requirements: Python ≥ 3.9, Ollama, and enough GPU memory for one ~30B model at a time
(the reference run used a 32 GB GPU). See [docs/REPRODUCING.md](docs/REPRODUCING.md) for exact
versions.

```bash
pip install -r requirements.txt
ollama pull gemma4:31b && ollama pull muse-glimmer:latest && ollama pull granite4.1:30b

cp -r template works/mybook            # edit works/mybook/work.json: title, languages, source
python3 sources.py fetch --work works/mybook      # source -> src/units.json
python3 kit.py chunk --work works/mybook

python3 kit.py all  --work works/mybook --sample 8   # pilot: 32 chunks spread over the work
python3 kit.py eval --work works/mybook --sample 8   # quality numbers for the pilot
python3 kit.py all  --work works/mybook              # the whole work (resumable)
```

Outputs land in `works/mybook/out/`: the translation, `QUALITY_REPORT.md`, `EVAL.md`, and
the three raw drafts. Every intermediate result is a file under `works/mybook/work/`, so
any command can be stopped and re-run. Finished steps are skipped.

## Commands

| command | does |
|---|---|
| `sources.py fetch --work DIR` | build `src/units.json` from the `source` block of `work.json` |
| `sources.py text / wikisource …` | the same, from the command line |
| `kit.py chunk` | paragraph-bounded chunks → `chunks.json` |
| `kit.py glossary` | model-built glossary (runs automatically at the start of `run`) |
| `kit.py run` | drafts, synthesis, review/revise rounds |
| `kit.py polish` | fidelity-checked fluency pass |
| `kit.py repair` | sense check, verification of single-reviewer issues, and cross-review-gated repair (after polish) |
| `kit.py names` | work-wide name-spelling conformance (after repair) |
| `kit.py title` | the work's title and the author's name in the target language for the title page and cover (METHOD 8d): two models render the clone's catalogue names from the opening of the text, a third picks where they differ, no name without a majority; `titles.json`, written into the TEI header by the export |
| `kit.py all` | run + polish + repair + names + title + retest + assemble (what runs depends on `effort`: low, medium, high; METHOD 13); progress lines carry the whole-run ETA (METHOD 14) |
| `kit.py eval [--against DIR2 [--align ref]]` | review statistics + blind pairwise judging; `--align ref` compares runs chunked differently on citation blocks |
| `kit.py retest [--sample N]` | the independent reading of the final text, the last stage of `all` at every reviewed level and the figures the quality record leads with: the same reviewers read the final text once more, agreed issues are matched by place against the record the repair loop stopped at (METHOD 10) |
| `kit.py assemble` | rebuild the book and reports from what exists |
| `kit.py retire --stage repair\|draft\|title` | set a finished work back to before a stage (`repair`: the rounds' files and everything after them removed, nothing edited; `title`: the title vote alone), or retire only the chunks the current hard checks reject (`draft`: translated again from the start), so the next `all` redoes them with the current code; how a fix to a stage's logic or a stricter check is applied to finished work (METHOD 8b) |
| `kit.py status` | per-stage progress and the planned time left for `all`; call-hours (summed) and wall-clock, tokens and tok/s per stage and model from `work/calls.jsonl` |
| `kit.py export --into CLONE [--dry-run]` | write the TEI translation file and `__cts__.xml` entry into a local CTS corpus (never commits); the header's `notesStmt` and the library description carry the run's quality record and relative score (METHOD 9); for a work without a CTS source (wikisource) it first builds the source edition and inventories in the kit's chunk scheme (METHOD 9) |
| `catalog.py [--pta PATH] [--with-english]` | Greek works without English in the local clones → `works/_greek/candidates.tsv`; `--with-english` adds the works that have one, as a last wave, for a pass over a whole set (the OGA set, `works/_greek_oga/candidates.tsv`) |
| `kit.py queue run [--once] [--dry-run]` · `estimate` · `check [--timing]` · `pin` · `service` · `requeue [--redo [--stage repair]] [--effort L] <batch>…` · `reexport [--effort L] [--defer-refresh] [<name>…]` · `audit [--effort L] [<name>…]` · `reference <work>` | unattended Greek batch queue (`runqueue.py`): catalogue order → fetch, input checks, chunk, glossary, all, eval, export, viewer refresh, RESULTS.md, QUEUE.md; effort passes (`passes`) over the catalogue, then `sample_passes` on a named `sample` (work-major, labels per level), a `deadline` that starts nothing that would finish after it (a sample entry may have its own `levels`, a `split_level` for one run and one gate verdict per book, merged into one translation file, and a `not_before` date for work after the deadline), a `STOP` file for a clean exit between batches, `stop_after` to exit after a named batch, sample or whole pass, `pass_repos` to limit a pass to named repositories, `sample_order` to run the samples before the full passes, per-batch time estimates in ESTIMATES.md, the sampled runs' state in SAMPLES.md; input checks that quarantine a work whose fetched text is not the author's Greek (Latin share, digit runs, sigla, apparatus abbreviations, a word count off the catalogue's); with `viewer.pdf_out`, the refresh also collects each served edition's facing-page PDF under a time budget, and with `viewer.pdf_backlog` launches the backlog build beside the queue for what the budget left; development or production mode (GREEK_PLAN.md 4.11). `scripts/queue_continuous.sh` runs it unattended, `scripts/queue_handover.sh` passes the GPU between two queues, `scripts/deliver.py` zips a finished level for review (scripts/README.md) |
| `kit.py prompts` | print every system prompt |

All `kit.py` commands take `--work DIR`. `run`, `polish`, `repair`, `names`, `all`, `assemble` and
`eval` also take `--limit N` or `--sample N`.

## Documentation

- [GREEK_PLAN.md](GREEK_PLAN.md): the Greek programme over the open corpora: catalogue rules, queue, source adapter and exporter rules, viewer, decisions and current state (sections 2–4, 10 and 7)
- [EFFICIENCY_PLAN.md](EFFICIENCY_PLAN.md): the efficiency programme: each change, how it was measured against the quality bar, and its status
- [scripts/README.md](scripts/README.md), [works/_greek/README.md](works/_greek/README.md), [works/_greek_oga/README.md](works/_greek_oga/README.md): the drivers, and the two queues' catalogues, configs and logs
- [docs/METHOD.md](docs/METHOD.md): the pipeline, each check, and why it is there
- [docs/EVALUATION.md](docs/EVALUATION.md): how quality is measured and how to read the numbers
- [docs/COPYRIGHT.md](docs/COPYRIGHT.md): what may be translated and the rules the kit enforces
- [docs/REPRODUCING.md](docs/REPRODUCING.md): exact environment and commands to reproduce the example
- [docs/REPRODUCING_GREEK.md](docs/REPRODUCING_GREEK.md): running the Greek pass over the open corpora, with the same or other models
- [docs/NEW_WORK.md](docs/NEW_WORK.md): adapting the kit to a new work or language
- [docs/TREEBANK_PLAN.md](docs/TREEBANK_PLAN.md): plan (not built) for a treebank pass extending the Perseus Ancient Greek Dependency Treebank to every work in the catalogue with the kit's methods: parsers as drafts, a vote for coverage, the local models adjudicating and repairing under checks, a gold-measured gate
- [docs/SENTENCE_PLAN.md](docs/SENTENCE_PLAN.md): plan (not built) for translating the whole catalogue sentence by sentence on the sentence divisions of Opera Graeca Adnotata: OGA's sentence ends aligned onto the kit's text, a sentence marker carried like the citation marker, `seg` per sentence in the TEI, finished translations segmented by a checked alignment

## Layout

```
kit.py        engine: chunking, stages, checks, assembly, evaluation
glossary.py   model-built glossary (discovery, selection, rendering vote)
langs.py      source-language profiles (script, normalization, clitics, clause boundaries)
catalog.py    Greek catalogue: works without English in the local Perseus, First1K and PTA clones → works/_greek/candidates.tsv (GREEK_PLAN.md §2); with English too for a whole set (--with-english)
sources.py    source adapters (plain text, Wikisource, CTS TEI from local Perseus/First1K clones)
export.py     TEI exporter for cited works (GREEK_PLAN.md 0.3, 4.3)
runqueue.py   unattended batch queue over the Greek catalogue; `kit.py queue` (GREEK_PLAN.md 4.11)
template/     starting point for a new work
scripts/      shell drivers of the documented runs (queue launcher, slice trials, pilots, viewer install); scripts/README.md
works/        one directory per work. In the repository: works/muqaddimah, the reference example, and
              works/muqaddimah_pilot, its standing pilot (work.json, src/units.json, chunks.json, glossary
              files, out/, export/ and work/manifest.jsonl; the rest of work/, src/raw/, logs and STATUS.txt
              are rebuildable intermediate state that .gitignore excludes); works/e7_review, the review-batching
              measurement of EFFICIENCY_PLAN.md; works/_greek/, the Perseus
              queue's catalogue, config and logs, and works/_greek_oga/, the OGA queue's. The queues' own
              work directories (one per batch and level, under works/ and works_oga/) are not in the
              repository: their translations are published separately, as TEI in the corpus set the viewer
              serves and in the review archive scripts/deliver.py makes (GREEK_PLAN.md 4.10)
works_oga/    the OGA queue's work directories (GREEK_PLAN.md 4.10); not in the repository
tests/        offline tests (no GPU, no network): python3 -m unittest discover -s tests
docs/         documentation
```

## License

Dual-licensed under either of [Apache License 2.0](LICENSE-APACHE) or [MIT](LICENSE-MIT),
at your option. Translations you produce are your responsibility; read
[docs/COPYRIGHT.md](docs/COPYRIGHT.md) before translating anything.
