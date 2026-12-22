# Reproducing the reference run

This file covers the Muqaddimah reference run. The Greek pass over the open corpora, and how to run
it with other models, is in [REPRODUCING_GREEK.md](REPRODUCING_GREEK.md).

## Environment used

| component | version |
|---|---|
| GPU | NVIDIA RTX 5090, 32 GB (one ~30B Q4 model resident at a time) |
| RAM | 62 GB |
| OS | Linux (Fedora 43) |
| Ollama | 0.32.11, served with `OLLAMA_NUM_PARALLEL=3` and `OLLAMA_KEEP_ALIVE=2m` (see below) |
| Python | 3.14 (any ≥ 3.9 should work); `beautifulsoup4` 4.15 for the Wikisource adapter |

**Ollama server settings.** The kit sends `parallel` requests at a time (default 3). Ollama's
default is to serve one sequence per model, so the others wait and the GPU runs one sequence
at a time. `OLLAMA_NUM_PARALLEL=3` on the service lets them run in one batch. Measured on the
reference hardware with real draft prompts (tokens per second, all concurrent requests
combined; one sequence in brackets): muse-glimmer 128 at two, 163 at three, 178 at four
[59]; gemma4 145 at four [120]; granite4.1 108 at three [80 at one or two]. Granite's
context cache is 4 GB per slot at the kit's 16,384-token window (64 layers, 16-bit), so
three slots fit in 32 GB with all layers on the GPU; at four slots Ollama moves part of the
model to the CPU and granite drops to 15 tok/s. Muse and gemma use sliding-window caches of
a few hundred MB and fit at any of these counts. Three is the optimum for this hardware. The
kit can also give one model a smaller window (`options_by_model` in work.json, METHOD §11);
the reference run does not use it. On a systemd host the slot count is a drop-in file; the helper
`scripts/ollama_parallel.sh N` writes it and restarts the service:

```
printf '[Service]\nEnvironment="OLLAMA_NUM_PARALLEL=3"\n' | sudo tee /etc/systemd/system/ollama.service.d/parallel.conf
sudo systemctl daemon-reload && sudo systemctl restart ollama
systemctl --no-pager show ollama -p Environment      # should list OLLAMA_NUM_PARALLEL=3
```

The reference run's stage times in "Expected time" were measured **before** this setting,
with one sequence at a time; expect the parallel stages (reviews, revisions, fluency,
repair checks, evaluation) to take roughly half as long with it. Batched decoding can
change a token here and there (see Determinism).

| model (Ollama tag) | digest | size | role |
|---|---|---|---|
| `gemma4:31b` | `17ba34c06c80` | 20 GB | drafter A; synthesis, revision, conformance, fluency, repair edits, glossary adjudication |
| `muse-glimmer:latest` | `de878ce33ad8` | 18 GB | drafter B (this build always performs a hidden reasoning pass of about 450 tokens before each answer, even with thinking off, so its calls take 2.5–3.5× granite's for the same visible output; its per-token speed is the same) |
| `granite4.1:30b` | `3f3e5df8a021` | 17 GB | drafter C |

All three also propose glossary candidates, cross-review, vote in the sense check, verify
each other's objections and judge the evaluations. No other model and no human writes or
edits any translation, glossary entry or repair.

Every run appends the actual digests, Ollama version, kit version, kit commit (with
`-dirty` when the engine files differed from the commit) and input checksums to
`works/<name>/work/manifest.jsonl`. Compare yours with the published manifest. Every
model call also appends one line to `works/<name>/work/calls.jsonl` (stage, model, prompt
and generated tokens, generation, prompt-processing, load and total seconds, stop reason);
`kit.py status` sums it per stage and model, so the cost of each stage, the tokens a model
generates per call and its tokens per second are measured, not estimated. The hours are
summed call time: with three concurrent requests they run about three times the wall-clock
span, which `status` prints beside them.
A different digest means a different model build, and results will differ.

## What is published

For the reference work, the repository holds the inputs and outputs of the run as well as
the code:

| file | what it is |
|---|---|
| `works/muqaddimah/src/units.json` | the exact source text translated (Wikisource pages, footnotes removed) |
| `works/muqaddimah/chunks.json` | its division into 1,068 chunks |
| `works/muqaddimah/glossary.tsv` | the glossary built by the models, in its final state |
| `works/muqaddimah/glossary_build.json` | how each entry was chosen: candidates, votes, adjudications, critic and convention steps |
| `works/muqaddimah/out/` | the translation, the three single-model drafts, `QUALITY_REPORT.md`, `EVAL.md` |
| `works/muqaddimah/work/manifest.jsonl` | model digests, Ollama version, options and input checksums of every invocation |

The intermediate files under `work/` (drafts per chunk, reviews, repairs, judge caches)
are not published; a run rebuilds them.

## Steps

```bash
pip install -r requirements.txt
ollama pull gemma4:31b
ollama pull muse-glimmer:latest
ollama pull granite4.1:30b
python3 -m unittest discover -s tests          # offline sanity check

W=works/muqaddimah
python3 kit.py chunk --work $W                 # from the published src/units.json; expect 1068 chunks, 245252 source words
rm $W/glossary_build.json                      # the builder resumes from this file; remove it to rebuild
python3 kit.py glossary --work $W              # rebuilds the glossary (replaces the published glossary.tsv)
python3 kit.py all  --work $W                  # drafts, synthesis, review, polish, repair, name spelling, assembly
python3 kit.py eval --work $W --sample 16      # the 64-chunk evaluation reported in RESULTS.md
```

The published `src/units.json` is the text that was translated. To fetch it again
instead, run `python3 sources.py fetch --work $W` before `chunk` (about 2 minutes). Wikisource
pages change over time, so a fresh fetch may differ; the checksums of `src/units.json` and
`chunks.json` in your manifest show whether it does. Without the two glossary lines,
`all` uses the published glossary and skips building one. Keep a copy of the published
`glossary_build.json` if you want to compare the decisions.

Your run writes into the same directory, replacing the published outputs in `out/`;
clone a second copy to compare side by side.

## What to expect

A fresh run gives a similar translation, not the same one, and evaluation numbers close
to the published ones, not identical:

- GPU inference is not bit-reproducible (see Determinism below).
- The published translation was produced by resumable stages over successive kit
  revisions: finished stages were kept and later stages were run on them. A fresh run of
  this version runs every stage once, in order. The manifest records the options and
  inputs of every invocation behind the published text.
- A model tag (`muse-glimmer:latest` in particular) can be updated upstream; compare
  the digests.

Compare your `out/EVAL.md` and `out/QUALITY_REPORT.md` with the published ones and with
[RESULTS.md](../works/muqaddimah/RESULTS.md).

## Expected time (reference hardware)

Worst reasonable case: every capped stage runs to its cap and every step takes the
longest time observed for it. Runs usually finish sooner (revision and repair stop
early when a round changes little), but plan on these figures. Drafts, synthesis, review
and revision were timed with one request at a time; the stages timed both ways ran about
twice as fast at the three concurrent requests of the published setting (repair: 16.2 h
at one, 8.2 h at three), so those four rows are generous.

| stage | at most |
|---|---|
| glossary (discovery, vote, critic, dual-use check, convention) | 1.5 h |
| drafts (3 models × 1,068 chunks; the slowest model takes 6 h alone) | 10 h |
| synthesis | 2.5 h |
| review round 0 (3 reviewers) | 9 h |
| revision rounds (2 rounds of revise + 3 reviewers) | 16 h |
| glossary feedback (after round 0) and terminology conformance | 1 h |
| fluency pass (list, fix, fidelity check by 3 reviewers) | 9 h (measured 8.5 h) |
| sense check and first verification | 2 h |
| targeted repair (8 rounds: edits, cross-check by 3 reviewers, verification; about 1 h a round) | 9 h (measured 8.2 h, all 8 rounds) |
| name spelling (vote on the variant groups of the whole book) | 0.5 h (measured 0.2 h) |
| evaluation: 200-chunk A/B against a previous run (1 h each) and the 64-chunk sample (1 h) | 3 h |
| **total** | **about 65 h** |

## Determinism

All calls use temperature 0, but GPU inference is not bit-reproducible: batching and
kernel choices can change a token, and later tokens then diverge. Expect different
wording on a rerun. The reproducibility target is the **evaluation numbers** (pass rate,
open issues by agreement, pairwise win rates). They should land close to the published
ones; identical text is not expected.
