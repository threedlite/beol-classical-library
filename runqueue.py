#!/usr/bin/env python3
"""runqueue.py — unattended batch runner for the Greek catalogue (GREEK_PLAN.md 4.11).

  python3 runqueue.py run   [--config F] [--once] [--dry-run]   run pending batches in wave/rank order, pass by pass
  python3 runqueue.py estimate [--config F]                     hours per batch and per pass -> works/_greek/ESTIMATES.md; the sampled runs' state -> SAMPLES.md
  python3 runqueue.py check [--config F] [--timing]             preflight only (--timing: 3 tiny concurrent calls vs 1)
  python3 runqueue.py pin   [--config F]                        record the current model digests, kit commit and clone commits
  python3 runqueue.py service                                   print the systemd user unit and the commands to install it
  (every form also works as `python3 kit.py queue ...`)

One batch = one kit work (`works/<batch>/`), generated from the catalogue rows that share a
`batch` value: fetch -> input checks -> chunk -> glossary -> all -> eval -> export -> viewer
refresh (resolver cache cleared, container restarted, the search indexer run once per exported
edition with `--urn-prefix`; `viewer.index_scope` `all` re-indexes the whole corpus) -> RESULTS.md,
then the catalogue row gets status `trial` (development mode) or `done` (production mode). Every kit stage resumes from its files, so the queue is restartable at any
point; a failed step is retried once from its files and a second failure quarantines the batch
with the log excerpt and the queue moves on; so does an exported translation the viewer does not list
after its refresh. A work that fails the input checks is quarantined on its own
and the batch goes on; a work failing in some of its edition files runs without them, its row saying so;
one failing in its only file runs with the next alternative edition the catalogue lists for it
(`alternatives`, the shorter editions it did not choose), its row saying which and why; a later run of that
work (a redo) keeps the edition it took and is checked against that edition's count (`rows_as_run`).
Nothing here waits for a human answer, fetches
from the network, or edits a translation: the queue only sequences the kit.

The config (`works/_greek/queue.json`, written with defaults on first use) names the clones, the
chunk size, the registers by genre, the Ollama options and, when `models` is set, the models of
every generated work (the kit's defaults otherwise), so a pass with other models is one config
change (docs/REPRODUCING_GREEK.md). It has one switch,
`mode`: in `development` mismatches with the pins are warnings in QUEUE.md; in `production`
the preflight refuses to start unless the network is down to loopback, the kit is at a clean
commit and the model digests match the pins (D11).

Effort levels (kit METHOD 13): `effort` is the level of a single pass; `passes` (for example
["low", "medium", "high"]) runs every pending batch at the first level, then every batch again
at the next, so the whole catalogue gets a cheap translation early and better ones later. The
catalogue records the level each batch was finished at (`effort`) and the wall hours of all its runs (`hours`);
a batch is pending for a pass whose level is above its recorded one. Medium and high share one
work directory (high resumes from medium's files); low has its own (`<batch>-low`).

Sampled passes: `sample_passes` (for example ["medium", "high"]) run only on the `sample` list
(named URN sets, in priority order), after the full passes and work-major (both levels of the
first sample before the next), with their state in `sample_state.json`; `export.label_by_effort`
puts each level's edition beside the others in the viewer; `sample_order: "first"` runs them before
the full passes. `deadline` starts nothing that would
finish after it at the slower of the measured and planning pace and ends the queue when nothing
fits. A `STOP` file beside QUEUE.md ends the queue between batches; `stop_after` (batch or sample
names, or one part of a split sample, `<entry>-<ref>`) ends it after the last run of a named item, so
another queue can take the GPU over (scripts/queue_handover.sh, which also hands over when a queue
exits because nothing is pending: both exits leave a QUEUE.md note). The config is re-read between
batches, so these settings can change while the queue runs; and when runqueue.py or a module it
imports was edited (and compiles), the queue restarts itself in place between batches, so a rule
change reaches the next batch without anyone stopping or starting anything.
"""
import argparse, collections, csv, hashlib, json, os, re, shutil, subprocess, sys, time, urllib.request
import concurrent.futures as cf

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import kit as K
from util import read_json, write_json, read_text, write_text

GREEK_WORD = re.compile(r"[Ͱ-Ͽἀ-῿]+")
LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
DIGITS = re.compile(r"\d+")
# a number group closed by a period before a Greek word (an asterisk allowed, the Aristarchean sign), not glued to a
# Latin letter or digit: the address of the line a scholion or commentary comments on ("174. πάῤ ἔμοιγε] …", "4, 5. ὅτι …",
# "12—16. *οὐ καλῶς …", between glosses "διαχωρίσας 4. οἱ ἄλλοι] οἱ Ἕλληνες"), text the reader needs, not a leaking
# apparatus; an apparatus leaves its numbers without the period ("ἀνδρὸς 5 εὐπρεποῦς", "3 φέρειν seclusit", "λόγων 3) ἔφη").
# Among 282 fetched works such addresses are over half the digits in 86 (Foerster's Libanius, the scholia) and excluding
# them changes no verdict; it brings Dindorf's Iliad scholia (74% of 19,323 digit runs) from 2–3% per unit under the threshold.
ADDRESS_RUN = re.compile(r"(?<![A-Za-z\d])\*?\s*\d+(?:\s*[,—–-]\s*\d+)*\.\s*\*?\s*(?=[Ͱ-Ͽἀ-῿])")
# apparatus abbreviations an editor leaves in the text when the TEI does not mark them
SIGLA = re.compile(r"(?<![A-Za-z])(?:cod|codd|om|add|del|coni|corr|secl|suppl|fort|leg|lac|cett|rell|edd|vulg)\.", re.I)
# a single Latin capital standing beside a Greek word: a manuscript siglum (or a diagram letter)
MS_SIGLUM = re.compile(r"(?:[Ͱ-Ͽἀ-῿]\s+[A-Z](?![A-Za-z]))|(?:(?<![A-Za-z])[A-Z]\s+[Ͱ-Ͽἀ-῿])")

LEVELS = ["low", "medium", "high"]           # kit.EFFORT, in rising order

DEFAULT_CONFIG = {
    "mode": "development",
    "effort": "high",                        # level of a single pass
    "passes": [],                            # e.g. ["low", "medium", "high"]: run the catalogue at each level in turn; [] = one pass at `effort`
    "sample_passes": [],                     # e.g. ["medium", "high"]: levels run only on the `sample`, after the full passes, work-major
    "sample": [],                            # [{"name": "tlg0019-frogs", "urns": [...]}, ...] in priority order; each is a work of its own.
                                             # Optional per entry: "levels": ["high"] (instead of sample_passes); "split_level": 1 (one run per
                                             # top-level citation unit, "<name>-<ref>", so a long work gets a gate verdict per book and its export
                                             # grows book by book); "not_before": "YYYY-MM-DD[THH:MM]" (not started before then and exempt from
                                             # the deadline: work for after the deadline; the queue waits for it instead of exiting)
    "deadline": None,                        # "YYYY-MM-DD" or "YYYY-MM-DDTHH:MM": start nothing that would finish after it; exit when nothing fits
    "pace_words_per_hour": {"low": 100000, "medium": 3500, "high": 1900},  # planning figures: worst case under the slice trials (measured 130,000 / 3,800 / 1,920; GREEK_PLAN 6.2); replaced per level by the measured pace of finished batches
    "catalog": "works/_greek/candidates.tsv",
    "works_dir": "works",
    "queue_md": "works/_greek/QUEUE.md",
    "repos": {"perseus": "~/data-sources/canonical-greekLit", "first1k": "~/data-sources/First1KGreek", "pta": "~/data-sources/pta_data"},
    "pins": {"models": {}, "kit_commit": None, "clones": {}},
    "models": {},                            # the kit's `models` for every generated work.json ({"drafters": {"a": tag, ...}, "synth": tag, "reviewers": "drafters"}); empty: the kit's defaults
    "chunk_target_words": 300,                    # adopted 2026-11-07: full-pilot A/B vs 200 did not lose, 4% less wall-clock (GREEK_PLAN 6.2, TRIALS.md)
    "ollama_options": {"num_predict": 8192},   # Greek reviews and glossary discovery exceed the kit's 4,096 cap (slice trial 3, GREEK_PLAN 6.2)
    "registers": {                           # genre -> `register` for the work; prose keeps the kit default
        "verse": "Formal, plain scholarly {TGT}; one {TGT} line for each {SRC} line, no rhyme or metre; no archaism, no contractions.",
        "drama": "Formal, plain scholarly {TGT}; speaker labels are copied, not translated; lyric lines one {TGT} line per {SRC} line; no archaism, no contractions.",
    },
    "eval_sample": {"threshold_words": 100000, "large": 16, "small": 8},
    "gate": {"open_33_per_1000_words": 0.51, "p_max": 0.05, "basis": "independent",   # `queue reference <work>` sets the rate from the reference run's independent reading
             "reference": "independent reading of works/muqaddimah: 125 open all-reviewer issues in 245,252 source words (2026-12-01; its repair loop had stopped at 13)"},
    "export": {"enabled": True, "label": "kit-eng1", "on_gate_fail": "export",   # or "skip"
               "label_by_effort": {}},       # e.g. {"medium": "kit-eng1-medium", "high": "kit-eng1-high"}: a level's edition sits beside the others
    "viewer": {"enabled": True, "container": "scaife-viewer", "url": "http://localhost:8000",
               "cache_dir": "/opt/scaife-viewer/src/cts_resolver_cache",
               "indexer": ["python", "manage.py", "indexer", "--max-workers=4"],
               "index_scope": "exported",    # "exported": one indexer run per exported edition (--urn-prefix, seconds); "all": the whole corpus (minutes)
               "index": None,                # the OpenSearch index the viewer must be serving for this queue's exports (its corpus set, scaife-local
                                             # README "Corpus sets"); None: any. Another served set makes the refresh pending, not a failure; a
                                             # pending edition is remembered in <dir>/viewer_pending.json and refreshed with the next refresh that runs
               "pdf_builder": ["python", "manage.py", "build_pdfs"],
               "pdf_budget": 180,            # seconds a refresh's PDF step may start new builds for (`build_pdfs --budget`): the step holds the queue
                                             # (GPU idle), so a code change's rebuild of the whole set is deferred run by run or built beside the
                                             # queue (scaife-local README "PDF export"); None: no limit
               "pdf_out": None,              # a directory in the container, `{effort}` expanded (e.g. "/sv-data/pdf/oga-{effort}"): after a refresh the
                                             # viewer's `build_pdfs --all-kit --label <export label> --exact --urns - --update --out` collects there the
                                             # facing-page PDF of every edition this queue exported (QUEUE.md's rows) carrying that effort's export
                                             # label, so the set grows as the translations land and holds nothing else (scaife-local README "PDF
                                             # export"); None: no PDFs
               "pdf_backlog": None},         # a command (argv) the refresh runs when its budgeted PDF step left books deferred (more stale or missing
                                             # books than the budget allowed: a change to the viewer's build code makes every book stale), `{label}`,
                                             # `{out}` and `{urns}` (this queue's exported_urns.txt) expanded, `~` too: it builds the backlog beside the
                                             # queue so the GPU is not held, e.g. ["bash", "~/data-sources/scaife-local/scripts/pdf-backlog.sh",
                                             # "{label}", "{out}", "{urns}"] (side containers on the viewer's volume; a launch while they run adds
                                             # nothing). None: deferred books wait for later refreshes
    "stop_after": [],                        # batch or sample names, one part of a split sample (`<entry>-<ref>`), or `pass:<effort>` (a whole full
                                             # pass); the queue exits (rc 0) after the last run of any of them finishes
    "sample_order": "after_passes",          # or "first": the sampled passes run before the full passes (a new set's medium and high checks
                                             # before days of low)
    "pass_repos": {},                        # effort -> [catalogue `repo` keys] a full pass is limited to; a pass not named covers every
                                             # repository (the Perseus queue's high pass runs canonical-greekLit alone, GREEK_PLAN.md D33)
    "disk_min_gb": 20,
    "input_checks": {"latin_share": 0.05, "digit_share": 0.02, "min_greek_words": 50, "ms_sigla_per_unit": 5,
                     "sigla_per_unit": 3, "word_count_tolerance": 0.02},
    "ollama_wait_minutes": 30,
}
STOP_STATUSES = {"quarantine", "stale"}      # finished batches (`done`, `trial`) stay pending for a higher pass
FINISHED = {"done", "trial"}
REDO_REASON = "redo"                         # a pending row's reason after `requeue --redo`: brought up to date, exempt from the deadline
CATALOG_COLUMNS = ["status", "reason", "effort", "hours"]   # columns the queue owns; added to the catalogue when missing

def level(e):
    if e not in LEVELS: raise SystemExit(f"effort must be one of {LEVELS}, not {e!r}")
    return LEVELS.index(e)


# ====================================================================== config and catalogue
def expand(p):
    return os.path.abspath(os.path.expanduser(p)) if p.startswith(("~", "/")) else os.path.join(KIT, p)

def load_config(path):
    path = expand(path)
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if os.path.exists(path):
        user = read_json(path)
        for k, v in user.items():
            cfg[k] = {**cfg[k], **v} if isinstance(v, dict) and isinstance(cfg.get(k), dict) else v
    else:
        write_json(path, cfg)
    if cfg["mode"] not in ("development", "production"): raise SystemExit(f"mode must be development or production, not {cfg['mode']!r}")
    os.makedirs(expand(cfg["works_dir"]), exist_ok=True)      # a new set's works directory: the preflight measures its disk before any work creates it
    cfg["_path"] = path
    return cfg

csv.field_size_limit(1 << 26)                       # a long field must never stop the queue

def read_catalog(path):
    """The catalogue is plain tab-separated text, as catalog.py writes it: no quoting, no escaping (a
    field never contains a tab or a newline), so a value such as the `levels` regex `(\\w+)` reads
    back exactly as written."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    for r in rows:
        for c in CATALOG_COLUMNS: r.setdefault(c, "")
    return rows

def write_catalog(rows, path):
    """Written the way catalog.write_tsv writes it (tabs and newlines inside a value become spaces);
    writing and reading are exact inverses, so a value is unchanged however many batches rewrite the file."""
    cols = list(rows[0].keys())
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write("\t".join(cols) + "\n")
        for r in rows: f.write("\t".join(str(r.get(c, "")).replace("\t", " ").replace("\n", " ").replace("\r", " ") for c in cols) + "\n")
    os.replace(tmp, path)

def batches(rows):
    """OrderedDict batch -> rows, wave/rank order; deferred rows (no wave) and rows without a batch are left out."""
    groups = collections.OrderedDict()
    for r in rows:
        if r.get("batch") and str(r.get("wave", "")).strip():
            groups.setdefault(r["batch"], []).append(r)
    key = lambda item: (min(int(r["wave"]) for r in item[1]), min(int(r["rank"] or 0) for r in item[1]), item[0])
    return collections.OrderedDict(sorted(groups.items(), key=key))

def finished_level(rs):
    """The level a finished batch was done at, or None. A `trial` batch counts as finished at its level in
    development mode and is redone for release by a production run (which sets `done`)."""
    st = {(r.get("status") or "").strip() for r in rs}
    if not st & FINISHED or "" in st: return None     # a row set back to pending (a work quarantined on its own, requeued) makes the batch pending
    e = next(((r.get("effort") or "").strip() for r in rs if (r.get("status") or "").strip() in FINISHED), "")   # a finished row's level: a quarantined row first in the batch carries none
    return e if e in LEVELS else "high"       # rows finished before the effort column existed were full runs

def pass_repos(cfg, effort):
    """The repositories (catalogue `repo` keys) a full pass at `effort` is limited to, from the config's
    `pass_repos`; an empty set means every repository (the Perseus queue's high pass covers canonical-greekLit alone, D33)."""
    return set((cfg.get("pass_repos") or {}).get(effort) or [])

def sample_finished_urns(cfg, rows, effort):
    """The work URNs the sampled passes have finished at `effort` or above: every sample item holding the
    work (every part of a split entry) has a finished run at such a level. A full pass does not run
    these again (the Meditations' high sample before the Perseus queue's high pass, D33); their
    edition sits in the viewer under the sampled level's label."""
    state = read_sample_state(cfg); items = collections.defaultdict(list)
    for entry in cfg.get("sample") or []:
        for name, rs in sample_items(entry, rows, cfg):
            ok = any(v.get("status") in FINISHED and level(e) >= level(effort) for e, v in state.get(name, {}).items())
            for r in rs: items[r["urn"]].append(ok)
    return {u for u, oks in items.items() if all(oks)}

def pending_batches(rows, effort="high", mode="development", repos=None, done=None):
    """[(batch, rows)] pending for a pass at `effort`: not quarantined or stale, not already
    finished at this level or above (in production mode a `trial` result does not count: it is redone for release),
    not made of works a sample run finished at this level or above (`done`, sample_finished_urns),
    and, when `repos` names repositories, of one of them."""
    out = []
    for b, rs in batches(rows).items():
        if repos and (rs[0].get("repo") or "") not in repos: continue
        if done and all(r["urn"] in done for r in rs): continue
        if any((r.get("status") or "").strip() in STOP_STATUSES for r in rs): continue
        done_at = finished_level(rs)
        if done_at is not None and level(done_at) >= level(effort):
            if mode != "production" or all((r.get("status") or "").strip() == "done" for r in rs): continue
        out.append((b, rs))
    return out

def retire_in_kit(d, stage):
    """`kit.py retire --stage <stage>` on work directory `d` (K.retire_stage): the stage's files removed, the run redoes it."""
    K.retire_stage(K.Work(d), stage)

def requeue(cfg, batches, redo=False, stage=None, effort=None, retire=retire_in_kit, last=False):
    """Set quarantined or stale batches back to pending (status and reason cleared; a finished level
    is kept). With `redo`, a finished batch too: its level is cleared (its hours stay and the new run's
    add to them) and the pass runs it again from its files (assembly and export only when the drafts are
    on disk; a chunk whose text a source-adapter fix changed is translated again, the kit retires it when it
    re-chunks), the way a batch an assembly or adapter fix changes is brought up to date. With `stage`
    (needs `redo`) the finished work directory is first set back to before that stage by the kit
    (`kit.py retire --stage`, K.retire_stage: the stage's files and those of the stages after it removed,
    nothing edited), so the run redoes that stage and everything after it with the current code and keeps
    the stages before it; this is how a finished run is brought up to date after a fix to one stage's logic
    (a repair fix: the drafts, reviews and polish stand, repair, names, reports, evaluation and export are
    made again). `effort` limits all of this to the batches and sample levels finished at that level.
    Otherwise queue state only, never a change to a work: the batch is run again through the kit once the
    cause is fixed. The running queue re-reads the catalogue between batches, so the rows are picked up
    without a restart. A redo is not held to the deadline (`pick`): it brings a file the viewer already
    serves up to date, it is not new work the deadline chooses among; the rows carry the reason `redo`
    while pending and a sample level the status `redo`.

    A sample (`sample` entry name) is the same: its quarantined levels are cleared, and with `redo`
    its finished levels are set back (status `redo`, hours kept and added to) and run again from the
    files, the way a finished batch is; a level its shared directory has passed runs afresh in a
    directory of its own (`work_dir`). With `last` (a sample level, needs `redo`) the level is marked to run
    after every other pending sample (`pending_samples`): a redo of a served run under a new rule that must
    not push back the new work ahead of it (the user, 2026-12-09: Iliad scholia volume 1 and the Suda at the end)."""
    if stage and not redo: raise SystemExit("requeue: --stage needs --redo")
    if last and not redo: raise SystemExit("requeue: --last needs --redo")
    at = lambda e: effort is None or (e or "high") == effort            # rows finished before the effort column existed were full runs
    cat = expand(cfg["catalog"]); rows = read_catalog(cat); n = 0; retired = set()
    for r in rows:
        st = (r.get("status") or "").strip()
        if r.get("batch") in batches and (st in STOP_STATUSES or (redo and st in FINISHED and at(r.get("effort")))):
            if st in FINISHED and stage and r["batch"] not in retired:
                retired.add(r["batch"]); _retire(work_dir(r["batch"], r.get("effort") or "high", cfg), stage, retire)
            r["status"] = ""; r["reason"] = REDO_REASON if redo else ""; n += 1
            if redo: r["effort"] = ""
    if n: write_catalog(rows, cat)
    state = read_sample_state(cfg); m = 0
    for name in batches:
        for e, v in list(state.get(name, {}).items()):
            if v.get("status") == "quarantine": del state[name][e]; m += 1
            elif redo and v.get("status") in FINISHED and at(e):
                if stage: _retire(work_dir(name, e, cfg), stage, retire)
                state[name][e] = {"status": "redo", "hours": float(v.get("hours") or 0), **({"last": True} if last else {})}; m += 1
    if m: write_sample_state(cfg, state); samples_md(cfg, rows)
    return n + m

def finished_runs(cfg, rows, names=None, effort=None):
    """[(name, effort, rows)] of every finished batch (its finished level) and every finished sample level,
    limited to `names` and `effort` when given; the units `reexport` works on."""
    out = []
    for b, rs in batches(rows).items():
        e = finished_level(rs)
        if e and (not names or b in names) and (not effort or e == effort): out.append((b, e, rs))
    state = read_sample_state(cfg)
    for entry in cfg["sample"]:
        for name, rs in sample_items(entry, rows, cfg):
            for e, v in state.get(name, {}).items():
                if v.get("status") in FINISHED and (not names or name in names) and (not effort or e == effort): out.append((name, e, rs))
    return out

def reexport(cfg, names=None, effort=None, runner=None, log=print, refresh=None, defer=False):
    """Bring the served translation files of finished runs up to date after a change to the exporter or
    the reports (the header's quality note, the library description): for every finished batch and sample
    level (or the named ones, or one level), in its work directory, `kit.py assemble` (the reports and
    quality.json from the files as they are) then `kit.py export` under the level's label, and one viewer
    refresh for everything re-exported. No translation changes and no model runs; a work directory the
    queue no longer has is reported and skipped. Returns the number of runs re-exported. `defer`
    (`--defer-refresh`): no refresh now; the re-exported URNs are written to the pending file with their
    levels and ride along with the running queue's next refresh (pending_refresh), so a re-export is safe
    while a queue works: its refresh would otherwise restart the viewer and build PDFs under the queue's."""
    rows = read_catalog(expand(cfg["catalog"])); n = 0; urns = []; levels = {}
    for name, e, rs in finished_runs(cfg, rows, names, effort):
        d = work_dir(name, e, cfg)
        if not os.path.exists(f"{d}/work.json") or not os.path.exists(f"{d}/chunks.json"):
            log(f"{name} ({e}): no work directory with chunks at {d}; not re-exported"); continue
        repo = expand(cfg["repos"][rs[0]["repo"]])
        wj = read_json(f"{d}/work.json")
        if record_gate(wj, cfg): write_json(f"{d}/work.json", wj)
        try:
            run_step("assemble", ["python3", "kit.py", "assemble", "--work", d], d, log, runner)
            run_step("export", ["python3", "kit.py", "export", "--work", d, "--into", repo, "--label", export_label(cfg, e)], d, log, runner)
        except BatchFailed as ex:
            log(f"{name} ({e}): re-export failed: {ex}"); continue
        urns += exported_urns(d); n += 1; levels.update({u: e for u in exported_urns(d)})
        log(f"{name} ({e}): re-exported from {d}")
    if urns and defer:
        pend = pending_refresh(cfg); pend.update(levels); write_json(pending_path(cfg), pend)
        log(f"viewer: refresh deferred; {len(pend)} URN(s) ride along with the queue's next refresh ({pending_path(cfg)})")
    elif urns: log("viewer: " + (refresh or viewer_refresh)(sorted(set(urns)), cfg, log))
    return n

def audit(cfg, names=None, effort=None, runner=None, log=print, refresh=None):
    """The independent reading (`kit.py retest`, kit.retest) for every finished reviewed run (every level but
    low) that has none of its current text, or for the named runs: in its work directory the reading, then
    `kit.py assemble` and `kit.py export`, the gate on the reading (RESULTS.md; a sampled run's verdict and
    note in the sample state, its hours added), and one viewer refresh for everything re-exported. Prints,
    after each work, the works and words left and the hour the audit ends at the slowest pace measured so
    far (the worst reasonable case). A STOP file ends it between works. Returns the number of runs read."""
    rows = read_catalog(expand(cfg["catalog"])); todo = []
    for name, e, rs in finished_runs(cfg, rows, names, effort):
        if e == "low": continue
        d = work_dir(name, e, cfg)
        if not os.path.exists(f"{d}/work.json") or not os.path.exists(f"{d}/chunks.json"):
            log(f"{name} ({e}): no work directory with chunks at {d}; not read"); continue
        if names or current_reading(d) is None: todo.append((name, e, rs, d))
    words = {d: sum(c.get("words", 0) for c in read_json(f"{d}/chunks.json")) for *_, d in todo}
    log(f"audit: {len(todo)} run(s) to read, {sum(words.values()):,} source words")
    n = 0; urns = []; slowest = 0.0
    for i, (name, e, rs, d) in enumerate(todo):
        if stop_requested(cfg): log("STOP file found; the audit ends between works (the file is consumed)"); break
        t1 = time.time(); repo = expand(cfg["repos"][rs[0]["repo"]])
        wj = read_json(f"{d}/work.json")
        if record_gate(wj, cfg): write_json(f"{d}/work.json", wj)
        try:
            run_step("retest", ["python3", "kit.py", "retest", "--work", d], d, log, runner)
            run_step("assemble", ["python3", "kit.py", "assemble", "--work", d], d, log, runner)
            run_step("export", ["python3", "kit.py", "export", "--work", d, "--into", repo, "--label", export_label(cfg, e)], d, log, runner)
        except BatchFailed as ex:
            log(f"{name} ({e}): audit failed: {ex}"); continue
        hours = (time.time() - t1) / 3600
        ok, why, *_ = results_md(d, name, rs, cfg, f"re-exported into {repo} after the independent reading; awaiting the user's commit", "pending", batch_hours(name, rs, cfg) + hours)
        state = read_sample_state(cfg)
        if e in state.get(name, {}):
            v = state[name][e]; v.update({"gate": "pass" if ok else "FAIL", "note": "; ".join(why)[:300], "hours": round(float(v.get("hours") or 0) + hours, 2)})
            write_sample_state(cfg, state)
        urns += exported_urns(d); n += 1
        slowest = max(slowest, hours / max(1, words[d]))
        left = [x for x in todo[i + 1:]]; left_w = sum(words[x[3]] for x in left); eta_h = left_w * slowest
        log(f"{name} ({e}): read in {hours:.2f} h, gate {'pass' if ok else 'FAIL'}" + (f" ({'; '.join(why)})" if why else "")
            + f"; {len(left)} run(s), {left_w:,} words left: about {eta_h:.1f} h at the slowest pace so far, ending by {time.strftime('%F %H:%M', time.localtime(time.time() + eta_h * 3600))}")
    if urns: log("viewer: " + (refresh or viewer_refresh)(sorted(set(urns)), cfg, log))
    samples_md(cfg, rows)
    return n

def set_reference(cfg, work):
    """The gate's reference from the reference run's independent reading: the rate of open all-reviewer issues
    per 1,000 source words in the second reading of `work` (out/retest.json, current for its text), written to
    the queue config's `gate` as open_33_per_1000_words with basis "independent" and the provenance, which the
    exporter needs before it gives any relative score (export.quality_summary) and the gate before it judges a
    reading (gate). The record also goes into the reference work's own work.json (`queue.gate`, record_gate),
    so that its export scores it against itself (1.00 by definition). Returns the gate record."""
    r = current_reading(work)
    if r is None: raise SystemExit(f"{work} has no independent reading of its current text (run `kit.py retest --work {work}` first)")
    if not r["all_reviewers"]["second"]: raise SystemExit(f"{work}: the reading found no open all-reviewer issue; a zero rate is no reference")
    rate = round(r["all_reviewers"]["second"] * 1000 / r["source_words"], 3)
    g = dict(cfg["gate"], open_33_per_1000_words=rate, basis="independent",
             reference=f"independent reading of {work}: {r['all_reviewers']['second']} open all-reviewer issues in {r['source_words']:,} source words ({time.strftime('%F')})")
    raw = read_json(cfg["_path"]) if os.path.exists(cfg["_path"]) else {}
    raw["gate"] = g; write_json(cfg["_path"], raw, indent=2)
    cfg["gate"] = g
    wp = f"{work}/work.json"
    if os.path.exists(wp):
        wj = read_json(wp)
        if record_gate(wj, cfg): write_json(wp, wj)
    return g

def _retire(d, stage, retire):
    if os.path.exists(f"{d}/work.json"): retire(d, stage); print(f"{d}: set back to before {stage}")
    else: print(f"{d}: no work directory to set back (nothing to retire)")

def record_sample(state, batch, effort, status, note, hours, left_out):
    """The sample's entry for a finished level. The hours of a run set back with `requeue --redo`
    (status `redo`) are kept and the new run's added, so the measured pace stays a worst case."""
    prev = state.get(batch, {}).get(effort, {})
    carried = float(prev.get("hours") or 0) if prev.get("status") == "redo" else 0.0
    state.setdefault(batch, {})[effort] = {"status": status, "note": "; ".join(filter(None, [note] + list(left_out.values())))[:300],
                                            "gate": ("pass" if not note else "FAIL") if status in FINISHED else "",   # note = the gate's reasons
                                            "hours": round(hours + carried, 2), "finished": time.strftime("%F %H:%M")}
    return state

def samples_md(cfg, rows):
    """SAMPLES.md beside QUEUE.md: the current state of the sampled passes. One row per sample and
    level (status, gate verdict, wall hours, pace, finish time, the gate's reasons), the pace per
    level, and the pending runs in queue order with the hour each would end at the worst-case pace
    and whether that is before the deadline (an item that would not fit is skipped and the next one
    tried, as `pick` does). Written whenever a sampled run finishes or is set back and by `estimate`;
    QUEUE.md is the log, this is the state."""
    if not cfg.get("sample"): return None
    state = read_sample_state(cfg); pc, src = pace(cfg, rows); dl = deadline_epoch(cfg); g = cfg["gate"]
    def verdict(v, st):                              # a record written before the gate field existed: its note holds the gate's reasons
        if v.get("gate") or st not in FINISHED: return v.get("gate", "")
        return "FAIL" if GATE_REASON.search(v.get("note") or "") else "pass"
    L = [f"# Sampled passes: {', '.join(cfg['sample_passes'])} (state at {time.strftime('%F %H:%M')})", "",
         "Written by the queue whenever a sampled run finishes or is set back, and by `estimate`; QUEUE.md is the log, this is the state. "
         f"Gate: the final text beats every draft (sign test p < {g['p_max']}) and open 3/3 issues are at most {g['open_33_per_1000_words']} per 1,000 Greek words; "
         "a failing run is exported all the same under its level's label. `kit.py queue requeue <sample> [--redo [--stage repair]] [--effort L]` sets a level back.", "",
         "| sample | why | Greek words | level | status | gate | hours | words/h | finished | note |", "|---|---|---|---|---|---|---|---|---|---|"]
    now = time.time()
    for entry in cfg["sample"]:
        items = sample_items(entry, rows, cfg) or [(entry["name"], [])]
        for name, rs in items:
            w = sum(int(r["greek_words"] or 0) for r in rs); nb = not_before(rs)
            for e in sample_levels(entry, cfg):
                v = state.get(name, {}).get(e, {})
                st = v.get("status") or ("pending" if rs else "waits for its batch (row quarantined or stale)")
                if not v.get("status") and nb and now < nb: st = f"not before {time.strftime('%F %H:%M', time.localtime(nb))} (exempt from the deadline)"
                h = float(v.get("hours") or 0)
                L.append(f"| {name} | {entry.get('why', '')} | {w:,} | {e} | {st} | {verdict(v, st)} | {f'{h:.1f}' if h else ''} | "
                         f"{f'{w / h:,.0f}' if h and st in FINISHED else ''} | {v.get('finished', '')} | {(v.get('note') or '').replace('|', '/')} |")
    sl = slowest_pace(rows, cfg)
    L += ["", "Pace (Greek words per hour): " + "; ".join(f"{e} {pc[e]:,.0f} ({src[e]})" for e in LEVELS)
          + (("; slowest finished run: " + ", ".join(f"{e} {sl[e]:,.0f}" for e in LEVELS if e in sl)) if sl else "")
          + ". The pending table uses the slowest of the measured average, the planning pace and the slowest run.", ""]
    pend = pending_samples(cfg, rows, state)
    if pend:
        L += [f"## Pending, in queue order (hours at the worst-case pace; deadline {cfg.get('deadline') or 'none'})", "",
              "| sample | level | hours | would end | before the deadline |", "|---|---|---|---|---|"]
        t = time.time()
        for e, name, rs in pend:
            h = worst_hours(cfg, rows, e, rs); nb = not_before(rs); start = max(t, nb or 0); end = start + 3600 * h
            fits = bool(nb) or not dl or end <= dl
            why = "exempt (not_before)" if nb else "yes" if fits else "no: skipped unless the pace or the deadline changes"
            L.append(f"| {name} | {e} | {h:.1f} | {time.strftime('%F %H:%M', time.localtime(end))} | {why} |")
            if fits: t = end
    else: L += ["Nothing pending."]
    p = expand(cfg["queue_md"]).replace("QUEUE.md", "SAMPLES.md"); write_text(p, "\n".join(L) + "\n"); return p

def set_status(rows, batch, status, reason="", effort=None, hours=None, urns=None):
    """The batch's rows, or with `urns` just those works (a batch whose works end in different states)."""
    for r in rows:
        if r["urn"] in urns if urns is not None else r.get("batch") == batch:
            r["status"] = status
            r["reason"] = reason.replace("\t", " ").replace("\n", " ")[:300]
            if effort is not None: r["effort"] = effort
            if hours is not None: r["hours"] = f"{float(r.get('hours') or 0) + hours:.2f}"     # all of the batch's runs: a resume after a quarantine adds to them


# ====================================================================== sampled passes, deadline, stop request
def sample_state_path(cfg): return expand(cfg["queue_md"]).replace("QUEUE.md", "sample_state.json")

def read_sample_state(cfg):
    p = sample_state_path(cfg); return read_json(p) if os.path.exists(p) else {}

def write_sample_state(cfg, state): write_json(sample_state_path(cfg), state, indent=1)

def sample_rows(entry, rows):
    """The catalogue rows of a sample entry in catalogue order, or [] while a URN is unknown or its
    row is quarantined or stale (the sample waits for the batch's fix and requeue)."""
    by = {r["urn"]: r for r in rows}
    rs = [by.get(u) for u in entry["urns"]]
    if not rs or any(r is None or (r.get("status") or "").strip() in STOP_STATUSES for r in rs): return []
    return sorted(rs, key=rows.index)

_PARTS = {}                                              # (edition path, mtime) -> [(ref, Greek words)]: a work is read once per change

def work_parts(rows, cfg, lvl):
    """The parts of a work at citation level `lvl`, in text order, as [(ref, Greek words)]: the distinct
    first `lvl` components of the cited blocks' references over the rows' edition files (the catalogue's
    files), words counted on the blocks the fetch keeps for `--range ref` (the same rule, so the input
    check's word count agrees). Text above any citation belongs to no part and is not translated by one.
    Numbered parts come in their natural order, whatever the order of the files that hold them."""
    import sources
    repo = expand(cfg["repos"][rows[0]["repo"]]); parts = collections.OrderedDict()
    for r in rows:
        for urn in edition_urns(r):
            for f in sources._urn_files(repo, urn):
                key = (f, os.path.getmtime(f))
                if key not in _PARTS:
                    blocks = sources.TEIEdition(f).blocks(); found = collections.OrderedDict()
                    for b in blocks:
                        if b[2]: found.setdefault(".".join(b[2].split(".")[:lvl]), 0)
                    for ref in found: found[ref] = sum(len(GREEK_WORD.findall(b[1])) for b in sources._apply_range(blocks, ref))
                    _PARTS[key] = list(found.items())
                for ref, w in _PARTS[key]: parts[ref] = parts.get(ref, 0) + w
    out = list(parts.items())
    if out and all(re.match(r"\d", ref) for ref, _ in out):          # a work in several files (Diodorus: books 11–17, 1–5, 18–20 in three
        out.sort(key=lambda it: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", it[0]) if x])   # Perseus files) runs in the books' order
    return out

def sample_items(entry, rows, cfg):
    """The runs of a sample entry: [(name, rows)], one per entry, or one per part for an entry with
    `split_level` (name `<entry>-<ref>`, rows copied with the part's words and `_range`). An entry's
    `not_before` is carried on the rows (`_not_before`, epoch) for `pick` and the tables."""
    rs = sample_rows(entry, rows)
    if not rs: return []
    nb = when_epoch(entry.get("not_before"), "not_before")
    extra = {"_not_before": nb} if nb else {}
    if not entry.get("split_level"): return [(entry["name"], [{**r, **extra} for r in rs])] if extra else [(entry["name"], rs)]
    out = []
    for ref, words in work_parts(rs, cfg, int(entry["split_level"])):
        out.append((f"{entry['name']}-{ref}", [{**r, "greek_words": str(words if r is rs[0] else 0), "_range": ref, **extra} for r in rs]))
    return out

def sample_levels(entry, cfg): return entry.get("levels") or cfg["sample_passes"]

def pending_samples(cfg, rows, state):
    """[(effort, name, rows)] of the sampled passes still to run, work-major: every sampled level of
    the first entry (every part of a split entry) before the next entry, so a sample finished at every
    level exists as early as possible when the deadline cuts the list. A quarantined sample waits for
    `requeue <name>`. An item not yet due (`not_before`) is listed; `pick` leaves it until its time. A
    level set back with `requeue --redo --last` comes after every other pending sample, in list order."""
    out = []
    for entry in cfg["sample"]:
        for name, rs in sample_items(entry, rows, cfg):
            for e in sample_levels(entry, cfg):
                st = state.get(name, {}).get(e, {}).get("status", "")
                if st in FINISHED or st == "quarantine": continue
                out.append((e, name, rs))
    last = lambda item: bool(state.get(item[1], {}).get(item[0], {}).get("last"))
    return [i for i in out if not last(i)] + [i for i in out if last(i)]

def when_epoch(d, what="deadline"):
    if not d: return None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try: return time.mktime(time.strptime(d, fmt))
        except ValueError: pass
    raise SystemExit(f"{what} {d!r} is not YYYY-MM-DD or YYYY-MM-DDTHH:MM")

def deadline_epoch(cfg): return when_epoch(cfg.get("deadline"))

def not_before(brows): return (brows[0].get("_not_before") or None) if brows else None
def is_redo(brows, state=None, name=None, effort=None):
    """A pending batch set back with `requeue --redo` (its rows' reason), or a sample level in state `redo`."""
    if any((r.get("status") or "").strip() == "" and (r.get("reason") or "").strip() == REDO_REASON for r in brows): return True
    return bool(state and name and (state.get(name, {}).get(effort) or {}).get("status") == "redo")

def worst_hours(cfg, rows, effort, brows):
    """Hours a batch needs at the slowest of the measured average, the planning pace and the slowest
    finished run at that level: the deadline check and the pending table are a worst reasonable case,
    like every estimate here, and one slow run (verse at high) sets the pace for what follows."""
    pc, _ = pace(cfg, rows); slowest = slowest_pace(rows, cfg).get(effort)
    slow = min(pc[effort], cfg["pace_words_per_hour"][effort], slowest or pc[effort])
    return sum(int(r["greek_words"] or 0) for r in brows) / slow

def candidates(cfg, rows, state):
    """Everything pending in queue order: the full passes (pass-major, wave/rank order within a pass),
    then the sampled passes (work-major); `sample_order: "first"` puts the sampled passes before the full
    ones. Items: (effort, name, rows, kind) with kind `batch` or `sample`."""
    batches, samples = [], [(e, n, rs, "sample") for e, n, rs in pending_samples(cfg, rows, state)]
    for e in (cfg["passes"] or [cfg["effort"]]):
        batches += [(e, b, rs, "batch") for b, rs in pending_batches(rows, e, cfg["mode"], pass_repos(cfg, e), sample_finished_urns(cfg, rows, e))]
    return samples + batches if cfg.get("sample_order") == "first" else batches + samples

def pick(cfg, rows, state, now=None):
    """(the first candidate that finishes before the deadline or None, [(name, effort, hours) skipped]).
    An item with `not_before` is not picked before its time and is not held to the deadline: it is the
    work for after the deadline. `waiting_until` says when the first such item is due. A redo (`is_redo`:
    a batch or sample level set back with `requeue --redo`) is not held to it either: it brings a served
    file up to date and runs whenever its turn comes."""
    dl = deadline_epoch(cfg); now = time.time() if now is None else now; skipped = []
    for e, b, rs, kind in candidates(cfg, rows, state):
        nb = not_before(rs)
        if nb and now < nb: continue
        h = worst_hours(cfg, rows, e, rs)
        if dl and not nb and not is_redo(rs, state, b, e) and now + 3600 * h > dl: skipped.append((b, e, h)); continue
        return (e, b, rs, kind), skipped
    return None, skipped

def waiting_until(cfg, rows, state, now=None):
    """The earliest `not_before` of the pending items not yet due, or None."""
    now = time.time() if now is None else now
    due = [not_before(rs) for e, b, rs, kind in candidates(cfg, rows, state) if not_before(rs) and now < not_before(rs)]
    return min(due) if due else None

def stop_after_hit(cfg, batch, rows, state, effort=None):
    """The `stop_after` entry the just-finished `batch` completes, or None: the entry is the batch's
    name (for a split sample, one part's name `<entry>-<ref>` stops the queue after that part), or
    the name of a sample entry (a split one runs part by part) of which no run is pending any more; or `pass:<effort>`, hit when a batch of that full pass finishes and none of it is pending (the OGA set's low pass before its samples, 4.10). A quarantined part counts as finished here: it waits for a human's requeue,
    and the queue would otherwise have nothing to run; the QUEUE.md note counts such parts, so the
    hand-over is visible as one over quarantined work. Names are matched whole or as `<name>-…`."""
    for name in cfg.get("stop_after") or []:
        if batch == name: return name
        if name == f"pass:{effort}" and not pending_batches(rows, effort, cfg["mode"], pass_repos(cfg, effort), sample_finished_urns(cfg, rows, effort)): return name     # the full pass at that effort has no batch left
        if batch.startswith(name + "-") and not any(n == name or n.startswith(name + "-") for e, n, rs in pending_samples(cfg, rows, state)):
            return name
    return None

def quarantined_parts(cfg, name, rows, state):
    """The runs of the sample entry `name` (or the batch) whose state is `quarantine`."""
    out = []
    for entry in cfg["sample"]:
        if entry["name"] != name: continue
        for n, rs in sample_items(entry, rows, cfg):
            for e in sample_levels(entry, cfg):
                if state.get(n, {}).get(e, {}).get("status") == "quarantine": out.append(f"{n} ({e})")
    out += [f"{name} ({r.get('effort') or '?'})" for r in rows if r.get("batch") == name and r.get("status") == "quarantine"][:1]
    return out

def stop_file(cfg): return expand(cfg["queue_md"]).replace("QUEUE.md", "STOP")

def stop_requested(cfg):
    """A STOP file beside QUEUE.md asks the queue to exit between batches (the running kit stage is
    never interrupted); the file is removed so the next start runs."""
    p = stop_file(cfg)
    if not os.path.exists(p): return False
    os.remove(p); return True

def code_stamp(paths=None):
    """Modification times of the queue's own code: runqueue.py and the kit modules it imports. The
    stages (sources.py, kit.py as a subprocess) take new code by themselves at the next batch; this
    process would otherwise keep yesterday's rules until someone restarts it."""
    paths = paths or [os.path.abspath(sys.modules[m].__file__) for m in (__name__, "kit", "util")]
    return {p: os.path.getmtime(p) for p in paths}

def code_changed(stamp):
    """Files of `stamp` edited since it was taken: (fresh, broken) — those that compile and those that do
    not. The queue restarts in place on `fresh` and runs on with the loaded code while `broken` is
    non-empty, so a half-saved edit never takes a running queue down."""
    fresh, broken = [], []
    for p, t in stamp.items():
        if not os.path.exists(p) or os.path.getmtime(p) == t: continue
        try: compile(open(p, encoding="utf-8").read(), p, "exec"); fresh.append(p)
        except SyntaxError: broken.append(p)
    return fresh, broken

def restart_in_place():
    """Replace this process by a fresh `python3 runqueue.py <same arguments>`: same PID, so the lock
    file stays valid, and the same group context (the launcher's `sg docker`)."""
    sys.stdout.flush(); sys.stderr.flush()
    os.execv(sys.executable, [sys.executable, os.path.abspath(sys.argv[0])] + sys.argv[1:])

def export_label(cfg, effort):
    """The edition label a pass exports under: `export.label`, unless `export.label_by_effort` names one
    for the level, so a sampled medium or high edition sits beside the low one instead of replacing it."""
    return (cfg["export"].get("label_by_effort") or {}).get(effort) or cfg["export"]["label"]

CODE = code_stamp()                                      # taken at start; compared between batches


# ====================================================================== work generation
def work_dir(batch, effort, cfg):
    """Medium and high share a directory (high resumes from medium's files); low is kept apart because
    its drafts are made without a glossary and would otherwise be reused by a higher pass. A level the
    shared directory has already passed (its work.json effort is higher, the high run having resumed
    from the medium drafts) gets a directory of its own, `<batch>-<level>`, and runs from scratch: a
    run below the directory's level could only export the higher text under the lower label."""
    base = os.path.join(expand(cfg["works_dir"]), batch)
    if effort == "low": return base + "-low"
    wj = f"{base}/work.json"
    if os.path.exists(wj) and level(read_json(wj).get("effort") or effort) > level(effort): return f"{base}-{effort}"
    return base

def edition_urns(row):
    """The edition URNs of the files the catalogue chose for a work (its `files` column), so fetch
    delivers exactly the text the catalogue counted: a work with an alternative edition file beside
    its main one (Eusebius tlg2018.tlg009: `1st1K-grc1` and `opp-grc1`, the catalogue keeps the
    longer) is fetched once, not twice. A row without a parsable file list keeps its own URN."""
    urn = row["urn"]; parts = urn.split(":")[-1].split(".")
    out = []
    for f in (row.get("files") or "").split(";"):
        m = re.match(r"^([^.:]+)\.([^.:]+)\.([^.:]+)\.xml(?::|$)", f.strip())
        if m and len(parts) == 2 and (m.group(1), m.group(2)) == (parts[0], parts[1]): out.append(f"{urn}.{m.group(3)}")
    return out or [urn]

def failing_editions(units, rows, per_work):
    """Of the works that fail the input checks, those with several edition files whose failing units and
    editions are some of them, not all: {work URN: ([edition URNs left out], [reasons])}. The other
    editions carry the work (Aristotle's *Athenaion Politeia* in First1K: the text in one file, a second
    file of testimonia with the editor's Latin between the Greek quotations and OCR-broken variant
    parentheses, 971 of 18,489 words); the words of a file left out come off the row's count
    (`without_editions`). A work with one edition file, or failing in every file, is quarantined whole."""
    unit_ed = {u["id"]: ":".join(str(u.get("source", "")).split(":")[:4]) for u in units}
    out = {}
    for r in rows:
        whys = per_work.get(r["urn"])
        if not whys: continue
        eds = edition_urns(r)
        if len(eds) < 2: continue
        bad = {unit_ed.get(why.split(": ", 1)[0]) or (why.split(": ", 1)[0] if why.startswith("urn:") else None) for why in whys}
        if None in bad or not bad < set(eds): continue
        out[r["urn"]] = (sorted(bad), whys)
    return out

def rows_as_run(rows, source_urns):
    """The catalogue rows as the work directory runs them, and a note per work changed. A work whose
    earlier run took an alternative edition in place of the catalogue's files (`work.json` names that
    edition and none of the row's files) is checked against that edition's count and file, not the
    catalogue's choice, so a redo of the finished work (title, repair; Babrius, 2026-12-19) is not
    quarantined for a word count the catalogue never had for it. A row whose files the work has, or
    that the work has no edition of yet, is returned as it is."""
    have = set(source_urns or []); out, notes = [], {}
    for r in rows:
        alt, chosen = r, None
        if have and not any(u in have for u in edition_urns(r)):
            while alt is not None and not any(u in have for u in edition_urns(alt)): alt = with_alternative(alt)
            chosen = alt
        if chosen is None: out.append(r); continue
        out.append(chosen)
        notes[r["urn"]] = f"edition {chosen['files'].split('.xml')[0].split('.')[-1]} in place of {', '.join(e.split('.')[-1] for e in edition_urns(r))}, taken in an earlier run"
    return out, notes

def without_editions(row, dropped):
    """The row as the batch runs it when edition files are left out: `files` without them, `greek_words`
    less their words (the `files` column holds name:words:sha12 per file), so the word-count check and
    `edition_urns` follow the files the work still has. The catalogue itself is not changed."""
    keep, lost = [], 0
    for item in filter(None, (row.get("files") or "").split(";")):
        name, words, _ = item.rsplit(":", 2)
        m = re.match(r"^([^.:]+)\.([^.:]+)\.([^.:]+)\.xml$", name.strip())
        if m and f"{row['urn']}.{m.group(3)}" in dropped: lost += int(words or 0)
        else: keep.append(item)
    return {**row, "files": ";".join(keep), "greek_words": str(max(0, int(row["greek_words"] or 0) - lost))}

def with_alternative(row):
    """The row as the batch runs it with the next alternative edition file the catalogue lists
    (`alternatives`: the shorter editions of the work it did not choose, longest first) in place of its
    files: `files` and `greek_words` are the alternative's, `alternatives` the rest; None when none is
    left. The catalogue itself is not changed."""
    alts = [a for a in (row.get("alternatives") or "").split(";") if a.strip()]
    if not alts: return None
    _, words, _ = alts[0].rsplit(":", 2)
    return {**row, "files": alts[0], "greek_words": words, "alternatives": ";".join(alts[1:])}


def work_config(batch, rows, cfg, effort="high"):
    """work.json for a batch, from the catalogue alone: no template is edited by a person."""
    repo_key = rows[0]["repo"]
    repo = cfg["repos"].get(repo_key)
    if not repo: raise SystemExit(f"{batch}: no repo path for {repo_key!r} in the queue config")
    genres = collections.Counter(r["genre"] for r in rows)
    genre = genres.most_common(1)[0][0]
    author = rows[0]["author"]
    title = rows[0]["title"] if len(rows) == 1 else f"{len(rows)} works"
    words = sum(int(r["greek_words"] or 0) for r in rows)
    w = {
        "title": title, "author": author,
        "source_lang": "grc", "source_lang_name": "Greek", "target_lang_name": "English",
        "source": {"adapter": "cts", "repo": expand(repo), "urns": [u for r in rows for u in edition_urns(r)], "keep_del": False},
        "cite_marks": ["⟦", "⟧"], "heading_marker": "⟦#⟧",
        "chunk": {"target_words": cfg["chunk_target_words"]}, "ollama_options": dict(cfg["ollama_options"]),
        "output_name": f"{batch}_en.md",
        "mode": cfg["mode"], "effort": effort,
        "queue": {"batch": batch, "wave": int(rows[0]["wave"]), "rank": int(rows[0]["rank"] or 0), "genre": genre,
                  "repo": repo_key, "catalog_words": words, "generated": time.strftime("%Y-%m-%d"),
                  "gate": dict(cfg["gate"])},          # the reference the exporter's quality note scores against (export.quality_note_xml)
    }
    if rows[0].get("_range"): w["source"]["range"] = rows[0]["_range"]        # one part of a split sample: the fetch keeps that range
    if genre in cfg["registers"]: w["register"] = cfg["registers"][genre]
    if genre == "entries": w["entries"] = True        # scholia, commentaries keyed to a text, lexica: headwords stay in Greek (kit.py entry_rules; the kit also detects the shape itself)
    if cfg.get("models"): w["models"] = json.loads(json.dumps(cfg["models"]))   # another set of models for the whole pass (docs/REPRODUCING_GREEK.md)
    return w

def work_urn(urn):
    """urn:cts:greekLit:tlg9999.tlg001.perseus-grc2 -> urn:cts:greekLit:tlg9999.tlg001 (a work or textgroup URN is itself)."""
    p = urn.split(":")
    return ":".join(p[:3] + [".".join(p[3].split(".")[:2])]) if len(p) > 3 else urn

def snapshot_level(d, effort):
    """Keep a finished level's reports under `levels/<effort>/` before a higher level resumes in the
    same directory and rewrites them: RESULTS.md and the files of out/ except the drafts, which the
    higher level reuses unchanged. The medium and high results of a sampled work are compared later."""
    keep = f"{d}/levels/{effort}"; os.makedirs(f"{keep}/out", exist_ok=True)
    shutil.copy2(f"{d}/RESULTS.md", keep)
    for n in os.listdir(f"{d}/out") if os.path.isdir(f"{d}/out") else []:
        if not n.startswith("draft_") and os.path.isfile(f"{d}/out/{n}"): shutil.copy2(f"{d}/out/{n}", f"{keep}/out/{n}")
    return keep

def record_gate(wj, cfg):
    """The queue's gate reference goes into the work's config (`queue.gate`), where the exporter's quality
    note reads the reference rate its relative score divides by (export.quality_summary); a work made
    before the reference was recorded gets it when resumed or re-exported. Returns whether wj changed."""
    if (wj.get("queue") or {}).get("gate") == cfg["gate"]: return False
    wj.setdefault("queue", {})["gate"] = dict(cfg["gate"]); return True

def ensure_work(batch, rows, cfg, log, effort="high"):
    """The work directory for this batch and pass. An existing work is resumed; its effort is raised
    to the pass's level (never lowered: a work already at a higher level keeps its files and stages)."""
    d = work_dir(batch, effort, cfg)
    f = f"{d}/work.json"
    if os.path.exists(f):
        old = read_json(f)
        if (old.get("queue") or {}).get("batch") != batch:
            raise SystemExit(f"{d} exists but was not made by the queue for {batch}; move it away")
        prev = old.get("effort", "high")
        new_effort = max(prev, effort, key=level)
        changed = old.get("mode") != cfg["mode"] or prev != new_effort
        if level(new_effort) > level(prev) and os.path.exists(f"{d}/RESULTS.md"):
            keep = snapshot_level(d, prev)
            log(f"{batch}: the reports of effort {prev} are kept in {keep} before the run resumes at {new_effort}")
        old["mode"] = cfg["mode"]; old["effort"] = new_effort                  # the mode and level of the run that finishes it
        changed = record_gate(old, cfg) or changed
        fresh_rules = work_config(batch, rows, cfg, new_effort)
        for k in ("register", "entries"):                                        # the genre's rules follow the catalogue and the config, so a rule
            if fresh_rules.get(k) != old.get(k):                                 # added after the work was made reaches its next run (kit.py entry_rules)
                if k in fresh_rules: old[k] = fresh_rules[k]
                else: old.pop(k, None)
                changed = True; log(f"{batch}: {k} set to {fresh_rules.get(k)!r} from the catalogue's genre")
        if not os.path.exists(f"{d}/chunks.json"):                            # not chunked yet: the source follows the catalogue
            fresh = work_config(batch, rows, cfg, new_effort)["source"]        # (a requeue after a fetch fix must fetch afresh)
            if any(old.get("source", {}).get(k) != v for k, v in fresh.items()):
                old["source"] = fresh; changed = True; log(f"{batch}: source taken afresh from the catalogue ({', '.join(fresh['urns'])})")
        else:                                                                 # chunked: a work quarantined on its own and set back to pending
            have = list(old.get("source", {}).get("urns") or [])              # returns after the editions already drafted, so units and
            want = work_config(batch, rows, cfg, new_effort)["source"]["urns"]   # chunks keep their ids; a work already fetched by its
            covered = lambda u, among: any(work_urn(h) == work_urn(u) or u.startswith(h + ".") for h in among)   # own URN is not added again
            add = [u for u in want if not covered(u, have)]
            drop = [u for u in have if not covered(u, want)]                  # an edition the catalogue has since given to another batch (its
            if add or drop:                                                   # batch split is remade with the catalogue): fetched here, its words
                old["source"]["urns"] = [u for u in have if u not in drop] + add; changed = True   # would be counted against this batch's rows
                if add: log(f"{batch}: {len(add)} edition(s) the catalogue lists and the work lacks are appended to its source ({', '.join(add)})")
                if drop: log(f"{batch}: {len(drop)} edition(s) the catalogue no longer lists for this batch are dropped from its source ({', '.join(drop)})")
        if changed: write_json(f, old)
        log(f"{batch}: resuming in {d} at effort {new_effort}")
        return d, new_effort
    os.makedirs(d, exist_ok=True); write_json(f, work_config(batch, rows, cfg, effort)); log(f"{batch}: work.json written in {d} (effort {effort})")
    return d, effort


# ====================================================================== input checks
def catalog_file_mismatch(rows, cfg):
    """Edition files whose checksum differs from the catalogue's `files` column (name:words:sha12)."""
    bad = []
    for r in rows:
        repo = expand(cfg["repos"][r["repo"]])
        tg, wk = r["urn"].split(":")[-1].split(".")[:2]
        for item in filter(None, r["files"].split(";")):
            name, _, sha12 = item.rsplit(":", 2)
            p = os.path.join(repo, "data", tg, wk, name)
            if not os.path.exists(p): bad.append(f"{name} missing"); continue
            if hashlib.sha256(open(p, "rb").read()).hexdigest()[:12] != sha12: bad.append(f"{name} changed")
    return bad

def input_checks(units, rows, cfg):
    """Reasons to quarantine a fetched batch (GREEK_PLAN 4.11); [] when the input is clean.
    Replaces the 'read the unit list' step of NEW_WORK, which the queue cannot do. The Greek-word
    minimum holds an edition back only when its count falls short of the catalogue's (`genuinely_short`)."""
    ic = cfg["input_checks"]; reasons = []; hashes = set(); greek_total = 0; cited = False
    per_edition = collections.Counter()                  # the minimum applies to an edition, not to a unit: the
    for u in units:                                      # last unit of a work is as short as the work's tail
        text = "\n".join(b[1] for b in u["blocks"])
        h = hashlib.sha256(text.encode()).hexdigest()
        if h in hashes: reasons.append(f"{u['id']}: duplicate unit")
        hashes.add(h)
        g = len(GREEK_WORD.findall(text))
        own = [b for b in u["blocks"] if not (len(b) > 3 and not GREEK_WORD.search(b[1]))]   # a block the encoder tagged as another language throughout (xml:lang; "Eustathius in Iliadem 4. 17" above a Life of Homer) is deliberate: neither its words nor its digits are a leaking apparatus
        rest = "\n".join(b[1] for b in own); dg = len(DIGITS.findall(ADDRESS_RUN.sub(" ", rest)))   # line addresses of a commentary are not digit leaks
        la = max(0, len(LATIN_WORD.findall(rest)) - sum(b[3] for b in own if len(b) > 3))   # so are the words tagged inside a Greek block
        greek_total += g; per_edition[str(u.get("source", "")).rsplit(":", 1)[0]] += g
        toks = max(1, g + la + dg)
        if la / toks > ic["latin_share"]: reasons.append(f"{u['id']}: {la / toks:.0%} Latin-script words")
        if dg / toks > ic["digit_share"]: reasons.append(f"{u['id']}: {dg / toks:.1%} digit runs")
        s = SIGLA.findall(text)                          # a leaking apparatus leaves many; one stray editor's note in the text is not a leak
        if len(s) >= ic["sigla_per_unit"]: reasons.append(f"{u['id']}: {len(s)} apparatus abbreviations {sorted(set(x.lower() for x in s))[:5]}")
        m = len(MS_SIGLUM.findall(text))
        if m >= ic["ms_sigla_per_unit"]: reasons.append(f"{u['id']}: {m} single Latin capitals beside Greek words (sigla or diagram letters)")
        cited = cited or any(len(b) > 2 and b[2] for b in u["blocks"])
    catalogued = {r["urn"]: int(r.get("greek_words") or 0) for r in rows}
    for ed, g in per_edition.items():
        if g < ic["min_greek_words"] and not genuinely_short(g, catalogued.get(ed.rsplit(".", 1)[0]), ic["word_count_tolerance"]):
            reasons.append(f"{ed or 'unit source'}: only {g} Greek words")
    expected = sum(int(r["greek_words"] or 0) for r in rows)
    if expected and abs(greek_total - expected) / expected > ic["word_count_tolerance"]:
        reasons.append(f"Greek word count {greek_total} differs from the catalogue's {expected} by more than {ic['word_count_tolerance']:.0%}")
    if units and not cited: reasons.append("no unit carries a citation")
    if not units: reasons.append("no units")
    return reasons

def genuinely_short(fetched, catalogued, tolerance):
    """The minimum guards against a broken fetch (an edition file that came through nearly empty), not
    against a short work: an edition under the minimum whose Greek word count matches the catalogue's
    for its work within the tolerance is the work's true size (an epigram, an epitaph) and runs; an
    edition the catalogue does not know, or counts as longer, is held."""
    return bool(catalogued) and abs(fetched - catalogued) / catalogued <= tolerance

def failing_works(units, rows, reasons):
    """The input-check reasons by work: ({work URN: [reasons]}, [reasons about the batch as a whole]). A
    reason names a unit (`U014: ...`) or an edition (`urn:...:1st1K-grc1: only 37 Greek words`); the
    unit's source is its edition URN (four colon-separated parts) with the passage after a fifth colon.
    Word count, no units and no citation concern the batch."""
    work_of = lambda ed: ed.rsplit(".", 1)[0]
    unit_work = {u["id"]: work_of(":".join(str(u.get("source", "")).split(":")[:4])) for u in units}
    urns = {r["urn"] for r in rows}
    per, general = collections.OrderedDict(), []
    for why in reasons:
        head = why.split(": ", 1)[0]
        w = unit_work.get(head) or (work_of(head) if head.startswith("urn:") else None)
        if w in urns: per.setdefault(w, []).append(why)
        else: general.append(why)
    return per, general


# ====================================================================== preflight
def ollama_get(path, timeout=10):
    with urllib.request.urlopen(f"{K.HOST}{path}", timeout=timeout) as r: return json.load(r)

def ollama_alive():
    try: ollama_get("/api/version"); return True
    except Exception: return False

def kit_commit():
    """Short commit of the kit, '-dirty' when an engine file differs from it; None outside git."""
    try:
        c = subprocess.run(["git", "-C", KIT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or None
        if c and subprocess.run(["git", "-C", KIT, "status", "--porcelain", "--", "kit.py", "glossary.py", "langs.py", "sources.py",
                                 "util.py", "export.py", "runqueue.py", "catalog.py"], capture_output=True, text=True, timeout=5).stdout.strip():
            c += "-dirty"
        return c
    except Exception: return None

def clone_commit(repo):
    try: return subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception: return None

def network_up():
    """Interfaces other than loopback and docker's bridge that are UP with an address."""
    try: out = subprocess.run(["ip", "-brief", "addr"], capture_output=True, text=True, timeout=5).stdout
    except Exception: return []
    up = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] == "UP" and parts[0] != "lo" and not parts[0].startswith(("docker", "br-", "veth")):
            up.append(parts[0])
    return up

def served_index(container):
    """The OpenSearch index name in the running container's environment (OPENSEARCH_INDEX_NAME): which
    corpus set the viewer serves. None when docker does not answer or the variable is absent."""
    try:
        r = subprocess.run(["docker", "inspect", container, "--format", "{{range .Config.Env}}{{println .}}{{end}}"],
                           capture_output=True, text=True, timeout=20)
    except Exception: return None
    for line in r.stdout.splitlines():
        if line.startswith("OPENSEARCH_INDEX_NAME="): return line.split("=", 1)[1].strip() or None
    return None

def docker_ok(container):
    try:
        r = subprocess.run(["docker", "ps", "--format", "{{.Names}}"], capture_output=True, text=True, timeout=20)
        return r.returncode == 0 and container in r.stdout.split()
    except Exception: return False

def kit_models():
    m = K.DEFAULTS["models"]
    return sorted(set(m["drafters"].values()) | {m["synth"]})

def preflight(cfg, timing=False):
    """(fails, warns). A failure stops the queue; a warning goes to QUEUE.md."""
    prod = cfg["mode"] == "production"; fails, warns = [], []
    try: ver = ollama_get("/api/version").get("version")
    except Exception as e: return [f"Ollama not answering on {K.HOST}: {e}"], warns
    try: tags = {m["name"]: m.get("digest", "")[:12] for m in ollama_get("/api/tags").get("models", [])}
    except Exception as e: return [f"Ollama /api/tags failed: {e}"], warns
    for m in kit_models():
        if m not in tags: fails.append(f"model {m} is not installed in Ollama")
    pins = cfg["pins"]
    for m in kit_models():
        want = pins["models"].get(m)
        if m not in tags: continue
        if not want: (fails if prod else warns).append(f"model {m} has no pinned digest (run `runqueue.py pin`); current {tags[m]}")
        elif want != tags[m]: (fails if prod else warns).append(f"model {m} digest {tags[m]} differs from the pin {want}")
    c = kit_commit()
    if c is None: (fails if prod else warns).append("kit is not in a git repository; its commit cannot be recorded")
    elif c.endswith("-dirty"): (fails if prod else warns).append(f"kit engine files differ from commit {c[:-6]}")
    if pins.get("kit_commit") and c and c.replace("-dirty", "") != pins["kit_commit"]:
        (fails if prod else warns).append(f"kit commit {c} differs from the pin {pins['kit_commit']}")
    for key, p in cfg["repos"].items():
        p = expand(p)
        if not os.path.isdir(os.path.join(p, "data")): fails.append(f"clone {key} not found at {p}"); continue
        if not os.access(p, os.W_OK): fails.append(f"clone {key} at {p} is not writable (export target)")
        cc = clone_commit(p)
        if pins["clones"].get(key) and cc and cc != pins["clones"][key]:
            warns.append(f"clone {key} is at {cc[:12]}, pinned {pins['clones'][key][:12]} (per-file checksums are the pin; this is informational)")
    up = network_up()
    if up: (fails if prod else warns).append(f"network interfaces up: {', '.join(up)}" + (" (production mode requires loopback only)" if prod else ""))
    free = shutil.disk_usage(expand(cfg["works_dir"])).free / 1e9
    if free < cfg["disk_min_gb"]: (fails if prod else warns).append(f"free disk {free:.0f} GB under the {cfg['disk_min_gb']} GB threshold")
    if cfg["viewer"]["enabled"] and not docker_ok(cfg["viewer"]["container"]):
        warns.append(f"docker or container {cfg['viewer']['container']} not reachable: viewer refresh will be skipped and marked pending")
    if timing:
        ok, note = parallel_check()
        (warns if ok else (fails if prod else warns)).append(note)
    warns.insert(0, f"Ollama {ver}; kit {c}; mode {cfg['mode']}")
    return fails, warns

def parallel_check():
    """Three tiny concurrent calls against one: slower than 1.5x alone means OLLAMA_NUM_PARALLEL is 1."""
    model = K.DEFAULTS["models"]["synth"]
    def call():
        body = json.dumps({"model": model, "prompt": "Reply with the single word OK.", "stream": False, "think": False,
                           "options": {"num_predict": 8, "temperature": 0}, "keep_alive": "5m"}).encode()
        req = urllib.request.Request(f"{K.HOST}/api/generate", data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=110) as r: json.load(r)
    call()                                      # load
    t0 = time.time(); call(); one = time.time() - t0
    t0 = time.time()
    with cf.ThreadPoolExecutor(3) as ex: list(ex.map(lambda _: call(), range(3)))
    three = time.time() - t0
    ok = three < 2.0 * one
    return ok, f"parallel check: one call {one:.2f}s, three concurrent {three:.2f}s -> {'batched' if ok else 'serialised: set OLLAMA_NUM_PARALLEL=3'}"

def pin(cfg):
    tags = {m["name"]: m.get("digest", "")[:12] for m in ollama_get("/api/tags").get("models", [])}
    cfg["pins"]["models"] = {m: tags.get(m, "MISSING") for m in kit_models()}
    c = kit_commit(); cfg["pins"]["kit_commit"] = c.replace("-dirty", "") if c else None
    cfg["pins"]["clones"] = {k: clone_commit(expand(p)) for k, p in cfg["repos"].items()}
    out = {k: v for k, v in cfg.items() if not k.startswith("_")}
    write_json(cfg["_path"], out)
    return cfg["pins"]


# ====================================================================== running one batch
class BatchFailed(Exception):
    pass

class OllamaDown(Exception):
    pass

def run_step(name, cmd, work, log, runner=None):
    """Run one kit command, appending its output to <work>/queue.log; retry once from its files;
    a second failure raises BatchFailed with the log excerpt, unless Ollama is down (OllamaDown:
    the queue exits and systemd restarts it, so the batch resumes rather than being quarantined)."""
    runner = runner or (lambda c, out: subprocess.run(c, cwd=KIT, stdout=out, stderr=subprocess.STDOUT).returncode)
    logf = f"{work}/queue.log"
    for attempt in (1, 2):
        log(f"  {name}" + (" (retry)" if attempt == 2 else "") + ": " + " ".join(cmd))
        with open(logf, "a") as out:
            out.write(f"\n### {time.strftime('%F %T')} {name} attempt {attempt}: {' '.join(cmd)}\n"); out.flush()
            rc = runner(cmd, out)
        if rc == 0: return
        if not ollama_alive(): raise OllamaDown(f"{name} failed and Ollama is not answering")
    raise BatchFailed(f"{name} failed twice; log tail, last line first: " + " | ".join(reversed(log_excerpt(logf))))


PROGRESS_LINE = re.compile(r"\| elapsed \d+:\d\d:\d\d \|")

def log_excerpt(logf, n=6):
    """The last `n` meaningful lines of a step log: the kit's progress lines (carriage-return updates
    with elapsed/ETA fields) and the queue's own `### ... attempt` headers are dropped so the excerpt
    shows the error, not the last progress bar. The caller puts the last line first, since the
    catalogue's reason column keeps only the first 300 characters."""
    if not os.path.exists(logf): return []
    lines = [l.strip() for l in re.split(r"[\r\n]", read_text(logf))
             if l.strip() and not PROGRESS_LINE.search(l) and not l.startswith("### ")]
    return [l[:200] for l in lines[-n:]]

def eval_sample(words, cfg):
    e = cfg["eval_sample"]; return e["large"] if words >= e["threshold_words"] else e["small"]

def parse_eval(text):
    """Per-chunk consensus rows of EVAL.md: {rival: (win, tie, loss, p)}."""
    out = {}; sect = False
    for line in text.splitlines():
        if line.startswith("## Per-chunk consensus"): sect = True
        elif line.startswith("## "): sect = False
        m = sect and re.match(r"- vs (?:vs )?(\S+): win (\d+) · tie (\d+) · loss (\d+) \(.*?sign test p = ([\d.]+)", line)
        if m: out[m.group(1)] = (int(m.group(2)), int(m.group(3)), int(m.group(4)), float(m.group(5)))
    return out

def parse_quality(text):
    """Header numbers of QUALITY_REPORT.md."""
    q = {}
    m = re.search(r"Chunks: (\d+) · translated: (\d+) · passed review: (\d+) · still flagged: (\d+) · unreviewed: (\d+) · marked uncertain in the book: (\d+)", text)
    if m: q.update(chunks=int(m[1]), translated=int(m[2]), passed=int(m[3]), flagged=int(m[4]), unreviewed=int(m[5]), uncertain=int(m[6]))
    m = re.search(r"Open issues by reviewer agreement:(.*)", text)
    if m:                                       # "a/n: count" per agreement level; a level the line leaves out is zero
        pairs = [(int(a), int(n), int(c)) for a, n, c in re.findall(r"(\d+)/(\d+): (\d+)", m[1])]
        n = max([n for _, n, _ in pairs] or [3]); by = {a: c for a, _, c in pairs}
        q.update(open33=by.get(n, 0), open23=by.get(n - 1, 0), open13=sum(c for a, c in by.items() if a < n - 1))
    sections = re.split(r"^### ", text, flags=re.M)[1:]      # one per flagged chunk; a hard check is an AUTOMATIC line in its own section
    q["hard_chunks"] = len({s.split()[0] for s in sections if "- AUTOMATIC" in s})
    return q

GATE_REASON = re.compile(r"vs draft \w+: |open 3/3 issues |no draft comparison|no independent reading|reference is not an independent|no Greek word count")   # the reasons gate() writes

def current_reading(work):
    """The work's independent reading (out/retest.json, kit.retest) when it is of the texts the book holds
    (its final_sha equals out/quality.json's, kit.final_sha), else None."""
    rf, qf = f"{work}/out/retest.json", f"{work}/out/quality.json"
    if not (os.path.exists(rf) and os.path.exists(qf)): return None
    r = read_json(rf)
    return r if r.get("final_sha") and r["final_sha"] == read_json(qf).get("final_sha") else None

def gate(ev, q, words, cfg, effort="high", reading=None):
    """The reference bar: final beats every draft (p < p_max, more wins than losses) and open 3/3 issues
    per 1,000 words in the independent reading of the final text (kit.retest, `reading` = current_reading)
    not above the reference, which must itself be an independent reading (gate.basis "independent",
    `queue reference`). Returns (passed, [reasons]). The counts at which the repair loop stopped (`q`,
    QUALITY_REPORT.md) do not gate: the loop re-reads a passage until a reading finds nothing left, so
    they are the most favourable of several readings (kit.retest's docstring has the measurement). At
    effort low there is no review and no second draft, so there is nothing to gate: the text is exported
    as what it says it is (an unreviewed single draft). A figure the gate needs but the run does not give
    (no reading, no word count) is a failure, never assumed zero."""
    if effort == "low": return True, []
    g = cfg["gate"]; why = []
    drafts = {k: v for k, v in ev.items() if len(k) == 1}
    if not drafts: why.append("no draft comparison in EVAL.md")
    for k, (w, t, l, p) in drafts.items():
        if not (w > l and p < g["p_max"]): why.append(f"vs draft {k}: {w}/{t}/{l}, p = {p}")
    if reading is None: why.append("no independent reading of the final text (kit.py retest)")
    elif not reading.get("source_words"): why.append("no Greek word count in the independent reading")
    elif g.get("basis") != "independent": why.append("the gate's reference is not an independent reading yet (kit.py queue reference <work>)")
    else:
        rate = reading["all_reviewers"]["second"] * 1000 / reading["source_words"]
        if rate > g["open_33_per_1000_words"]: why.append(f"open 3/3 issues {rate:.3f} per 1,000 words in the independent reading (reference {g['open_33_per_1000_words']})")
    return not why, why

def results_md(work, batch, rows, cfg, exported, viewer_note, hours):
    ev = parse_eval(read_text(f"{work}/out/EVAL.md")) if os.path.exists(f"{work}/out/EVAL.md") else {}
    q = parse_quality(read_text(f"{work}/out/QUALITY_REPORT.md")) if os.path.exists(f"{work}/out/QUALITY_REPORT.md") else {}
    chunks = read_json(f"{work}/chunks.json") if os.path.exists(f"{work}/chunks.json") else []
    words = sum(c.get("words", 0) for c in chunks)
    cfgw = read_json(f"{work}/work.json")
    effort = cfgw.get("effort", "high")
    reading = current_reading(work)
    ok, why = gate(ev, q, words, cfg, effort, reading)
    lines = [f"# Results: {cfgw.get('author', '')}, {cfgw.get('title', '')} ({batch})", "",
             f"Mode: {cfgw.get('mode', 'development')}; effort {effort}. {len(chunks)} chunks, {words} Greek words, {len(rows)} CTS work(s): "
             + ", ".join(r["urn"] for r in rows) + f". Kit {K.VERSION}; digests in `work/manifest.jsonl`. Wall-clock {hours:.1f} h"
             + (f" ({words / hours:,.0f} Greek words per hour)" if hours > 0.05 and words else "") + ".", "",
             "## Review outcome of the final text", "", "| measure | value |", "|---|---|"]
    if effort == "low":
        lines += ["| reviewed | no: effort low is a single draft with automatic checks only |"]
    if q:
        na = "n/a (no reviewers at effort low)"
        v = lambda k: na if effort == "low" and k in ("passed", "flagged", "uncertain", "open33", "open23", "open13") else q.get(k, "?")
        lines += [f"| chunks with no open issue and clean checks | {v('passed')}" + ("" if effort == "low" else f" of {q.get('chunks', '?')}") + " |",
                  f"| chunks still flagged | {v('flagged')} |",
                  f"| marked uncertain in the book | {v('uncertain')} |",
                  f"| open issues agreed by 3 reviewers | {v('open33')} |",
                  f"| open issues agreed by 2 reviewers | {v('open23')} |",
                  f"| open single-reviewer issues | {v('open13')} |",
                  f"| chunks failing a hard mechanical check | {q.get('hard_chunks', '?')} |"]
    if effort != "low":                       # the figures the gate judges (kit.retest; none until the reading has run)
        rd = (lambda k, s: reading[k][s]) if reading else (lambda k, s: "none yet (kit.py retest)")
        lines += [f"| independent reading: chunks passed | {rd('passed', 'second')} |",
                  f"| independent reading: open issues agreed by all reviewers | {rd('all_reviewers', 'second')} |",
                  f"| independent reading: open issues agreed by 2+ reviewers | {rd('agreed', 'second')} |"]
    lines += ["", "## Final text vs each draft (sampled chunks, blind, order-swapped; per-chunk consensus)", "",
              "| final vs | win | tie | loss | sign test p |", "|---|---|---|---|---|"]
    lines += [f"| {k} | {w} | {t} | {l} | {p} |" for k, (w, t, l, p) in ev.items()]
    lines += ["", f"## Quality gate: {'not applicable at effort low (unreviewed single draft)' if effort == 'low' else 'pass' if ok else 'FAIL'}", ""]
    lines += [f"- {r}" for r in why] or ([] if effort == "low" else ["- final beats every draft and open 3/3 issues per 1,000 words are within the reference"])
    lines += ["", "## Export", "", f"- {exported or 'not exported'}", f"- viewer: {viewer_note}", "",
              "`out/QUALITY_REPORT.md` lists every open issue by chunk, most-agreed first."]
    write_text(f"{work}/RESULTS.md", "\n".join(lines) + "\n")
    return ok, why, q, ev, words

def exported_urns(work):
    """The URNs of the translation files in the work's export directory, for the viewer check. The file
    name carries no namespace, so it is the source's (`greekLit` for Perseus and First1K, `pta` for the
    Patristic Text Archive), read from work.json."""
    d = f"{work}/export"
    if not os.path.isdir(d): return []
    try: ns = read_json(f"{work}/work.json")["source"]["urns"][0].split(":")[2]
    except Exception: ns = "greekLit"
    out = []
    for f in sorted(os.listdir(d)):
        m = re.match(r"(tlg\d+|stoa\d+|\w+)\.(\w+)\.([\w-]+)\.xml$", f)
        if m and "__cts__" not in f: out.append(f"urn:cts:{ns}:{m.group(1)}.{m.group(2)}.{m.group(3)}")
    return out

URN = re.compile(r"urn:cts:[\w.:-]+")

def pending_path(cfg): return os.path.join(os.path.dirname(expand(cfg["queue_md"])), "viewer_pending.json")

def exported_urns_path(cfg):
    """`exported_urns.txt` beside QUEUE.md: every translation URN this queue ever exported, one per line, written
    at each refresh; the list a PDF build beside the queue passes as `--urns` so that it holds the same set."""
    return os.path.join(os.path.dirname(expand(cfg["queue_md"])), "exported_urns.txt")

def pending_refresh(cfg):
    """{urn: effort} of the exported editions whose viewer refresh is still owed (the viewer served another
    set or was down when they were exported): <dir>/viewer_pending.json, seeded when absent from QUEUE.md's
    rows whose viewer note begins "pending (", so a queue that ran before the file existed owes nothing twice."""
    p = pending_path(cfg)
    if os.path.exists(p): return read_json(p)
    out = {}
    try: lines = read_text(expand(cfg["queue_md"])).splitlines()
    except OSError: return out
    for line in lines:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or not cells[-1].startswith("pending ("): continue
        effort = next((c for c in cells if c in LEVELS), "high")
        for u in URN.findall(cells[-2]): out[u] = effort
    return out

def exported_ever(cfg):
    """Every translation URN the queue's QUEUE.md rows record as exported (the export cell), at any level."""
    out = set()
    try: lines = read_text(expand(cfg["queue_md"])).splitlines()
    except OSError: return out
    for line in lines:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and "into" in cells[-2]: out |= set(URN.findall(cells[-2]))
    return out

def pdf_targets(cfg, efforts):
    """[(label, out directory)] the PDF step collects into, one per distinct export label among `efforts`."""
    tpl = cfg["viewer"].get("pdf_out")
    if not tpl: return []
    seen, out = set(), []
    for e in sorted(set(efforts), key=LEVELS.index):
        label = export_label(cfg, e)                   # levels sharing one label share one set (their editions cannot be told apart)
        if label not in seen: seen.add(label); out.append((label, tpl.replace("{effort}", e)))
    return out

def viewer_refresh(urns, cfg, log, effort=None):
    """Clear the resolver cache, restart the container, re-run the indexer, check the URNs are served, then
    collect the PDFs of the served editions (viewer.pdf_out). Never a failure: when docker is not reachable or
    the viewer serves another set the refresh is reported pending, the URNs are remembered in viewer_pending.json
    and refreshed together with the next refresh that runs; `effort` is theirs (the PDF directory and label)."""
    v = cfg["viewer"]
    if not v["enabled"]: return "disabled"
    pend = pending_refresh(cfg)
    def hold(note):
        for u in urns: pend[u] = effort or pend.get(u) or "high"
        if urns or os.path.exists(pending_path(cfg)): write_json(pending_path(cfg), pend)
        return note
    if not docker_ok(v["container"]): return hold("pending (docker or the viewer container not reachable)")
    if v.get("index"):
        served = served_index(v["container"])
        if served != v["index"]:                       # None too: a viewer whose set is unknown is not refreshed or re-indexed, and nothing is quarantined
            return hold(f"pending (the viewer serves index {served or 'unknown'}, this queue's set is {v['index']}; served when that set runs)")
    owed = [u for u in pend if u not in urns]
    if owed: log(f"  viewer: {len(owed)} edition(s) whose refresh was pending ride along: {', '.join(owed)}")
    urns = sorted(set(urns) | set(owed))
    # the PDF sets to bring up to date: this level's and the owed editions' levels; a refresh without a level
    # (re-exports of several levels at once) brings every label's set up to date
    efforts = (list(LEVELS) if effort is None else [effort] + [pend[u] for u in owed]) if urns else []
    def run(cmd, timeout, stdin=None):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=stdin)
        if r.returncode: log(f"  viewer: {' '.join(cmd)} -> rc {r.returncode}: {(r.stderr or r.stdout)[-300:]}")
        return r.returncode == 0, (r.stdout or "").strip().splitlines()
    ok, _ = run(["docker", "exec", v["container"], "rm", "-rf", v["cache_dir"]], 120)
    ok = run(["docker", "restart", v["container"]], 300)[0] and ok
    time.sleep(20)
    if v.get("index_scope", "exported") == "exported" and urns:
        # one scoped run per exported edition: the local indexer change (scaife-local README 8)
        # re-indexes only that edition's passages instead of the whole corpus
        for u in urns:
            ok = run(["docker", "exec", "-u", "scaife", v["container"]] + v["indexer"] + ["--urn-prefix", u], 7200)[0] and ok
    elif v.get("index_scope", "exported") != "exported":
        ok = run(["docker", "exec", "-u", "scaife", v["container"]] + v["indexer"], 7200)[0] and ok
    # scope "exported" with nothing exported and nothing owed: nothing to index (never the whole corpus by accident)
    missing, lib = [], ""
    try:
        with urllib.request.urlopen(f"{v['url']}/library/json/", timeout=120) as r: body = r.read().decode("utf-8", "replace")
        missing = [u for u in urns if u not in body]
        lib = f"missing from the library: {missing}" if missing else f"{len(urns)} URN(s) in the library"
        pend = {u: pend.get(u) or effort or "high" for u in missing}           # what the library lists is no longer owed; what it lacks is
        write_json(pending_path(cfg), pend)      # always: once the file exists it is the record, and editions seeded from QUEUE.md are not owed again
    except Exception as e:
        lib = f"library check failed: {e}"
    pdfs = []
    mine = "\n".join(sorted(exported_ever(cfg) | set(urns))) + "\n"    # this queue's editions: the row of the batch in hand is not written yet
    write_text(exported_urns_path(cfg), mine)   # the same list for a backlog build beside the queue (scaife-local README "PDF export"): the collector makes the folder exactly the set it is given, so a hand-made list loses books
    for label, out in pdf_targets(cfg, efforts):
        # every edition this queue exported with this label whose PDF in `out` is older than its text, or absent, is
        # built, the rest kept, anything else there removed (scaife-local README "PDF export"): the set grows as the
        # translations land and holds exactly the queue's work
        budget = ["--budget", str(v["pdf_budget"])] if v.get("pdf_budget") else []
        good, lines = run(["docker", "exec", "-i", "-u", "scaife", v["container"]] + v["pdf_builder"]
                          + ["--all-kit", "--label", label, "--exact", "--urns", "-", "--update", "--out", out] + budget, 6 * 3600, stdin=mine)
        last = next((l for l in reversed(lines) if l.startswith("collected into")), "")
        pdfs.append(f"PDFs {out}: " + (last.split(":", 1)[1].strip() if good and last else "the build command failed; next refresh tries again"))
        deferred = re.search(r"(\d+) deferred", last) if good and last else None
        if deferred and int(deferred.group(1)) and v.get("pdf_backlog"):
            # more stale or missing books than the budget allowed (a build-code change makes every book stale): the backlog is
            # built beside the queue (scaife-local scripts/pdf-backlog.sh: side containers on the viewer's volume), launched
            # here so the GPU is not held; the launcher adds nothing while a backlog already runs
            cmd = [os.path.expanduser(a.replace("{label}", label).replace("{out}", out).replace("{urns}", exported_urns_path(cfg))) for a in v["pdf_backlog"]]
            okb, blines = run(cmd, 600)
            pdfs.append(f"backlog {'launched' if okb else 'launch failed'} for {out}" + (f" ({blines[-1][:160]})" if blines else ""))
    return "; ".join([f"refreshed ({'ok' if ok else 'with errors'})", lib] + pdfs)

def queue_line(cfg, batch, words, hours, q, ok, status, exported, note, effort="high"):
    p = expand(cfg["queue_md"])
    if not os.path.exists(p):
        write_text(p, "# Queue log\n\nOne line per finished or quarantined batch (GREEK_PLAN.md 4.11). Warnings from the preflight are listed as they occur.\n\n"
                      "| finished | batch | mode | effort | Greek words | wall h | pass | open 3/3 | gate | status | exported | note |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n")
    with open(p, "a", encoding="utf-8") as f:
        f.write(f"| {time.strftime('%F %H:%M')} | {batch} | {cfg['mode']} | {effort} | {words} | {hours:.1f} | {q.get('passed', '')}/{q.get('chunks', '')} | "
                f"{q.get('open33', '')} | {'n/a' if effort == 'low' else 'pass' if ok else 'fail'} | {status} | {exported} | {note.replace('|', '/')} |\n")

def queue_note(cfg, text):
    p = expand(cfg["queue_md"])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a", encoding="utf-8") as f: f.write(f"\n{time.strftime('%F %H:%M')} {text}\n")

def run_batch(batch, rows, cfg, log, runner=None, effort=None):
    """Returns (status, note, effort, hours, split, left_out): `split` the works quarantined on their own
    {URN: reason}, `left_out` the works that ran without an edition file {URN: note}. Raises OllamaDown to
    make the queue exit and resume later."""
    t0 = time.time(); split = {}; left_out = {}
    effort = effort or cfg["effort"]
    work, effort = ensure_work(batch, rows, cfg, log, effort)
    rows, kept = rows_as_run(rows, (read_json(f"{work}/work.json").get("source") or {}).get("urns"))   # a resumed work keeps the editions it runs with
    left_out.update(kept)
    repo = expand(cfg["repos"][rows[0]["repo"]])
    bad = catalog_file_mismatch(rows, cfg)
    if bad: return "quarantine", "edition file differs from the catalogue (re-run catalog.py and set the row back to pending): " + ", ".join(bad), effort, 0.0, split, left_out
    note = lambda rs: "input checks: " + "; ".join(rs[:8]) + (f" (+{len(rs) - 8} more)" if len(rs) > 8 else "")
    try:
        while True:
            run_step("fetch", ["python3", "sources.py", "fetch", "--work", work], work, log, runner)
            units = read_json(f"{work}/src/units.json") if os.path.exists(f"{work}/src/units.json") else []
            reasons = input_checks(units, rows, cfg)
            if not reasons: break
            per_work, general = failing_works(units, rows, reasons)
            partial = failing_editions(units, rows, per_work)            # a work failing in some of its edition files goes on without them
            whole = {u: w for u, w in per_work.items() if u not in partial}
            swapped = {}                                                 # one failing in its only file runs with the next alternative edition
            for urn in list(whole):
                r = next(r for r in rows if r["urn"] == urn); alt = with_alternative(r)
                if alt is None: continue
                swapped[urn] = alt; del whole[urn]
                text = f"edition {alt['files'].split('.xml')[0].split('.')[-1]} in place of {', '.join(e.split('.')[-1] for e in edition_urns(r))}, which fails the input checks ({note(per_work[urn])})"
                left_out[urn] = f"{left_out[urn]}; {text}" if urn in left_out else text
            bad = catalog_file_mismatch(list(swapped.values()), cfg) if swapped else []
            if bad: return "quarantine", "edition file differs from the catalogue (re-run catalog.py and set the row back to pending): " + ", ".join(bad), effort, 0.0, split, left_out
            if general or len(whole) == len(rows): return "quarantine", note(reasons), effort, 0.0, split, left_out
            for urn, whys in whole.items(): split[urn] = note(whys)   # the failing works are quarantined on their own; the batch goes on without them
            for urn, (eds, whys) in partial.items():
                text = f"edition file(s) left out, {', '.join(e.split(':')[-1] for e in eds)} ({note(whys)})"
                left_out[urn] = f"{left_out[urn]}; {text}" if urn in left_out else text
            rows = [swapped.get(r["urn"]) or (without_editions(r, set(partial[r["urn"]][0])) if r["urn"] in partial else r) for r in rows if r["urn"] not in whole]
            wj = read_json(f"{work}/work.json"); order = [u for r in rows for u in edition_urns(r)]; keep = set(order)
            wj["source"]["urns"] = [u for u in wj["source"]["urns"] if u in keep] + [u for u in order if u not in wj["source"]["urns"]]
            wj["title"] = rows[0]["title"] if len(rows) == 1 else f"{len(rows)} works"
            wj["queue"]["catalog_words"] = sum(int(r["greek_words"] or 0) for r in rows)
            write_json(f"{work}/work.json", wj)
            if whole: log(f"{batch}: {len(whole)} work(s) fail the input checks and are quarantined on their own ({', '.join(u.split(':')[-1] for u in whole)}); the batch goes on with the other {len(rows)}")
            if swapped: log(f"{batch}: {len(swapped)} work(s) fail the input checks in their only edition file and run with the next alternative the catalogue lists ({'; '.join(u.split(':')[-1] + ': ' + a['files'].split(':')[0] for u, a in swapped.items())})")
            if partial: log(f"{batch}: {len(partial)} work(s) fail the input checks in some of their edition files, which are left out ({'; '.join(u.split(':')[-1] + ': ' + ', '.join(e.split(':')[-1] for e in eds) for u, (eds, _) in partial.items())}); the work goes on with its other file(s)")
        words = sum(len(GREEK_WORD.findall(b[1])) for u in units for b in u["blocks"])
        run_step("chunk", ["python3", "kit.py", "chunk", "--work", work], work, log, runner)
        if effort != "low":                   # low has no glossary and nothing to judge (one draft, no review)
            run_step("glossary", ["python3", "kit.py", "glossary", "--work", work], work, log, runner)
        run_step("all", ["python3", "kit.py", "all", "--work", work], work, log, runner)
        if effort != "low":
            run_step("eval", ["python3", "kit.py", "eval", "--work", work, "--sample", str(eval_sample(words, cfg))], work, log, runner)
        ok, why, q, ev, words = results_md(work, batch, rows, cfg, None, "pending", (time.time() - t0) / 3600)
        exported, vnote = "not exported", "skipped"
        if cfg["export"]["enabled"] and (ok or cfg["export"]["on_gate_fail"] == "export"):
            run_step("export", ["python3", "kit.py", "export", "--work", work, "--into", repo, "--label", export_label(cfg, effort)], work, log, runner)
            urns = exported_urns(work)
            exported = f"{len(urns)} file(s) into {repo} ({', '.join(urns)}); awaiting the user's commit (COMMIT_MSG.txt)"
            vnote = viewer_refresh(urns, cfg, log, effort)
        elif not ok: exported = "not exported: quality gate failed and export.on_gate_fail is skip"
        hours = (time.time() - t0) / 3600
        ok, why, q, ev, words = results_md(work, batch, rows, cfg, exported, vnote, hours)
        status = "done" if cfg["mode"] == "production" else "trial"
        if "missing from the library" in vnote:
            # the exporter wrote the file but the viewer does not list it: a dropped file is a failure of
            # the export, not a finished batch; the file stays in the clone and a requeue re-exports it
            status, why = "quarantine", [f"viewer dropped the exported file after the refresh ({vnote}); fix the cause and requeue"]
        queue_line(cfg, batch, words, hours, q, ok, status, exported, "; ".join(why) or vnote, effort)
        return status, "; ".join(why) if why else "", effort, hours, split, left_out
    except BatchFailed as e:
        return "quarantine", str(e), effort, (time.time() - t0) / 3600, split, left_out


# ====================================================================== estimates
def batch_hours(batch, rs, cfg):
    """The hours a finished batch took: the catalogue's wall hours of all its runs, or, if larger, the
    kit's own run times summed from the work's log (`RUN done in`), which a catalogue written before the
    runs were added up understates (a batch quarantined after 1.35 h and finished by a 0.01 h resume
    recorded 0.01 h, and the measured pace ran a third too fast)."""
    try: h = float(rs[0].get("hours") or 0)
    except ValueError: h = 0
    e = finished_level(rs)
    log = os.path.join(work_dir(batch, e, cfg), "run.log") if e else None
    if log and os.path.exists(log):
        with open(log, encoding="utf-8", errors="replace") as f:
            h = max(h, sum(float(x) for x in re.findall(r"### RUN done in ([0-9.]+) h", f.read())))
    return h

MIN_PACE_HOURS = 1.0   # a finished run shorter than this measures its fixed costs, not a pace (slowest_pace)

def slowest_pace(rows, cfg):
    """Greek words per wall hour of the slowest finished run per level (levels with none are absent): a
    batch with recorded hours or a finished sampled run in sample_state.json, a split entry's books each
    a run of their own. Runs under MIN_PACE_HOURS of wall time are left out: their hours are the fixed
    costs of a run (fetch, glossary, eval, export, viewer refresh), not a pace (the low pass's shortest
    runs come to under 6,000 words an hour against a measured 123,597). The worst-case hours
    (`worst_hours`) never assume a faster pace than this."""
    out = {}
    def note(e, w, h):
        if e and w and h >= MIN_PACE_HOURS: out[e] = min(out.get(e, w / h), w / h)
    for b, rs in batches(rows).items(): note(finished_level(rs), sum(int(r["greek_words"] or 0) for r in rs), batch_hours(b, rs, cfg))
    state = read_sample_state(cfg)
    for entry in cfg.get("sample", []):
        for name, rs in sample_items(entry, rows, cfg) or []:
            w = sum(int(r["greek_words"] or 0) for r in rs)
            for e, v in state.get(name, {}).items():
                if v.get("status") in FINISHED: note(e, w, float(v.get("hours") or 0))
    return out

def measured_pace(rows, cfg):
    """Greek words per wall hour per level, from finished batches with recorded hours and from the
    finished sampled runs in sample_state.json (None where there are none)."""
    words, hours = collections.Counter(), collections.Counter()
    for b, rs in batches(rows).items():
        e = finished_level(rs)
        h = batch_hours(b, rs, cfg)
        if e and h > 0:
            words[e] += sum(int(r["greek_words"] or 0) for r in rs); hours[e] += h
    state = read_sample_state(cfg)
    for entry in cfg.get("sample", []):
        for name, rs in sample_items(entry, rows, cfg) or []:               # a split entry's books are runs of their own
            w = sum(int(r["greek_words"] or 0) for r in rs)
            for e, v in state.get(name, {}).items():
                if w and v.get("status") in FINISHED and float(v.get("hours") or 0) > 0:
                    words[e] += w; hours[e] += float(v["hours"])
    return {e: (words[e] / hours[e] if hours[e] else None) for e in LEVELS}

def pace(cfg, rows):
    """(pace per level, source per level): the measured pace where a batch has finished at that level, else the planning figure."""
    m = measured_pace(rows, cfg); out, src = {}, {}
    for e in LEVELS:
        out[e] = m[e] or cfg["pace_words_per_hour"][e]
        src[e] = "measured" if m[e] else "planning"
    return out, src

def queue_eta(cfg, rows, effort, brows):
    """One log line before a batch: its expected hours at the pace for its level, and the hours and
    finishing time of everything still pending over all passes (the kit's own run ETA, METHOD 14,
    follows in the batch's log)."""
    pc, src = pace(cfg, rows)
    words = sum(int(r["greek_words"] or 0) for r in brows)
    passes = cfg["passes"] or [cfg["effort"]]
    left = sum(sum(int(r["greek_words"] or 0) for r in rs) / pc[e] for e in passes for _, rs in pending_batches(rows, e, cfg["mode"], pass_repos(cfg, e), sample_finished_urns(cfg, rows, e)))
    left += sum(sum(int(r["greek_words"] or 0) for r in rs) / pc[e] for e, _, rs in pending_samples(cfg, rows, read_sample_state(cfg)))
    h = words / pc[effort]
    return (f"ETA: this batch about {h:,.1f} h at {pc[effort]:,.0f} words/h ({src[effort]} pace), done ~{time.strftime('%F %H:%M', time.localtime(time.time() + 3600 * h))}; "
            f"all passes {left:,.1f} h ({left / 24:,.1f} days) of pending work, ~{time.strftime('%F', time.localtime(time.time() + 3600 * left))}"
            + (f"; deadline {cfg['deadline']}" if cfg.get("deadline") else ""))

def estimate(cfg, rows):
    """ESTIMATES.md: hours per batch at every level, the pending hours of each configured pass in queue
    order with the cumulative hours at which each batch would finish, and totals per wave. Written after
    every batch, so the figures follow the measured pace."""
    pc, src = pace(cfg, rows)
    passes = cfg["passes"] or [cfg["effort"]]
    bs = batches(rows)
    words = {b: sum(int(r["greek_words"] or 0) for r in rs) for b, rs in bs.items()}
    L = ["# Time estimates", "",
         f"Pace in Greek words per wall-clock hour: " + "; ".join(f"{e} {pc[e]:,.0f} ({src[e]})" for e in LEVELS) + ".",
         "A planning figure is the worst case from the slice trials (GREEK_PLAN.md 6.2); a measured figure is the pace of the batches "
         "finished at that level, which replaces it as soon as one exists. Hours are wall-clock at three Ollama slots. "
         f"Passes configured: {', '.join(passes)}; mode {cfg['mode']}.", "",
         "## Pending work by pass (queue order; `at` is the cumulative hour at which the batch finishes)", ""]
    grand = 0.0
    for e in passes:
        todo = pending_batches(rows, e, cfg["mode"], pass_repos(cfg, e), sample_finished_urns(cfg, rows, e))
        tot = sum(words[b] / pc[e] for b, _ in todo); grand += tot
        L += [f"### pass {e}: {len(todo)} batch(es), {sum(words[b] for b, _ in todo):,} Greek words, {tot:,.1f} h ({tot / 24:,.1f} days)", "",
              "| wave | rank | batch | author | works | Greek words | hours | at |", "|---|---|---|---|---|---|---|---|"]
        acc = 0.0
        for b, rs in todo:
            h = words[b] / pc[e]; acc += h
            L.append(f"| {rs[0]['wave']} | {rs[0]['rank']} | {b} | {rs[0]['author'][:40]} | {len(rs)} | {words[b]:,} | {h:,.1f} | {acc:,.1f} |")
        L.append("")
    samples = pending_samples(cfg, rows, read_sample_state(cfg))
    if cfg["sample"]:
        tot = sum(sum(int(r["greek_words"] or 0) for r in rs) / pc[e] for e, _, rs in samples); grand += tot
        L += [f"### sampled passes {', '.join(cfg['sample_passes'])}: {len(samples)} run(s) pending, {tot:,.1f} h ({tot / 24:,.1f} days); work-major, in this order", "",
              "| sample | level | works | Greek words | hours | at |", "|---|---|---|---|---|---|"]
        acc = 0.0
        for e, n, rs in samples:
            w = sum(int(r["greek_words"] or 0) for r in rs); h = w / pc[e]; acc += h
            L.append(f"| {n} | {e} | {len(rs)} | {w:,} | {h:,.1f} | {acc:,.1f} |")
        L.append("")
    L += [f"**All passes: {grand:,.1f} h ({grand / 24:,.1f} days) of pending work" + (f"; deadline {cfg['deadline']}" if cfg.get("deadline") else "") + ".**", "",
          "## Every batch at every level", "", "| wave | rank | batch | author | works | Greek words | " + " | ".join(f"{e} h" for e in LEVELS) + " | finished at | hours |",
          "|---|---|---|---|---|---|" + "---|" * len(LEVELS) + "---|---|"]
    per_wave = collections.defaultdict(lambda: collections.Counter())
    for b, rs in bs.items():
        done_at = finished_level(rs) or (rs[0].get("status") or "").strip() or ""
        L.append(f"| {rs[0]['wave']} | {rs[0]['rank']} | {b} | {rs[0]['author'][:40]} | {len(rs)} | {words[b]:,} | "
                 + " | ".join(f"{words[b] / pc[e]:,.1f}" for e in LEVELS) + f" | {done_at} | {rs[0].get('hours') or ''} |")
        per_wave[rs[0]["wave"]]["words"] += words[b]
        for e in LEVELS: per_wave[rs[0]["wave"]][e] += words[b] / pc[e]
    L += ["", "## Totals per wave (all batches, whatever their status)", "", "| wave | batches | Greek words | " + " | ".join(f"{e} h" for e in LEVELS) + " |",
          "|---|---|---|" + "---|" * len(LEVELS)]
    for wv in sorted(per_wave, key=lambda x: int(x)):
        n = sum(1 for rs in bs.values() if rs[0]["wave"] == wv)
        L.append(f"| {wv} | {n} | {per_wave[wv]['words']:,} | " + " | ".join(f"{per_wave[wv][e]:,.0f}" for e in LEVELS) + " |")
    allw = sum(words.values())
    L.append(f"| all | {len(bs)} | {allw:,} | " + " | ".join(f"{allw / pc[e]:,.0f}" for e in LEVELS) + " |")
    samples_md(cfg, rows)
    p = expand(cfg["queue_md"]).replace("QUEUE.md", "ESTIMATES.md")
    write_text(p, "\n".join(L) + "\n")
    return p, grand


# ====================================================================== the queue
def lock(cfg):
    p = expand(cfg["queue_md"]).replace("QUEUE.md", "queue.lock")
    if os.path.exists(p):
        try:
            pid = int(read_text(p).strip())
            if pid != os.getpid():                        # our own lock after a restart in place is not another queue
                os.kill(pid, 0); raise SystemExit(f"another queue is running (pid {pid}, {p})")
        except (ValueError, ProcessLookupError, PermissionError): pass
    write_text(p, str(os.getpid())); return p

def run_queue(cfg, once=False, dry=False, runner=None, restart=True):
    def log(msg):
        line = f"{time.strftime('%F %T')} [queue] {msg}"; print(line, flush=True)
    cat = expand(cfg["catalog"])
    passes = cfg["passes"] or [cfg["effort"]]
    for e in passes + cfg["sample_passes"]: level(e)
    rows = read_catalog(cat)
    if dry:
        print(f"mode {cfg['mode']}; passes {passes}")
        for e in passes:
            todo = pending_batches(rows, e, cfg["mode"], pass_repos(cfg, e), sample_finished_urns(cfg, rows, e))
            print(f"\npass {e}: {len(todo)} pending batch(es):")
            for b, rs in todo[:12]:
                print(f"  wave {rs[0]['wave']:>2} rank {rs[0]['rank']:>3}  {b:16} {sum(int(r['greek_words'] or 0) for r in rs):>9} words  {len(rs)} work(s)  {rs[0]['author'][:30]}")
            if len(todo) > 12: print(f"  ... {len(todo) - 12} more")
        samples = pending_samples(cfg, rows, read_sample_state(cfg))
        if cfg["sample"]:
            print(f"\nsampled passes {cfg['sample_passes']}: {len(samples)} run(s) pending (work-major):")
            for e, n, rs in samples: print(f"  {n:24} {e:7} {sum(int(r['greek_words'] or 0) for r in rs):>9} words  {len(rs)} work(s)")
        if cfg.get("deadline"): print(f"\ndeadline {cfg['deadline']}: nothing is started that would finish after it at the slower of the measured and planning pace")
        picked, skipped = pick(cfg, rows, read_sample_state(cfg))
        e, b, brows = picked[:3] if picked else (None, None, None)
        if b:
            print(f"\nwork.json for the first batch ({b}, effort {e}):"); print(json.dumps(work_config(b, brows, cfg, e), ensure_ascii=False, indent=1))
        p, hours = estimate(cfg, rows)
        print(f"\nestimates: {hours:,.1f} h of pending work over {len(passes)} pass(es); table in {p}")
        fails, warns = preflight(cfg)
        print("\npreflight: " + ("ok" if not fails else "FAIL")); [print(f"  fail: {f}") for f in fails]; [print(f"  note: {w}") for w in warns]
        return 0
    lk = lock(cfg)
    try:
        while True:
            if stop_requested(cfg): log("STOP file found; exiting between batches (remove nothing: the file is consumed)"); queue_note(cfg, "stopped on request (STOP file)"); return 0
            fresh, broken = code_changed(CODE)
            for f in broken: log(f"{os.path.basename(f)} changed on disk but does not compile; running on with the loaded code until it does")
            if fresh and restart:
                names = ", ".join(os.path.basename(f) for f in fresh)
                log(f"{names} changed on disk; restarting in place to take the new code (same PID and lock; no running stage is interrupted)")
                queue_note(cfg, f"restarted in place: {names} changed"); restart_in_place()
            if os.path.exists(cfg["_path"]): cfg = load_config(cfg["_path"])   # re-read between batches: passes, sample, deadline may change
            rows = read_catalog(cat)                      # re-read between batches: the user may reorder or pause
            state = read_sample_state(cfg)
            fails, warns = preflight(cfg)
            for w in warns[1:]: queue_note(cfg, f"warning: {w}")
            if fails:
                for f in fails: log(f"preflight: {f}")
                queue_note(cfg, "stopped at preflight: " + "; ".join(fails)); return 3
            picked, skipped = pick(cfg, rows, state)
            if not picked and waiting_until(cfg, rows, state):
                due = waiting_until(cfg, rows, state); estimate(cfg, rows)
                log(f"nothing else fits before the deadline; waiting until {time.strftime('%F %H:%M', time.localtime(due))} for the item(s) marked not_before" + (f"; {len(skipped)} item(s) skipped by the deadline" if skipped else ""))
                queue_note(cfg, f"waiting until {time.strftime('%F %H:%M', time.localtime(due))} for the not_before item(s)")
                while time.time() < due and not stop_requested(cfg): time.sleep(min(60, max(1, due - time.time())))
                if once: return 0
                continue
            if not picked:
                estimate(cfg, rows)
                if skipped:
                    b, e, h = skipped[0]
                    log(f"deadline {cfg['deadline']}: none of the {len(skipped)} pending item(s) finishes before it (first: {b} at {e}, {h:,.1f} h); the queue is done")
                    queue_note(cfg, f"deadline {cfg['deadline']}: {len(skipped)} pending item(s) left unstarted; the queue is done")
                else: log("nothing pending in any pass; the queue is done"); queue_note(cfg, "nothing pending in any pass; the queue is done")
                return 0
            effort, batch, brows, kind = picked
            if skipped: log(f"deadline {cfg['deadline']}: skipped {len(skipped)} item(s) that would not finish in time, e.g. {skipped[0][0]} at {skipped[0][1]} ({skipped[0][2]:,.1f} h)")
            log(f"pass {effort}, {'sample' if kind == 'sample' else 'batch'} {batch}: {len(brows)} work(s), {sum(int(r['greek_words'] or 0) for r in brows)} Greek words, wave {brows[0]['wave']} rank {brows[0]['rank']}")
            log(queue_eta(cfg, rows, effort, brows))
            try:
                status, note, effort, hours, split, left_out = run_batch(batch, brows, cfg, log, runner, effort)
            except OllamaDown as e:
                log(f"{e}; exiting so the service restarts and resumes"); queue_note(cfg, f"{batch}: {e}; will resume"); return 3
            rows = read_catalog(cat)
            for urn, why in split.items(): set_status(rows, batch, "quarantine", why, urns=[urn])   # works that failed the input checks on their own
            if kind == "sample":
                write_sample_state(cfg, record_sample(read_sample_state(cfg), batch, effort, status, note, hours, left_out)); samples_md(cfg, rows)
                if split: write_catalog(rows, cat)
            else:
                set_status(rows, batch, status, note, effort if status != "quarantine" else None, hours, urns=[r["urn"] for r in brows if r["urn"] not in split])
                for urn, why in left_out.items(): set_status(rows, batch, status, "; ".join(filter(None, [why, note])), urns=[urn])   # the row says which file the work ran without
                write_catalog(rows, cat)
            if left_out: queue_note(cfg, f"{batch}: {len(left_out)} work(s) ran without edition file(s) that failed the input checks: " + "; ".join(f"{u.split(':')[-1]}: {w}" for u, w in left_out.items()))
            if split: queue_note(cfg, f"{batch}: {len(split)} work(s) quarantined by the input checks; the batch ran without them: " + "; ".join(f"{u.split(':')[-1]}: {w}" for u, w in split.items()))
            if status == "quarantine":
                queue_note(cfg, f"{batch} quarantined: {note}")
                q = {}; words = sum(int(r["greek_words"] or 0) for r in brows)
                queue_line(cfg, batch, words, 0, q, False, status, "", note, effort)
            estimate(cfg, rows)
            log(f"batch {batch}: {status} at effort {effort}" + (f" ({note})" if note else ""))
            state = read_sample_state(cfg); hit = stop_after_hit(cfg, batch, rows, state, effort)
            if hit:
                qp = quarantined_parts(cfg, hit, rows, state)
                log(f"stop_after {hit}: its last run has finished; exiting between batches" + (f"; {len(qp)} run(s) of it quarantined: {', '.join(qp)}" if qp else ""))
                queue_note(cfg, f"stopped after {hit} (stop_after)" + (f"; {len(qp)} run(s) of it quarantined and waiting for a requeue: {', '.join(qp)}" if qp else "")); return 0
            if once: return 0
    finally:
        if os.path.exists(lk) and read_text(lk).strip() == str(os.getpid()): os.remove(lk)

SERVICE = """[Unit]
Description=translate_kit Greek queue (GREEK_PLAN.md 4.11)
After=network.target

[Service]
WorkingDirectory={kit}
ExecStart=/usr/bin/python3 {kit}/runqueue.py run
Restart=always
RestartSec=300

[Install]
WantedBy=default.target
"""

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["run", "estimate", "check", "pin", "service", "requeue", "reexport", "audit", "reference"])
    ap.add_argument("batches", nargs="*", help="requeue: batch value(s) to set back to pending (a quarantined or stale batch after the cause is fixed); reexport: the finished batches or samples to re-export (default: every finished run); audit: the finished reviewed runs to read independently (default: every one without a current reading); reference: the work directory whose independent reading sets the gate's reference")
    ap.add_argument("--redo", action="store_true", help="requeue: also a finished batch, run again from its files (after an assembly, export or source-adapter fix; chunks whose text changed are translated again)")
    ap.add_argument("--stage", choices=K.RETIRABLE, default=None, help="requeue --redo: first set the finished work back to before this stage (kit.py retire), so the run redoes it and the stages after it with the current code")
    ap.add_argument("--effort", choices=LEVELS, default=None, help="requeue, reexport, audit: only the batches and sample levels finished at this level")
    ap.add_argument("--last", action="store_true", help="requeue --redo: the sample level runs after every other pending sample (a redo of a served run that must not delay new work)")
    ap.add_argument("--defer-refresh", action="store_true", help="reexport: no viewer refresh now; the re-exported URNs are written to viewer_pending.json and ride along with the running queue's next refresh (safe while a queue works)")
    ap.add_argument("--config", default="works/_greek/queue.json")
    ap.add_argument("--once", action="store_true", help="run: one batch, then exit")
    ap.add_argument("--dry-run", action="store_true", help="run: print the order, the first work.json and the preflight; change nothing")
    ap.add_argument("--timing", action="store_true", help="check: also time three concurrent calls against one (uses the GPU for about a minute)")
    a = ap.parse_args(argv)
    if a.cmd == "service":
        print(SERVICE.format(kit=KIT))
        print("# install (the user):\n#   mkdir -p ~/.config/systemd/user && python3 runqueue.py service | sed '/^#/d' > ~/.config/systemd/user/translate-queue.service\n"
              "#   systemctl --user daemon-reload && systemctl --user enable --now translate-queue\n"
              "#   sudo loginctl enable-linger $USER          # start without a login after a reboot\n"
              "#   sudo usermod -aG docker $USER              # only if the viewer refresh should run (docker without sudo)\n"
              "# The preflight waits for Ollama by exiting with code 3; systemd restarts the queue after RestartSec.", file=sys.stderr)
        return 0
    cfg = load_config(a.config)
    if a.cmd == "requeue":
        n = requeue(cfg, a.batches, a.redo, a.stage, a.effort, last=a.last); print(f"{n} row(s) set back to pending"); return 0 if n else 1
    if a.cmd == "reexport":
        n = reexport(cfg, a.batches or None, a.effort, defer=a.defer_refresh); print(f"{n} run(s) re-exported (assemble + export with the current code; the user commits)"); return 0 if n else 1
    if a.cmd == "audit":
        n = audit(cfg, a.batches or None, a.effort); print(f"{n} run(s) read independently and re-exported (the user commits)"); return 0 if n else 1
    if a.cmd == "reference":
        if len(a.batches) != 1: raise SystemExit("reference needs one work directory")
        g = set_reference(cfg, a.batches[0]); print(json.dumps(g, indent=1)); return 0
    if a.cmd == "pin":
        print(json.dumps(pin(cfg), indent=1)); return 0
    if a.cmd == "estimate":
        rows = read_catalog(expand(cfg["catalog"])); p, hours = estimate(cfg, rows)
        pc, src = pace(cfg, rows)
        print("pace (Greek words per hour): " + "; ".join(f"{e} {pc[e]:,.0f} ({src[e]})" for e in LEVELS))
        print(f"{hours:,.1f} h ({hours / 24:,.1f} days) of pending work over the configured pass(es); table written to {p}"); return 0
    if a.cmd == "check":
        fails, warns = preflight(cfg, timing=a.timing)
        for w in warns: print(f"note: {w}")
        for f in fails: print(f"FAIL: {f}")
        return 1 if fails else 0
    return run_queue(cfg, once=a.once, dry=a.dry_run)

if __name__ == "__main__":
    sys.exit(main())
