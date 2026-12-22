#!/usr/bin/env python3
"""
translate_kit — high-fidelity book translation with local Ollama models.

Reference work: Ibn Khaldūn's Muqaddimah (works/muqaddimah). One work = one directory
holding work.json (config), glossary.tsv, and src/units.json (the source text, made
by sources.py). Per chunk (~250 source words, paragraph-bounded):

  draft_<k>   every drafting model    independent drafts (own rolling continuity)
  final_0     synthesis model         decides every sentence from the source, drafts
                                      used as witnesses (continuity = previous final)
  review_k    every reviewer model    independent strict fidelity reviews, merged by
                                      quoted source text with an agreement count, plus
                                      mechanical checks; passes only if nothing flagged
  final_k+1   synthesis model         revision: fixes only the flagged problems it
                                      judges real; up to max_rounds rounds
  polish      synthesis model         fluency: rewrites only sentences an editor (who
                                      sees only the translation) finds unclear; kept
                                      only if a fresh cross-review is not worse
  repair      synthesis model         exact edits for issues 2+ reviewers agree on and
                                      failing checks; kept only if a cross-review shows
                                      fewer agreed problems and no higher total burden
  names       every reviewer model    name-spelling conformance, work-wide: spellings that
                                      differ only in diacritics, apostrophes or hyphens are
                                      unified to the glossary's form, else to the form the
                                      models vote for under the language's convention

Stages run work-wide with one model resident at a time; every output is a file under
<work>/work/, so any stage can be stopped and resumed; a chunk whose text differs from the text it had
when the work was last chunked loses its files and is translated again. See README.md.

Usage:
  kit.py chunk    --work DIR            # src/units.json -> chunks.json
  kit.py glossary --work DIR            # model-built glossary (also runs automatically)
  kit.py run      --work DIR [--limit N]   # drafts, synthesis, review/revise rounds
  kit.py polish   --work DIR [--limit N]   # fluency pass (after run)
  kit.py repair   --work DIR [--limit N]   # targeted repair of agreed issues (after polish)
  kit.py names    --work DIR [--limit N]   # name-spelling conformance (after repair)
  kit.py all      --work DIR [--limit N]   # run + polish + repair + names + assemble
  kit.py assemble --work DIR [--limit N]   # book + quality report from what exists
  kit.py eval     --work DIR [--sample N] [--against DIR2]   # quality numbers (see README)
  kit.py status   --work DIR
  kit.py prompts  --work DIR            # print the system prompts (for review)
"""
import argparse, unicodedata, threading, collections, concurrent.futures as cf, json, math, os, re, sys, time, urllib.request

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, KIT)
import langs, glossary as G, sources
from util import read_json, read_text, write_json, write_text

HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
VERSION = "1.3.0"
DEFAULTS = {
    "source_lang": "ar", "source_lang_name": "Arabic", "target_lang_name": "English",
    "title": "", "author": "",
    "models": {"drafters": {"a": "gemma4:31b", "b": "muse-glimmer:latest", "c": "granite4.1:30b"},
               "synth": "gemma4:31b", "reviewers": "drafters"},
    "max_rounds": 2, "repair_rounds": 8, "repair_min_gain": 0.05, "parallel": 3,
    "effort": "high",                         # low | medium | high: preset in EFFORT below (METHOD 13); a work's own keys override it
    "glossary_build": True, "polish": True, "names": True,   # stages a preset switches off
    "review_batch": {},                       # reviewer key -> passages per review call (default 1); see METHOD 11
    "options_by_model": {},                   # model tag -> option overrides (e.g. a smaller num_ctx); see METHOD 11
    "chunk": {"target_words": 250, "max_words": 360, "min_tail": 70},
    "context_tail_chars": 700,
    "length_ratio": [0.5, 3.0],           # fallback bounds; replaced by calibration from the drafts
    "single_draft_retries": 3,            # effort low: redrafts of a chunk whose draft fails a hard mechanical check
    "register": "Formal, plain scholarly {TGT}; no archaism, no contractions.",
    "style_rules": [],                    # optional extra rules (not needed: defaults are generic)
    "entries": None,                      # True: a commentary, scholia or lexicon, a sequence of entries whose headwords and discussed words stay in the
                                          # source script (entry_text, entry_checks; METHOD 2); False: never; None: decided from the source's shape
    "count_rules": [],                    # [{"source": regex, "target": regex, "label": str}]
    "glossary": "glossary.tsv",
    "heading_marker": "§",
    "cite_marks": None,                   # ["⟦", "⟧"]: passage citations from the cts adapter carried through the pipeline (GREEK_PLAN 4.3); None = off
    "cts": None,                          # identifiers of the CTS edition the exporter builds for a work without a native citation scheme
                                          # ({"namespace", "textgroup", "work", "edition", "lang"}); None = derived from author, output name, language
    "ollama_options": {"temperature": 0, "num_ctx": 16384, "num_predict": 4096, "repeat_penalty": 1.05},
    "output_name": "translation.md",
    "book_header": "",
}


# ====================================================================== configuration
# Effort levels (METHOD 13). Each preset fills the keys the work does not set itself.
#   low:    one model, one draft (the synthesis model drafts; mechanical checks only; no glossary,
#           review, fluency, repair or names stage; the book says the text is unreviewed)
#   medium: the full model set with one review round and revision, no fluency pass, no repair
#   high:   the complete pipeline (DEFAULTS)
# A medium work raised to high resumes from its files (same drafts, synthesis, round 0 and 1); a low
# work shares nothing with the others (its drafts are made without a glossary) and is kept apart.
EFFORT = {
    "low": {"glossary_build": False, "max_rounds": 0, "polish": False, "repair_rounds": 0, "names": False},   # models: one draft by `synth`, unreviewed (Work.__init__)
    "medium": {"max_rounds": 1, "polish": False, "repair_rounds": 0},
    "high": {},
}

class Work:
    def __init__(self, d):
        self.dir = os.path.abspath(d)
        cfg = read_json(f"{self.dir}/work.json")
        effort = cfg.get("effort", DEFAULTS["effort"])
        if effort not in EFFORT: raise SystemExit(f"{self.dir}/work.json: effort must be one of {sorted(EFFORT)}, not {effort!r}")
        preset = EFFORT[effort]
        self.cfg = {**DEFAULTS, **preset, **cfg}
        models = {**DEFAULTS["models"], **cfg.get("models", {})}       # the work's set of models at every level (the kit's defaults unless work.json names others)
        self.all_drafters = dict(models["drafters"])                   # at effort low: the fallback models for a chunk the drafter cannot get right, and the eval judges
        if effort == "low": models = {**models, "drafters": {"a": models["synth"]}, "reviewers": {}}   # one draft by the synthesis model, unreviewed (METHOD 13)
        self.cfg["models"] = models
        self.cfg["chunk"] = {**DEFAULTS["chunk"], **cfg.get("chunk", {})}
        self.cfg["ollama_options"] = {**DEFAULTS["ollama_options"], **cfg.get("ollama_options", {})}
        c = self.cfg
        self.lang = langs.get(c["source_lang"])
        self.SRC, self.TGT = c["source_lang_name"], c["target_lang_name"]
        self.marks = tuple(c["cite_marks"]) if c.get("cite_marks") else None
        self.MARK_RE = re.compile(re.escape(self.marks[0]) + r"\s*([^\s" + re.escape(self.marks[0]) + re.escape(self.marks[1]) + r"]+?)\s*" + re.escape(self.marks[1])) if self.marks else None   # a reference holds neither mark character
        title = re.sub(r"^(?:The|A|An) ", "", c["title"]) if c["author"] else c["title"]
        self.name = f"{c['author']}'s {title}" if c["author"] else c["title"]
        m = c["models"]
        self.drafters = m["drafters"]
        self.synth = m["synth"]
        self.reviewers = dict(self.drafters) if m["reviewers"] == "drafters" else m["reviewers"]
        self.judges = self.reviewers or dict(self.all_drafters)        # eval judges: a work without reviewers (effort low) is judged by its drafter set
        self.max_rounds, self.parallel = c["max_rounds"], int(os.environ.get("KIT_PARALLEL", c["parallel"]))
        self.stage = ""                                   # name of the running stage, for work/calls.jsonl
        self.eta = None                                   # RunEta when a command is running, for the progress lines
        self.review_batch = {k: int(v) for k, v in c.get("review_batch", {}).items()}
        self.options_by_model = c.get("options_by_model", {})
        self.repair_rounds = c["repair_rounds"]
        self.repair_min_gain = c["repair_min_gain"]
        self.work, self.out = f"{self.dir}/work", f"{self.dir}/out"
        self.gloss = self._load_glossary()
        self.names = self._load_names()
        self.count_rules = [(re.compile(r["source"]), re.compile(r["target"], re.I), r.get("label", "phrase"))
                            for r in c["count_rules"]]
        shape = entry_text(self.dir)                                          # the source's shape; work.json may overrule whether the text is entries
        self.entries = bool(shape) if c["entries"] is None else bool(c["entries"])
        self.entry_heads = self.entries and shape == "headwords"              # a lexicon: its headings are the headwords, owed in Greek
        self._build_prompts()

    def _load_glossary(self):
        """glossary.tsv as written by glossary.py: source, key, target, accept, mode, type."""
        p = f"{self.dir}/{self.cfg['glossary']}"
        rows = []
        if not os.path.exists(p): return rows
        for line in read_text(p).splitlines(keepends=True):
            if line.startswith("#") or line.startswith("source\t") or "\t" not in line: continue
            src, key, tgt, accept, mode, typ = (line.rstrip("\n").split("\t") + [""] * 6)[:6]
            rows.append({"src": src, "key": key.split(), "tgt": tgt, "mode": mode, "type": typ,
                         "accept": [a for a in accept.split(";") if a], "core": G.core(tgt),
                         "show": re.sub(r"\s*[\(\[][^)\]]*[\)\]]", "", tgt).strip() or tgt})
        return rows

    def _load_names(self):
        """Spelling map decided by the names stage (work/names.json): variant -> spelling."""
        p = f"{self.work}/names.json"
        return read_json(p).get("map", {}) if os.path.exists(p) else {}

    def chunk_gloss(self, text):
        """Glossary entries occurring in `text`, with their source counts. Names match exact
        word forms only (see langs.Lang.name_seq): no possessive suffixes, article kept."""
        seq, names = self.lang.seq(text), self.lang.name_seq(text)
        out = []
        for g in self.gloss:
            if g["type"] == "name":
                n = langs.count_term(names, g.setdefault("name_key", self.lang.name_key(g["src"])))
            else:
                n = langs.count_term(seq, g["key"])
            if n: out.append((g, n))
        # an entry whose every occurrence lies inside a longer matched entry (العبّاس inside
        # بني العبّاس) is not listed separately
        def inside(a, b):
            ka = a.get("name_key") or a["key"]; kb = b.get("name_key") or b["key"]
            return len(kb) > len(ka) and any(kb[i:i + len(ka)] == ka for i in range(len(kb) - len(ka) + 1))
        return [(g, n) for g, n in out if not any(inside(g, h) and n <= m for h, m in out if h is not g)]

    def gloss_block(self, text, release=()):
        """Per-passage terminology block for the user prompt (only entries that occur).
        Entries in `release` (released for this passage by the repair stage) are shown as
        preferred renderings, not mandatory ones."""
        es = [(dict(g, mode="soft") if g["src"] in release and g["mode"] == "hard" else g, n)
              for g, n in self.chunk_gloss(text)]
        if not es: return ""
        # renderings are shown without parenthetical transliterations: models otherwise repeat
        # "(ʿumrān)" at every occurrence, which reviewers rightly flag as an addition
        terms = [f"  {g['src']} = {g['show']}" for g, _ in es if g["mode"] == "hard" and g["type"] != "name"]
        forms = [f"  {g['src']} = {g['show']}" for g, _ in es if g["mode"] == "count"]
        names = [f"  {g['src']} = {g['show']}" for g, _ in es if g["type"] == "name" and g["mode"] != "soft"]
        usual = [f"  {g['src']} = usually \"{g['show']}\" (choose by sense)" for g, _ in es if g["mode"] == "soft"]
        parts = []
        if terms: parts.append("Mandatory terminology:\n" + "\n".join(terms))
        if forms: parts.append("Fixed formulas (render every occurrence exactly so):\n" + "\n".join(forms))
        if names: parts.append("Names (spell exactly so):\n" + "\n".join(names))
        if usual: parts.append("Preferred renderings:\n" + "\n".join(usual))
        return "[Terminology for this passage]:\n" + "\n".join(parts) + "\n\n"

    # ------------------------------------------------------------------ prompts
    def cite_ids(self, text):
        """Citation references in `text`, in order; the heading marker (e.g. ⟦#⟧) is not one:
        the heading rule asks for a '## ' line in its place, so it must not be required back."""
        return [m for m in self.MARK_RE.findall(text) if self.mark(m) != self.cfg["heading_marker"]]

    def mark(self, ref): return f"{self.marks[0]}{ref}{self.marks[1]}" if self.marks else ""
    def plain_marks(self, text):
        """The text with the editor's own use of the mark characters set as ASCII double brackets (`[[`, `]]`):
        Westcott and Hort's ⟦ ⟧ around the passages they hold interpolated (Luke 24.6, 24.12, 24.36) are the
        same characters as the kit's citation marks, and an opening one left at a block's end read as the start of
        the next mark (reference "⟦24.6": the export found no such passage, 2026-12-20). English Bibles print such
        brackets as [[ ]], so the sign stays in the text and the marks stay unambiguous."""
        return text.replace(self.marks[0], "[[").replace(self.marks[1], "]]") if self.marks else text
    def cite_rule(self):
        if not self.marks: return ""
        return (f"\n- Markers like {self.mark('3.12.4')} show where a cited passage begins. Copy each marker unchanged, "
                f"at the point of the {self.TGT} where that passage begins, in the same order; add none and drop none.")
    def ignore_marks(self):
        return f" Ignore citation markers like {self.mark('3.12.4')}; they are not text." if self.marks else ""
    def entry_rules(self):
        """The drafting rules of an entry-based text (self.entries): the headwords and the words a note
        discusses are the object of the text, so they stay in the source script with a gloss; the low pass
        of 2026-11 transliterated them and the high run of 2026-12 translated them away (GREEK_PLAN 4.6)."""
        if not self.entries: return ""
        SRC, TGT = self.SRC, self.TGT
        return (f"\n- The text is a commentary or lexicon: a sequence of entries, each on a word or passage of another text. An entry's headword, "
                f"the {SRC} word or phrase before \"]\", is copied exactly in {SRC} script, then \"]\", and is neither translated nor transliterated; "
                f"the note after it is translated. A heading that is a headword (a {SRC} word or phrase on its own) is copied in {SRC} script after "
                f"\"## \", with its {TGT} meaning in parentheses."
                f"\n- A {SRC} word the note discusses as a word (a reading, a form, an accent, a breathing, a spelling, a word to be read or written "
                f"otherwise) stays in {SRC} script exactly as the passage has it, followed by its {TGT} meaning in single quotation marks at its first "
                f"occurrence in the entry. Never transliterate a {SRC} word into Latin letters. The commentator's own sentences and the lines he quotes are translated.")
    def entry_review(self):
        if not self.entries: return ""
        return (f" In this text (a commentary or lexicon) a headword before \"]\", a heading that is a headword, or a word the note discusses as a word is "
                f"kept in {self.SRC} script on purpose: that is correct, not an OMISSION; a {self.SRC} word transliterated into Latin letters is a MISTRANSLATION.")
    def entry_fluency(self):
        return f" Ignore words in {self.SRC} script; they are kept on purpose." if self.entries else ""

    def _build_prompts(self):
        SRC, TGT, W, H = self.SRC, self.TGT, self.name, self.cfg["heading_marker"]
        extra = "".join(f"\n- {r}" for r in self.cfg["style_rules"]) + self.entry_rules()
        hcite = f" (a citation marker before {H} stays first: {self.mark('3.12.4')} ## …)" if self.marks else ""
        style = f"""Rules:
- Translate faithfully and completely, sentence by sentence in source order. Add nothing, omit nothing, do not summarize, explain or modernize.
- {self.cfg['register'].format(TGT=TGT, SRC=SRC)}
- Keep the author's connectives and transitions, and his cross-references ("as we have mentioned", "as will be explained").
- Keep every formula (blessing, invocation, honorific) that is in the {SRC}, in full, and add none that is not.
- Scriptural and other quotations: translate afresh from the {SRC} as quoted, in quotation marks; keep any reference given in the text.
- Verse: translate line for line as literal prose, one line per verse line.
- Use the terminology list given with the passage exactly; spell proper names consistently.{extra}
- Lines beginning with {H} are headings: render each as one line beginning with "## "{hcite}.{self.cite_rule()}"""
        no_copy = (f"Translate ONLY from the {SRC} supplied. Never reproduce, paraphrase or recall any published "
                   f"translation of this work; such translations may be protected by copyright and must not appear in your output.")
        self.SYS_DRAFT = f"""You are a scholarly translator of {SRC} into {TGT}, translating {W}.
{no_copy}
{style}
Output ONLY the {TGT} translation of the passage: no preamble, notes, or {SRC}."""
        self.SYS_SYNTH = f"""You are the final translator of a new {TGT} translation of {W}. You receive one {SRC} passage and several independent draft translations of it. The drafts are witnesses, not authorities: each may contain errors, omissions or additions.
Procedure: go through the {SRC} sentence by sentence. For each sentence, compare what the drafts say against the {SRC} itself and write the rendering the {SRC} supports. Where the drafts agree and the {SRC} supports them, use the clearest wording. Where they disagree, decide from the {SRC} words alone. Never include anything that is not in the {SRC}, even if all drafts include it; never omit anything that is in the {SRC}, even if all drafts omit it.
{no_copy}
{style}
Output ONLY the final {TGT} translation of the passage: no preamble, notes, draft labels, or {SRC}."""
        self.SYS_REVIEW = f"""You are a strict fidelity checker comparing a {TGT} translation with its {SRC} source ({W}). Go through the {SRC} sentence by sentence and check the {TGT} against it.
Report every content problem:
  OMISSION — {SRC} content missing from the {TGT}
  ADDITION — {TGT} content with no basis in the {SRC} (including added formulas or explanations)
  MISTRANSLATION — a {TGT} rendering that changes the meaning (wrong subject/object, who did what to whom, reversed relation, wrong negation, wrong word sense in context, wrong name or number)
Do not report style or wording that preserves the meaning.{self.ignore_marks()}{self.entry_review()}
If there is no problem, output exactly: OK
Otherwise output one line per problem, in this format and nothing else:
- TYPE | {SRC}: «quoted {SRC} words» | {TGT}: «quoted {TGT} words» | problem in one sentence"""
        self.SYS_REVISE = f"""You are revising a {TGT} translation of a passage of {W} against the {SRC} source. You receive the {SRC}, the current {TGT}, and a list of POSSIBLE problems from several independent reviewers and from automatic checks; each problem says how many reviewers raised it.
Reviewers are often wrong, though a problem raised by several reviewers is more likely real. For each listed problem, check the {SRC} yourself:
 - if it is real, fix it with the smallest change that makes the {TGT} faithful;
 - if it is not real, leave that part unchanged.
Change nothing that is not affected by a real problem. {no_copy}
{style}
Output ONLY the complete revised {TGT} translation: no preamble, no list of changes, no {SRC}."""
        self.SYS_FLUENCY = f"""You are an editor reading a {TGT} translation of a {SRC} book ({W}). You do NOT have the original.
List every sentence that is ungrammatical, unclear, or could be read in more than one way in {TGT}. Do not list sentences that are merely formal or long; do not propose rewrites. Ignore headings (lines starting with ##).{self.ignore_marks()}{self.entry_fluency()}
If there are none, output exactly: OK
Otherwise output one line per sentence, in this format and nothing else:
- «the sentence, copied exactly» | reason in a few words"""
        self.SYS_FLUENCY_FIX = f"""You are improving the {TGT} of specific sentences in a translation of {W}. You receive the {SRC} passage, the current {TGT}, and a list of sentences an editor found unclear or ungrammatical.
Rewrite ONLY the listed sentences so that they read as clear, grammatical {TGT} in the same register while saying exactly what the {SRC} says: add nothing, omit nothing, keep every connective, formula, name, mandated term and word in {SRC} script. If a listed sentence is already acceptable, leave it out. {no_copy}
Use the terminology list given with the passage.
Output ONLY a JSON array, with each "old" copied exactly from the current {TGT}:
[{{"old": "…", "new": "…"}}]"""
        self.SYS_REPAIR = f"""You are correcting specific errors in a {TGT} translation of a passage of {W}. You receive the {SRC} passage, the current {TGT}, and a list of problems raised by several independent reviewers or by automatic checks.
For each problem, check the {SRC} yourself:
 - if it is real, correct it with the smallest edit: replace the affected phrase or sentence of the {TGT} with a corrected version that says exactly what the {SRC} says (for an omission, replace the neighbouring words with those words plus the missing content);
 - if it is not real, make no edit for it.
Change nothing else. Keep every connective, formula and name. A term listed as "usually" may be rendered differently where the context requires another sense. {no_copy}
Output ONLY a JSON array, with each "old" copied exactly from the current {TGT} and long enough to occur only once:
[{{"old": "…", "new": "…"}}]
If no problem is real, output: []"""
        self.SYS_VERIFY = f"""You are checking objections that one reviewer raised against a {TGT} translation of a passage of {W}. Reviewers are often wrong: they misread the {SRC}, object to acceptable wording, or report a problem that is not there.
For each numbered objection, check the {SRC} and the {TGT} yourself. Answer VALID only if the {TGT} really omits, adds or changes the meaning of the {SRC} as the objection says; otherwise answer INVALID.
Output one line per objection, in this format and nothing else:
N | VALID or INVALID | reason in a few words"""
        self.SYS_SENSE = f"""You check whether glossary renderings fit one passage of {W}. A glossary gives each {SRC} term one {TGT} rendering for the whole work, but a word can be used in another sense in a particular passage.
For each listed term, read how it is used in THIS {SRC} passage. Answer YES if the given rendering expresses its sense here, NO if the word is used here in a different sense, so that the rendering would be wrong. If the term itself does not occur in the passage (only a word that resembles it, or another word of the same stem), answer NO.
Output one line per term, in this format and nothing else:
term | YES or NO | reason in a few words"""
        self.SYS_NAMES = f"""You are making the spelling of proper names consistent in a {TGT} translation of {W}. You receive numbered groups of spellings that occur in the translation and differ only in diacritics, apostrophes, hyphens or the article, each with a passage where it occurs. The spellings in a group are usually one name written inconsistently, but they can be different names or ordinary words.
For each group decide: (1) whether all its spellings are the same name or word; (2) if so, the one spelling to use everywhere, following this convention: {self.lang.translit} Prefer one of the listed spellings; give another only if the convention requires it, and keep the same letters.
Output ONLY a JSON array, one object per group, in this format:
[{{"group": 1, "same": true, "spelling": "..."}}, {{"group": 2, "same": false, "spelling": ""}}]"""

    # ------------------------------------------------------------------ files
    def path(self, cid, name): return f"{self.work}/{cid}/{name}"
    def has(self, cid, name):
        p = self.path(cid, name); return os.path.exists(p) and os.path.getsize(p) > 0
    def rd(self, cid, name): return read_text(self.path(cid, name))
    def wr(self, cid, name, s):
        """Atomic write through a temporary file of this thread's own, so two threads writing the
        same record at once (a chunk two evaluation blocks share, judged by parallel judges) both
        succeed and the last one stands."""
        os.makedirs(f"{self.work}/{cid}", exist_ok=True)
        tmp = f"{self.path(cid, name)}.{os.getpid()}.{threading.get_ident()}.tmp"
        write_text(tmp, s); os.replace(tmp, self.path(cid, name))
    def chunks(self, limit=None, sample=None):
        """All chunks; the first `limit`; or `sample` blocks of 4 consecutive chunks spread
        evenly over the work (pilots and evaluation that cover every kind of text). A work shorter
        than the blocks ask for is sampled whole: no chunk is listed twice, so a judgment is counted
        once and the sample is at most the work."""
        cs = read_json(f"{self.dir}/chunks.json")
        if sample:
            starts = sorted({max(0, int(i * (len(cs) - 4) / max(1, sample - 1))) for i in range(sample)})
            picked = sorted({j for st in starts for j in range(st, min(st + 4, len(cs)))})
            return [cs[j] for j in picked]
        return cs[:limit]

    def chunk(self, cid):
        if not hasattr(self, "_by_id"): self._by_id = {c["id"]: c for c in self.chunks()}
        return self._by_id[cid]

    # ------------------------------------------------------------------ logging
    def log(self, msg):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        print(line, flush=True)
        with open(f"{self.dir}/run.log", "a") as f: f.write(line + "\n")


def hms(s):
    s = max(0, int(s)); return f"{s//3600}:{s%3600//60:02d}:{s%60:02d}"

class Progress:
    def __init__(self, w, name, total):
        self.w, self.name, self.total, self.done, self.t0 = w, name, total, 0, time.monotonic()
        w.stage = name
        self.win = collections.deque(maxlen=30)
        if w.eta: w.eta.start(name, total)
    def tick(self, label=""):
        self.done += 1; self.win.append(time.monotonic())
        span = self.win[-1] - self.win[0] if len(self.win) > 1 else 0
        rate = (len(self.win) - 1) / span if span else 0
        eta = (self.total - self.done) / rate if rate else 0
        line = (f"{self.name} {self.done}/{self.total} ({100*self.done/max(1,self.total):.1f}%) {label} | "
                f"elapsed {hms(time.monotonic()-self.t0)} | stage ETA {hms(eta)}")
        if self.w.eta: line += " | " + self.w.eta.text(eta)
        write_text(f"{self.w.dir}/STATUS.txt", line + "\n")
        if self.done % 10 == 0 or self.done == self.total: self.w.log(line)
        if self.done == self.total and self.w.eta: self.w.eta.finish()


# ====================================================================== run ETA
PACE = {   # planning wall seconds per item (passage, pair) at the default parallelism, by model name prefix;
           # measured values in work/pace.json replace them as stages finish (METHOD 14)
    "gemma4": {"gen": 5.0, "rev": 2.5, "judge": 3.5},
    "muse-glimmer": {"gen": 22.0, "rev": 13.5, "judge": 18.0},
    "granite4.1": {"gen": 4.5, "rev": 3.5, "judge": 1.0},
    "*": {"gen": 15.0, "rev": 10.0, "judge": 10.0},
}
ROUND_FRACTION = {1: 0.95, 2: 0.8}       # share of chunks a review round sends to revision (round 3+: 0.7)
REPAIR_FRACTION, REPAIR_SHRINK = 0.5, 0.75   # share of chunks with agreed issues at repair 1; round-to-round shrink until measured
RETEST_VERIFY_FRACTION = 0.8   # share of chunks whose independent reading has a single-reviewer issue to verify (270 of 351 chunks in four finished high runs, 2026-12-01)
PACE_MIN_ITEMS = 30            # a stage this small says little about a model's pace
PACE_PERCENTILE = 0.9          # the history's planning pace: the finished run at this rank (one run in ten was slower)
PACE_GAP = 60.0                # planning wall seconds between two planned stages: model swaps, assembly, the stages the plan does not know

def pace_history(root, exclude=None):
    """The measured paces of the finished runs under `root`, every `*/work/pace.json` but the one
    under `exclude`: for each model|kind the pace at the PACE_PERCENTILE rank (nearest rank, from
    the fastest) of the runs that measured it on at least PACE_MIN_ITEMS items, so the worst
    reasonable case rather than the slowest work ever run, or the item-weighted mean of all of them
    when no run measured that many; the between-stage gap (key `gap`) the same way. A run plans
    with its own measurements first, then this history, then the planning table PACE."""
    import glob
    obs = {}
    skip = os.path.abspath(os.path.join(exclude, "work", "pace.json")) if exclude else None
    for f in glob.glob(os.path.join(root, "*", "work", "pace.json")):
        if skip and os.path.abspath(f) == skip: continue
        try: d = read_json(f)
        except Exception: continue
        for k, v in (d or {}).items():
            try: sec, n = float(v[0]), int(v[1])
            except Exception: continue
            if n > 0 and sec >= 0: obs.setdefault(k, []).append((sec, n))
    out = {}
    for k, runs in obs.items():
        big = sorted(sec / n for sec, n in runs if n >= PACE_MIN_ITEMS)
        out[k] = big[max(0, math.ceil(PACE_PERCENTILE * len(big)) - 1)] if big else sum(sec for sec, _ in runs) / sum(n for _, n in runs)
    return out

def eta_plan(w, chunks, cmds, against=None):
    """The stages a command will run on `chunks`, in order, with the number of items each is
    expected to process and the kind of model call it makes. Already written outputs are not
    counted (a resumed run plans only what is left); sizes that depend on review outcomes use
    the planning fractions above until the run measures them. Every repair round is counted
    (the worst reasonable case), with the sizes shrinking from round to round."""
    S = []
    def step(name, model, kind, n, group=None):
        S.append({"name": name, "model": model, "kind": kind, "n": max(0.0, float(n)), "group": group})
    has = lambda c, f: w.has(c["id"], f)
    todo = lambda f: sum(not has(c, f) for c in chunks)
    if "run" in cmds:
        if not w.gloss and w.cfg["glossary_build"]:
            for key, m in w.drafters.items(): step(f"glossary_{key}", m, "gen", 72)   # discovery, rendering and critic over 24 samples
        for key, m in w.drafters.items(): step(f"draft_{key}", m, "gen", todo(f"draft_{key}.txt"))
        n0 = todo("final_0.txt")
        step("synth", w.synth, "gen", n0 if len(w.drafters) > 1 else n0 * 1.2)   # a single drafter redrafts failing passages
        for k in range(0, w.max_rounds + 1):
            if not w.reviewers: break
            pending = [c for c in chunks if not has(c, f"review_{k}.json")]
            if k:
                known = [c for c in pending if has(c, f"review_{k-1}.json")]
                n = sum(not review_passed(w, c["id"], k - 1) and not has(c, f"final_{k}.txt") for c in known) \
                    + (len(pending) - len(known)) * ROUND_FRACTION.get(k, 0.7)
                step(f"revise_{k}", w.synth, "gen", n, f"round{k}")
            else: n = len(pending)
            for key, m in w.reviewers.items(): step(f"review_{k}_{key}", m, "rev", n, f"round{k}")
    if "polish" in cmds and w.cfg["polish"] and w.reviewers:
        step("fluency_list", w.synth, "rev", todo("fluency_list.txt"))
        n = todo("polish.json")
        step("fluency_fix", w.synth, "gen", n, "polish")
        for key, m in w.reviewers.items(): step(f"review_p_{key}", m, "rev", n, "polish")
    if "repair" in cmds and w.repair_rounds and w.reviewers:
        n = len(chunks) * REPAIR_FRACTION
        for key, m in w.reviewers.items(): step(f"verify_{key}", m, "rev", n, "verify0")
        for r in range(1, w.repair_rounds + 1):
            if all(has(c, f"repair_{r}.json") for c in chunks): continue
            step(f"repair_{r}", w.synth, "gen", n, f"repair{r}")
            for key, m in w.reviewers.items(): step(f"review_r{r}_{key}", m, "rev", n, f"repair{r}")
            for key, m in w.reviewers.items(): step(f"verify_{key}", m, "rev", n, f"repair{r}")
            n *= REPAIR_SHRINK
    if "retest" in cmds and w.reviewers:
        for key, m in w.reviewers.items(): step(f"retest_{key}", m, "rev", todo(f"retest_{key}.txt"), "retest")
        for key, m in w.reviewers.items(): step(f"verify_{key}", m, "rev", len(chunks) * RETEST_VERIFY_FRACTION, "retest")
    if "eval" in cmds:
        for rival in (["other"] if against else list(w.drafters)):
            for key, m in w.judges.items(): step(f"eval_{rival}_{key}", m, "judge", len(chunks))
    return S

class RunEta:
    """Whole-command ETA, printed with every progress line: the current stage's own ETA plus
    the planned stages after it, each sized by eta_plan and timed at the model's measured pace
    (work/pace.json, written as stages finish), else the slowest pace the finished runs beside
    this work measured for that model and kind (`pace_history`), else the planning pace in PACE;
    plus, for every planned stage left, the gap between two planned stages (model swaps, the
    stages the plan does not know), measured the same way. When a stage starts, its real size
    replaces the planned one, and so do the sizes of the stages that depend on it (the reviews
    of a revision round, the checks of a repair round, the later repair rounds through the
    measured shrink). A stage the plan does not know counts only itself while it runs and falls
    into the gap afterwards. The figure is a worst reasonable case: every repair round is counted."""
    def __init__(self, w, chunks, cmds, against=None):
        self.w, self.file = w, f"{w.work}/pace.json"
        self.pace = read_json(self.file) if os.path.exists(self.file) else {}
        self.history = pace_history(os.path.dirname(os.path.abspath(w.dir)), exclude=w.dir)
        self.steps = eta_plan(w, chunks, cmds, against)
        self.i = self.t_stage = self.t_end = None
    def rate(self, model, kind):
        k = f"{model}|{kind}"
        if k in self.pace and self.pace[k][1]: return self.pace[k][0] / self.pace[k][1]
        if k in self.history: return self.history[k]
        for pre, t in PACE.items():
            if model.startswith(pre): return t[kind]
        return PACE["*"][kind]
    def gap(self):
        """Seconds between two planned stages: this run's own mean once three gaps are measured, else the history's, else PACE_GAP."""
        g = self.pace.get("gap")
        if g and g[1] >= 3: return g[0] / g[1]
        return self.history.get("gap", PACE_GAP)
    def start(self, name, total):
        idx = next((j for j, s in enumerate(self.steps) if s["name"] == name and not s.get("done")), None)
        if idx is None:                                         # a stage the plan does not know: slotted in here, the plan after it kept
            idx = (self.i + 1) if self.i is not None else 0
            self.steps.insert(idx, {"name": name, "model": "", "kind": "", "n": total, "group": None})
        for s in self.steps[:idx]: s["done"] = True            # stages before it that never started had nothing to do
        s = self.steps[idx]; s["n"] = float(total)
        self.i, self.t_stage = idx, time.monotonic()
        if s["model"] and self.t_end is not None:              # the time since the last planned stage ended
            sec, n = self.pace.get("gap", [0.0, 0])
            self.pace["gap"] = [round(sec + self.t_stage - self.t_end, 1), n + 1]
            try: write_json(self.file, self.pace)
            except Exception: pass
        if s["group"]:
            for t in self.steps[idx + 1:]:
                if t["group"] == s["group"]: t["n"] = float(total)
        m = re.match(r"repair_(\d+)$", name)
        if m:
            r = int(m.group(1)); prev = [t for t in self.steps if t["name"] == f"repair_{r-1}"]
            shrink = min(1.0, max(0.3, total / prev[0]["n"])) if prev and prev[0]["n"] else REPAIR_SHRINK
            n = float(total)
            for r2 in range(r + 1, self.w.repair_rounds + 1):
                n *= shrink
                for t in self.steps:
                    if t["group"] == f"repair{r2}": t["n"] = n
    def finish(self):
        if self.i is None: return
        s = self.steps[self.i]; s["done"] = True
        if s["model"]: self.t_end = time.monotonic()
        if s["model"] and s["n"]:
            k = f"{s['model']}|{s['kind']}"; sec, n = self.pace.get(k, [0.0, 0])
            self.pace[k] = [round(sec + self.t_end - self.t_stage, 1), n + int(s["n"])]
            try: write_json(self.file, self.pace)
            except Exception: pass
    def remaining(self, stage_eta=0.0):
        rem, gap = float(stage_eta), self.gap()
        for s in self.steps[(self.i + 1) if self.i is not None else 0:]:
            if not s.get("done") and s["model"] and s["n"]: rem += s["n"] * self.rate(s["model"], s["kind"]) + gap
        return rem
    def text(self, stage_eta=0.0):
        r = self.remaining(stage_eta)
        return f"run ETA {hms(r)} (~{time.strftime('%H:%M', time.localtime(time.time() + r))})"


# ====================================================================== provenance
def _sha(path):
    import hashlib
    if not os.path.exists(path): return None
    with open(path, "rb") as f: return hashlib.sha256(f.read()).hexdigest()[:16]

def write_manifest(w, action):
    """Append one record per invocation to <work>/work/manifest.jsonl: everything needed to
    reproduce or compare a run (model digests, Ollama version, kit version, inputs)."""
    def get(path):
        try:
            with urllib.request.urlopen(f"{HOST}{path}", timeout=10) as r: return json.load(r)
        except Exception: return {}
    tags = {m["name"]: m.get("digest", "")[:12] for m in get("/api/tags").get("models", [])}
    models = sorted(set(w.drafters.values()) | {w.synth} | set(w.reviewers.values()))
    commit = None
    try:
        import subprocess
        commit = subprocess.run(["git", "-C", KIT, "rev-parse", "--short", "HEAD"], capture_output=True,
                                text=True, timeout=5).stdout.strip() or None
        if commit and subprocess.run(["git", "-C", KIT, "status", "--porcelain", "--", "kit.py", "glossary.py", "langs.py",
                                      "sources.py", "util.py"], capture_output=True, text=True, timeout=5).stdout.strip():
            commit += "-dirty"                         # engine files differ from the commit
    except Exception: pass
    rec = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "action": action, "kit_version": VERSION,
           "kit_commit": commit, "ollama_version": get("/api/version").get("version"),
           "models": {m: tags.get(m, "MISSING") for m in models},
           "roles": {"drafters": w.drafters, "synth": w.synth, "reviewers": w.reviewers},
           "options": w.cfg["ollama_options"], "effort": w.cfg["effort"], "max_rounds": w.max_rounds, "repair_rounds": w.repair_rounds, "repair_min_gain": w.repair_min_gain,
           **({"mode": w.cfg["mode"]} if "mode" in w.cfg else {}),     # development | production, set by the queue (GREEK_PLAN 4.11)
           "inputs": {"units": _sha(f"{w.dir}/src/units.json"), "chunks": _sha(f"{w.dir}/chunks.json"),
                      "glossary": _sha(f"{w.dir}/{w.cfg['glossary']}"), "work_json": _sha(f"{w.dir}/work.json")}}
    os.makedirs(w.work, exist_ok=True)
    with open(f"{w.work}/manifest.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")
    missing = [m for m, d in rec["models"].items() if d == "MISSING"]
    if missing: w.log(f"WARNING: models not installed in Ollama: {missing}")

# ====================================================================== ollama
CTX_CHARS_PER_TOKEN = 2.5      # conservative for Arabic/Greek script and polytonic text; used only to size the window guard

def call_options(w, model, system, prompt):
    """Options for one call: the work's options, overridden per model (`options_by_model`).
    A smaller `num_ctx` for one model shrinks its context cache so more sequences fit in VRAM
    (EFFICIENCY_PLAN E10) without changing any computation, provided the prompt fits. The
    guard: if the prompt plus the output cap could exceed 80% of the smaller window by a
    conservative character count, the call uses the work's full window instead. A prompt is
    therefore never cut; at worst one call runs at the old size. The call ledger records the
    window used, and record_call warns if a prompt ever came within 90% of it."""
    opts = dict(w.cfg["ollama_options"])
    over = w.options_by_model.get(model)
    if over:
        opts.update(over)
        small, full = int(opts.get("num_ctx", 0)), int(w.cfg["ollama_options"].get("num_ctx", 0))
        if small and full and small < full:
            est = (len(system) + len(prompt)) / CTX_CHARS_PER_TOKEN + int(opts.get("num_predict", 0))
            if est > 0.8 * small: opts["num_ctx"] = full
    return opts

def ollama(w, model, system, prompt, keep="30m"):
    opts = call_options(w, model, system, prompt)
    body = json.dumps({"model": model, "system": system, "prompt": prompt, "stream": False,
                       "think": False, "keep_alive": keep, "options": opts}).encode()
    for a in range(4):
        try:
            req = urllib.request.Request(f"{HOST}/api/generate", data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=1800) as r:
                d = json.load(r)
            if d.get("error"): raise RuntimeError(d["error"])
            record_call(w, model, d, opts.get("num_ctx"))
            return (d.get("response") or "").strip()
        except Exception as e:
            w.log(f"  ollama {model} retry {a+1}: {e}"); time.sleep(10 * (a + 1))
    raise RuntimeError(f"ollama failed repeatedly ({model})")

_CALLS_LOCK = threading.Lock()
def record_call(w, model, d, num_ctx=None):
    """One line per model call in work/calls.jsonl: stage, model, prompt and generated tokens,
    seconds (generation, prompt processing, load, total) and why generation stopped. This is
    the cost ledger: `kit.py status` sums it per stage and model (tokens, GPU seconds, tok/s),
    so a slow stage or a model that generates far more than it returns is visible without
    timing experiments. Written from worker threads, hence the lock."""
    try:
        rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "stage": w.stage, "model": model,
               "prompt_tokens": d.get("prompt_eval_count"), "gen_tokens": d.get("eval_count"),
               "gen_s": round((d.get("eval_duration") or 0) / 1e9, 3), "prompt_s": round((d.get("prompt_eval_duration") or 0) / 1e9, 3),
               "load_s": round((d.get("load_duration") or 0) / 1e9, 3), "total_s": round((d.get("total_duration") or 0) / 1e9, 3),
               "stop": d.get("done_reason"), "num_ctx": num_ctx}
        used = (d.get("prompt_eval_count") or 0) + (d.get("eval_count") or 0)
        if num_ctx and used >= 0.9 * num_ctx: w.log(f"  WARNING: {model} call used {used} of {num_ctx} context tokens (stage {w.stage})")
        os.makedirs(w.work, exist_ok=True)
        with _CALLS_LOCK, open(f"{w.work}/calls.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")
    except Exception as e:
        w.log(f"  calls.jsonl not written: {e}")

SPAN = {}  # calls.jsonl path -> [first, last] call timestamps, filled by call_summary

def wall_hours(w):
    """Hours from the first to the last recorded call: the wall-clock span the summed call time was spent in."""
    s = SPAN.get(f"{w.work}/calls.jsonl")
    if not s: return 0.0
    f = lambda t: time.mktime(time.strptime(t, "%Y-%m-%dT%H:%M:%S"))
    return (f(s[1]) - f(s[0])) / 3600

def call_summary(w):
    """Per (stage, model) totals from work/calls.jsonl, most call seconds first. Hours are summed over
    calls, so with `parallel` concurrent requests they run about `parallel` times the wall-clock."""
    f = f"{w.work}/calls.jsonl"
    if not os.path.exists(f): return []
    agg = {}
    for line in open(f):
        try: r = json.loads(line)
        except Exception: continue
        a = agg.setdefault((r.get("stage") or "?", r["model"]), collections.Counter())
        a["calls"] += 1; a["prompt_tokens"] += r.get("prompt_tokens") or 0; a["gen_tokens"] += r.get("gen_tokens") or 0
        a["gen_s"] += r.get("gen_s") or 0; a["total_s"] += r.get("total_s") or 0; a["stop_length"] += r.get("stop") == "length"
        if r.get("t"): SPAN.setdefault(f, [r["t"], r["t"]]); SPAN[f][0] = min(SPAN[f][0], r["t"]); SPAN[f][1] = max(SPAN[f][1], r["t"])
    rows = []
    for (stage, model), a in agg.items():
        rows.append({"stage": stage, "model": model, "calls": a["calls"], "prompt_tokens": a["prompt_tokens"], "gen_tokens": a["gen_tokens"],
                     "gpu_h": a["total_s"] / 3600, "tok_s": a["gen_tokens"] / a["gen_s"] if a["gen_s"] else 0.0,
                     "gen_per_call": a["gen_tokens"] / a["calls"], "stop_length": a["stop_length"]})
    return sorted(rows, key=lambda r: -r["gpu_h"])

def unload(model):
    try:
        req = urllib.request.Request(f"{HOST}/api/generate", data=json.dumps(
            {"model": model, "keep_alive": 0}).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=120).read()
    except Exception: pass

def clean_output(text):
    text = re.sub(r"^```[a-z]*\n|\n```$", "", text.strip())
    lines = text.split("\n")
    while lines and re.match(r"^\s*(?:\*\*)?(?:final )?(?:\w+ )?translation\s*:?\s*(?:\*\*)?\s*:?\s*$", lines[0], re.I):
        lines.pop(0)
    return "\n".join(lines).strip()


# ====================================================================== checks
PREAMBLE = re.compile(r"^\s*(?:here is|here's|translation\s*:|english translation|sure[,!]|certainly|below is|note\s*:)", re.I | re.M)

def ratio_bounds(w):
    f = f"{w.dir}/work/calibration.json"
    if os.path.exists(f): return tuple(read_json(f)["bounds"])
    return tuple(w.cfg["length_ratio"])

def realign_line_marks(w, src, tgt):
    """A source cited line by line (verse: every non-blank line begins with its marker) rendered with
    the same number of lines but not its markers is relabelled by position: line i of the rendering
    carries the markers of line i of the source, the heading marker excepted (its line is a "## "
    line). The Anthology 7.212–213: ten lines rendered one for one, all marked ⟦7.212⟧ where the Greek
    has four of 7.212 and six of 7.213; a model's label is less reliable than the line it stands on.
    A different line count is left to the marker and passage checks. Deterministic."""
    if not w.marks or w.cite_ids(src) == w.cite_ids(tgt): return tgt
    sl = [l for l in src.split("\n") if l.strip()]
    lead = re.compile(r"^\s*(?:" + w.MARK_RE.pattern + r"\s*)+")
    if len(sl) < 2 or len(sl) != sum(1 for l in tgt.split("\n") if l.strip()) or not all(lead.match(l) for l in sl): return tgt
    hm = w.cfg["heading_marker"]; out = []; k = 0
    for t in tgt.split("\n"):
        if not t.strip(): out.append(t); continue                            # blank lines stay where they are
        marks = [w.mark(m) for m in w.MARK_RE.findall(lead.match(sl[k]).group(0)) if w.mark(m) != hm]; k += 1
        body = lead.sub("", t, count=1).strip()
        out.append((" ".join(marks) + " " + body).strip() if marks else body)
    return "\n".join(out)

def restore_marks(w, src, tgt):
    """Put back citation markers a model rewrote as a heading or label: for every marker of `src`
    that `tgt` lacks, a line beginning with the bare reference ("## 8.7.1", "**8.7.1**", "8.7.1."),
    is turned back into the marker; a line-by-line source still mislabelled is then relabelled by
    line (realign_line_marks). Deterministic; returns `tgt` unchanged when nothing matches."""
    if not w.marks: return tgt
    missing = [m for m in w.cite_ids(src) if m not in set(w.cite_ids(tgt))]
    for ref in missing:
        pat = re.compile(r"^[ \t]*(?:#{1,6}[ \t]*|\*\*[ \t]*)?" + re.escape(ref) + r"(?:[ \t]*\*\*)?[.:)]?(?=[ \t]|$)", re.M)
        tgt, n = pat.subn(w.mark(ref), tgt, count=1)
    return realign_line_marks(w, src, heading_after_marks(w, tgt))   # a line-by-line source whose lines are still mislabelled

def heading_after_marks(w, tgt):
    """A citation marker written after a heading's "## " belongs before it: the passage begins at the
    marker and its heading line must start with "## ". "## ⟦1.11⟧ Table of chords" is a titled chapter;
    "## ⟦1.1⟧ A certain island is called…" is a passage a model set as a heading, which headings_to_text
    then turns back into text. Run on every final text at assembly (not only when a marker is missing):
    split at the marker as written, the "## " becomes the passage's lead and is served as the text "##"
    (the Greek low pass, surveyed 2026-12-01 after the bare-heading check: 189 such passages in 34 served
    files, none from a heading line of the final text itself). The heading marker (⟦#⟧) stays after
    "## ". Deterministic."""
    if not w.marks: return tgt
    hm = w.cfg["heading_marker"]
    def ahead(m): return m.group(0) if w.mark(m.group(2)) == hm else f"{w.mark(m.group(2))} {m.group(1).strip()} "
    return re.sub(r"^([ \t]*#{1,6}[ \t]+)" + w.MARK_RE.pattern + r"[ \t]*", ahead, tgt, flags=re.M)

def force_marks(w, src, tgt):
    """Last resort at assembly for markers a model dropped that restore_marks could not place: every
    run of missing references is folded into one range marker so that no passage disappears from the
    citation map. A run at the start of the chunk is cited at the start of the text (a chunk begins
    at a passage boundary); a run after a kept marker widens that marker into a range `kept-last`
    (its text contains the run's passages, boundary unknown). Deterministic; the exporter puts a
    range passage under its first reference and counts the rest as covered."""
    if not w.marks: return tgt
    ids = w.cite_ids(src); have = set(w.cite_ids(tgt))
    if not ids or set(ids) <= have: return tgt
    out, runs, anchor = tgt, [], None                  # runs: (anchor id or None, [missing ids])
    for i in ids:
        if i in have: anchor = i
        elif runs and runs[-1][0] == anchor and (runs[-1][0] is not None or not have & set(ids[:ids.index(i)])): runs[-1][1].append(i)
        else: runs.append((anchor, [i]))
    span = lambda a, b: w.mark(a if a == b else f"{a}-{b}")   # a run of one reference (fourteen ⟦1.TOC.2⟧ entries) is that reference, not a range
    for a, miss in runs:
        if a is None: out = span(miss[0], miss[-1]) + " " + out.lstrip()
        elif a != miss[-1]:
            out = out.replace(w.mark(a), span(a, miss[-1]), 1)
            out = re.sub(r"^[ \t]+", "", out.replace(w.mark(a), ""), flags=re.M)   # later lines still marked `a` (verse) stay in the range: a second ⟦a⟧ after ⟦a-b⟧ would be a passage cited twice
    return out

def drop_foreign_marks(w, c, text):
    """Markers in a final text that are not the chunk's own are not passage starts: the heading
    marker left in place, the prompt's example marker copied by a model (Philostratus: a `⟦3.12.4⟧`
    in a two-level work), an invented reference. They are removed and their text stays in the
    passage it is in. The chunk's own markers are its references (`refs`, and the markers of its
    source text), their "+" continuations and the ranges force_marks makes of them. Returns
    (text, number removed). The mechanical check flags such a marker as a hard failure; at an
    effort without repair rounds the final text still carries it, so assembly removes it."""
    if not w.marks: return text, 0
    own = {r for r, _ in c.get("refs", [])} | set(w.cite_ids(c["text"]))
    hm = w.MARK_RE.fullmatch(w.cfg["heading_marker"] or "")
    if hm: own.discard(hm.group(1))
    def is_own(ref):
        key = ref.rstrip("+")
        if key in own: return True
        return any(key[:i] in own and key[i + 1:] in own for i, ch in enumerate(key) if ch == "-")
    def canonical(ref):                                 # a range whose ends are one reference (⟦1.TOC.2-1.TOC.2⟧) is that reference
        key = ref.rstrip("+")
        for i, ch in enumerate(key):
            if ch == "-" and key[:i] in own and key[:i] == key[i + 1:]: return key[:i] + ref[len(key):]
        return ref
    n = 0
    def sub(m):
        nonlocal n
        if is_own(m.group(1)): return m.group(0) if canonical(m.group(1)) == m.group(1) else w.mark(canonical(m.group(1)))
        n += 1; return ""
    out = w.MARK_RE.sub(sub, text)
    if n: out = re.sub(r" ([,;:.!?])", r"\1", re.sub(r"[ \t]{2,}", " ", out)).strip()
    return out, n

def cites_kept(before, after):
    """True unless a rewrite introduced a citation-marker failure the text before it did not have."""
    bad = lambda rec: any(h.startswith("Citation markers") for h in rec["mech_hard"])
    return bad(before) or not bad(after)

def cites_ok(w, src, tgt):
    """True when `tgt` carries every citation marker of `src`, once each, in order (or the work has none)."""
    return not w.marks or w.cite_ids(src) == w.cite_ids(tgt)

MIN_PASSAGE_WORDS = 12       # a passage this long in the source gets its own length check

def passage_lengths(w, src, tgt):
    """Hard problems for cited passages whose {TGT} is empty, far too short or far too long against
    their own source: the chunk-level ratio cannot see one passage lost among many (Cassius Dio
    37.1.3: a chunk of 22 one-line table-of-contents entries and three passages, the last one left
    as a bare marker). Bounds are half the lower and twice the upper chunk bound (the calibrated
    chunk ratio; a passage varies more than a chunk); passages under MIN_PASSAGE_WORDS source words
    are judged only for having no text at all (a verse line left out). A passage marked on every
    line (verse: as many markers as lines) must have as many lines in the rendering, since the
    exporter aligns verse line by line only then and a line short is a line dropped or merged.
    Consecutive markers of one reference (fourteen ⟦1.TOC.2⟧ table-of-contents
    entries) are one passage, as in assembly. Call with the target's markers normalized
    (restore_marks; force_marks when some are missing): a range ⟦a-b⟧ that force_marks made of
    dropped markers is judged against the source passages it covers (Chariton 8.8.4-8.8.5), so a
    passage lost together with its marker is still seen. A target whose markers do not line up with
    the source's is not judged here; the marker check reports it. Text before the first marker and
    the text after a heading marker belong to the neighbouring passage, as in assembly (Aristides:
    the first paragraph of §37 rendered before its marker; Julian: a heading marker copied into the
    middle of a passage). Target words are tokens with a letter or digit: a rendering that is only
    the lacuna dots of its source (Eusebius, *Preparation* fragment) has no text."""
    hm = w.cfg["heading_marker"]
    def split(text, source):
        parts = w.MARK_RE.split(text)                                    # [lead, ref, text, ref, text, ...]
        out, lead = [], parts[0]
        for r, t in zip(parts[1::2], parts[2::2]):
            if w.mark(r) == hm or (out and out[-1][0] == r):
                t = ("\n" + hm + t) if w.mark(r) == hm else ("\n" + t)
                if out: out[-1] = (out[-1][0], out[-1][1] + t)
                else: lead += t
            else: out.append((r, (lead + "\n" + t) if lead.strip() else t)); lead = ""
        # the source's headings are its marker lines, the target's its "## " lines
        bodies = shift_trailing_heading([t for _, t in out], (lambda l: l.startswith(hm)) if source else (lambda l: l.startswith("## ")))
        return list(zip([r for r, _ in out], bodies))
    ps, pt = split(src, True), split(tgt, False)
    srefs = [r for r, _ in ps]
    marked_lines = collections.Counter(w.cite_ids(src))                  # a reference marked on every line (verse) has as many markers as lines
    pairs, i = [], 0                                                     # (label, source text, target text, source lines or None)
    for r, t in pt:
        if i < len(ps) and srefs[i] == r: pairs.append((w.mark(r), ps[i][1], t, marked_lines[r])); i += 1; continue
        j = next((k for k, ch in enumerate(r) if ch == "-" and i < len(ps) and r[:k] == srefs[i] and r[k + 1:] in srefs[i + 1:]), None)
        if j is None: return []
        e = srefs.index(r[j + 1:], i + 1)
        pairs.append((f"{w.mark(r[:j])} to {w.mark(r[j + 1:])}", "\n".join(s for _, s in ps[i:e + 1]), t, None)); i = e + 1
    if i != len(ps): return []
    lo, hi = ratio_bounds(w); lo, hi = lo / 2, hi * 2
    out = []
    for label, s_, t_, nl in pairs:
        ns, nt = w.lang.count(s_), sum(1 for tok in t_.split() if re.search(r"\w", tok))
        if nt == 0 and ns: out.append(f"Passage {label} has no {w.TGT} text; translate it."); continue   # a verse line left out (Dionysius 1.111): any length
        sl, tl = (sum(1 for l in x.split("\n") if l.strip()) for x in (s_, t_))                     # the passage's lines, a heading before its first marker included
        if nl and nl >= 2 and tl != sl:                                                              # verse: a line merged or dropped (the Anthology: 46 of 4,454 epigrams one line short)
            out.append(f"Passage {label} has {tl} line(s) for {sl} {w.SRC} lines; render each {w.SRC} line as one line, in order.")
        if ns < MIN_PASSAGE_WORDS: continue
        elif nt / ns < lo: out.append(f"Passage {label} is suspiciously short ({nt} words for {ns} {w.SRC} words): something is omitted.")
        elif nt / ns > hi: out.append(f"Passage {label} is suspiciously long ({nt} words for {ns} {w.SRC} words): something is added.")
    return out

def passage_problems(hard): return [h for h in hard if h.startswith("Passage ")]
def cite_problems(hard): return [h for h in hard if h.startswith(("Passage ", "Citation markers"))]   # what the exporter would refuse

def shift_trailing_heading(bodies, is_heading):
    """A heading line that ends a passage's text right before the next marker introduces the next
    passage, not the one it stands in (the chapter after a heading-only table chapter in Ptolemy's
    *Syntaxis*: `⟦1.11⟧ ⟦#⟧ Table of chords  ⟦#⟧ On the arc …  ⟦1.12⟧ …`): it moves to that
    passage, unless it is all its own passage has. `bodies` are the passages' texts in order."""
    for k in range(len(bodies) - 1):
        lines = bodies[k].rstrip().split("\n")
        if len(lines) > 1 and is_heading(lines[-1].strip()) and any(l.strip() for l in lines[:-1]):
            bodies[k] = "\n".join(lines[:-1]).rstrip()
            bodies[k + 1] = (lines[-1].strip() + "\n\n" + bodies[k + 1].lstrip()).rstrip()
    return bodies

def speaker_lines(w, text):
    """The speaker labels of a drama passage as the adapter writes them (sources._speech, export.is_label):
    a line that is a name of at most four words ending in a colon, after its citation marker. The
    register says they are copied, not translated, so the checks treat them apart: a label is owed
    verbatim, is no {SRC} script in the output and carries no term to render. Survey (Acharnians,
    28 chunks): 489 such lines, no other colon-final line in the source."""
    out = []
    for line in text.split("\n"):
        s = (w.MARK_RE.sub("", line) if w.marks else line).strip()
        if s.endswith(":") and 1 <= len(s.split()) <= 4: out.append(s)                 # the exporter's shape, export.is_label
    return out

def without_lines(w, text, lines):
    """`text` without the lines whose content (after the citation marker) is in `lines`."""
    return "\n".join(l for l in text.split("\n") if (w.MARK_RE.sub("", l) if w.marks else l).strip() not in lines)

BARE_HEADING = re.compile(r"^[ \t]*#{1,6}[ \t]*$", re.M)   # a heading marker line with no words (after citation markers are removed)

def mechanical(w, src, tgt, n_head, release=()):
    """(hard, soft) problem lists for a rendering of `src`. Hard terms in `release` are
    checked as soft (see stage_repair). Speaker labels (drama) are owed verbatim and exempt from
    the script and terminology checks (`speaker_lines`). A heading line without text (BARE_HEADING)
    is hard: the Greek low pass of 2026-11 left a bare '##' in 320 of 299,632 passages of 20 works
    (none at medium or high); in verse the exporter refuses the file (a line without words where
    the Greek has them), in prose the line was served as the text '##' (57 files)."""
    hard, soft = [], []
    if not tgt.strip(): return ["empty output"], soft
    labels = speaker_lines(w, src)
    if labels:
        lost = sorted((collections.Counter(labels) - collections.Counter(speaker_lines(w, tgt))).elements())
        if lost: hard.append(f"Speaker labels are copied unchanged, each on its own line before the speech: {', '.join(dict.fromkeys(lost[:3]))} missing from the {w.TGT}.")
        src_body, body = without_lines(w, src, set(labels)), without_lines(w, tgt, set(labels))
    else: src_body, body = src, tgt
    if w.entries: hard += entry_checks(w, src_body, body)
    elif w.lang.script.search(body): hard.append(f"{w.SRC} script appears in the {w.TGT} output; translate it.")
    if PREAMBLE.search(tgt): hard.append("Output contains a preamble or note; output only the translation.")
    if w.marks:                                        # citation markers: all of them, once each, in order
        ms, mt = w.cite_ids(src), w.cite_ids(tgt)
        if ms != mt:
            cs, ct = collections.Counter(ms), collections.Counter(mt)
            lost, extra = sorted((cs - ct).elements()), sorted((ct - cs).elements())
            what = (f"missing {', '.join(w.mark(m) for m in lost[:3])}" if lost else "") + \
                   (f"{'; ' if lost else ''}added or duplicated {', '.join(w.mark(m) for m in extra[:3])}" if extra else "") or "out of order"
            hard.append(f"Citation markers must be copied unchanged, once each, in the same order as the {w.SRC}: {what}.")
        if ms: hard += passage_lengths(w, src, tgt if ms == mt else force_marks(w, src, tgt))   # dropped markers: as assembly will fold them
        tgt = w.MARK_RE.sub("", tgt)
    lo, hi = ratio_bounds(w)
    ratio = len(tgt.split()) / max(1, w.lang.count(src))
    if ratio < lo: hard.append(f"{w.TGT} is suspiciously short ({ratio:.2f} words per {w.SRC} word): something is probably omitted.")
    elif ratio > hi: hard.append(f"{w.TGT} is suspiciously long ({ratio:.2f} words per {w.SRC} word): something is probably added.")
    if n_head and tgt.count("## ") < n_head:
        hard.append(f"The passage has {n_head} heading line(s) (marked {w.cfg['heading_marker']}); render each as a line starting with '## '.")
    if BARE_HEADING.search(w.MARK_RE.sub("", tgt) if w.marks else tgt):   # a heading has words: '##' alone, or '## ⟦1.1⟧', is a drafting artefact the export refuses or serves as text
        hard.append("A heading line without text ('##' alone) is not a heading: remove it, or give it the heading's words.")
    nsrc, low = w.lang.norm(src_body), tgt.lower()
    for sp, tp, label in w.count_rules:
        a, e = len(sp.findall(nsrc)), len(tp.findall(low))
        if e > a: hard.append(f"A {label} ('{tp.findall(low)[0]}') appears {e} time(s) in the {w.TGT} but only {a} time(s) in the {w.SRC}; remove the added one(s).")
    ftgt = G.fold(tgt)
    present = {id(g) for g, _ in w.chunk_gloss(src_body)}
    for g, n in w.chunk_gloss(src_body):
        if g["mode"] == "count":                       # formula: every occurrence, nothing extra
            e = len(re.findall(r"\b" + re.escape(g["core"]) + r"\b", ftgt)) if g["core"] else n
            if e < n: hard.append(f"The formula {g['src']} occurs {n} time(s) in the {w.SRC} but \"{g['show']}\" appears {e} time(s); render every occurrence exactly so.")
        elif not all(a in ftgt for a in g["accept"]):
            msg = f"Terminology: the {w.SRC} contains {g['src']}; the mandated rendering is \"{g['show']}\"."
            (hard if g["mode"] == "hard" and g["src"] not in release else soft).append(msg)
    for g in w.gloss:                                  # formulas added where the source has none
        if g["mode"] == "count" and id(g) not in present and g["core"] and \
           re.search(r"\b" + re.escape(g["core"]) + r"\b", ftgt):
            hard.append(f"\"{g['show']}\" appears in the {w.TGT} but the formula {g['src']} is not in the {w.SRC}; remove it.")
    return hard, soft

LEMMA = re.compile(r"([Ͱ-Ͽἀ-῿]+)\](?!\])")          # the last word of a headword before its lemma bracket ("ἕρκος ὀδόντων] …"); "]]" closes an editor's deletion
GREEK_WORD = re.compile(r"[Ͱ-Ͽἀ-῿]+")
ADDRESS = re.compile(r"\s*\*?\d+[a-z]?(?:[,.–—-]\s*\d*[a-z]?)*[.,]\s")       # a note's address: the line(s) it comments on ("174. ", "*4, 5. ", "231—. ")
def greek_only(t):
    """A line of Greek words with numbers and punctuation only (a headword heading): at least one Greek
    letter and no letter of another script. A character test, not a regex: a nested-quantifier pattern
    backtracked for minutes on a long Latin-and-Greek heading."""
    return bool(GREEK_WORD.search(t)) and all(not ch.isalpha() or GREEK_WORD.match(ch) for ch in t)

def entry_text(d):
    """Whether the source in `d` is a sequence of entries, decided from its shape alone (work.json may
    say so instead: `entries`): at least a tenth of its paragraphs hold a lemma bracket, a Greek word before
    "]" (the scholia, a commentary keyed to its text); or at least half of them open with the address of
    the line they comment on ("174. πάῤ ἔμοιγε] …", "2. *παρὰ Ζηνόδοτος …": Dindorf's scholia in the
    volumes without lemma brackets); or at least a quarter of its blocks are headings of Greek words only
    with twenty or more of them (a lexicon: a headword heads each entry). Returns the shape found, "lemmas",
    "addresses" or "headwords" (only in the last are the headings the headwords: a scholia volume's few
    Greek headings are book titles, translated like any heading), or False, also without a fetched source."""
    p = f"{d}/src/units.json"
    if not os.path.exists(p): return False
    blocks = [b for u in read_json(p) for b in u.get("blocks", [])]
    paras = [b[1] for b in blocks if b[0] == "p"]
    heads = [b[1] for b in blocks if b[0] == "h" and greek_only(b[1] or "")]
    if paras and sum(1 for t in paras if LEMMA.search(t)) >= 0.1 * len(paras): return "lemmas"
    if paras and sum(1 for t in paras if ADDRESS.match(t)) >= 0.5 * len(paras): return "addresses"
    return "headwords" if len(heads) >= 20 and len(heads) >= 0.25 * len(blocks) else False

def headwords(w, src):
    """The source words an entry-based text owes verbatim: the last word of each headword before "]" and,
    in a lexicon (w.entry_heads), every word of a heading made of Greek words only."""
    owed = LEMMA.findall(src)
    H = w.cfg["heading_marker"]
    for line in src.splitlines() if w.entry_heads else []:
        if H not in line: continue
        t = (w.MARK_RE.sub("", line) if w.marks else line).replace(H, "").strip()
        if t and greek_only(t): owed += GREEK_WORD.findall(t)
    return owed

def entry_checks(w, src, tgt):
    """The script checks of an entry-based text, in place of "no source script in the output": the
    headwords (`headwords`) are owed in the source script, as speaker labels are in drama; every other
    source-script word in the output must be a word of the passage (a copied headword or discussed word),
    and the output must still be mostly in the target language."""
    nfc = lambda x: unicodedata.normalize("NFC", x)
    body, source = nfc(tgt), nfc(src)
    hard = []
    lost = [h for h in dict.fromkeys(nfc(h) for h in headwords(w, src)) if h not in body]
    if lost: hard.append(f"Headwords are copied in {w.SRC} script, neither translated nor transliterated: {', '.join(lost[:3])} missing from the {w.TGT}.")
    foreign = [m for m in dict.fromkeys(w.lang.script.findall(body)) if m not in source]
    if foreign: hard.append(f"The {w.SRC} word(s) {', '.join(foreign[:3])} in the {w.TGT} output are not in the {w.SRC} passage; translate them, or copy the passage's own words exactly.")
    n_src = len(w.lang.script.findall(body)); n_all = len(body.split())
    if n_all >= 4 and n_src > 0.5 * n_all: hard.append(f"Most of the output is {w.SRC}: only the headword and the words the note discusses stay in {w.SRC}; translate the note.")
    return hard

def calibrate(w, chunks):
    """Length bounds from the drafts themselves: per chunk the median draft ratio; bounds
    at the 3rd/97th percentile, widened 15%. Recomputed when 50% more drafted chunks exist
    than last time (a pilot's calibration is refined by the full run)."""
    f = f"{w.work}/calibration.json"
    prev_n = read_json(f)["n"] if os.path.exists(f) else 0
    rs = []
    for c in chunks:
        if c["words"] < 40: continue
        vals = sorted(len(w.rd(c["id"], f"draft_{k}.txt").split()) / c["words"]
                      for k in w.drafters if w.has(c["id"], f"draft_{k}.txt"))
        if vals: rs.append(vals[len(vals) // 2])
    if len(rs) < 5 or (prev_n and len(rs) < 1.5 * prev_n): return
    rs.sort()
    lo, hi = rs[int(0.03 * (len(rs) - 1))] * 0.85, rs[int(0.97 * (len(rs) - 1))] * 1.15
    write_json(f, {"bounds": [round(lo, 3), round(hi, 3)], "median": rs[len(rs) // 2], "n": len(rs)})
    w.log(f"length calibration from drafts: bounds {lo:.2f}–{hi:.2f} target words per source word (median {rs[len(rs)//2]:.2f}, n={len(rs)})")

# ====================================================================== chunking
def _retire_changed_chunks(w, chunks):
    """A chunk whose text differs from the text it had when the work was last chunked loses its files
    (drafts, finals, reviews), so a run or resume translates it again: a chunk's id is its position, and
    a final made from an earlier text of the same position would be kept as finished otherwise. This is how
    a finished work is brought up to date with a fixed source adapter (requeue --redo): the kit re-fetches,
    re-chunks and translates what changed, never edits. A chunk with the same text keeps its files; one
    whose text now sits at another position (the units renumbered because an earlier work of the batch is
    cited differently) keeps them too: its files move to the new id, a translation is never made twice
    for the same text. Returns the number translated again."""
    import shutil
    old_path = f"{w.dir}/chunks.json"
    if not os.path.exists(old_path): return 0
    old = read_json(old_path); old_text = {c["id"]: c["text"] for c in old}
    kept = {c["id"] for c in chunks if old_text.get(c["id"]) == c["text"]}
    by_text = {}
    for c in old:
        if c["id"] not in kept and os.path.isdir(f"{w.work}/{c['id']}"): by_text.setdefault(c["text"], []).append(c["id"])
    moved = {}                                          # new id -> old id holding the files of the same text
    for c in chunks:
        if c["id"] in kept: continue
        ids = by_text.get(c["text"]) or []
        if ids: moved[c["id"]] = ids.pop(0)
    staging = f"{w.work}/.renumbered"
    if moved:
        shutil.rmtree(staging, ignore_errors=True); os.makedirs(staging)
        for new, oid in moved.items(): os.rename(f"{w.work}/{oid}", f"{staging}/{oid}")
    changed = [c["id"] for c in chunks if c["id"] in old_text and c["id"] not in kept and c["id"] not in moved]
    for cid in changed: shutil.rmtree(f"{w.work}/{cid}", ignore_errors=True)
    for new, oid in moved.items():
        shutil.rmtree(f"{w.work}/{new}", ignore_errors=True); os.rename(f"{staging}/{oid}", f"{w.work}/{new}")
    if moved: shutil.rmtree(staging, ignore_errors=True); w.log(f"{len(moved)} chunk(s) renumbered since the last chunking keep their files")
    if changed: w.log(f"{len(changed)} chunk(s) whose text changed since the last chunking are translated again")
    return len(changed)

def build_chunks(w):
    L, ch = w.lang, w.cfg["chunk"]
    T, MX, MT, H = ch["target_words"], ch["max_words"], ch["min_tail"], w.cfg["heading_marker"]
    units = read_json(f"{w.dir}/src/units.json")
    cuts = [0, 0]

    def clause_cut(us):
        for i in range(T, int(T * 0.6), -1):
            if L.clause_start(us[i - 1], us[i], us[i + 1] if i + 1 < len(us) else None): return i, False
        return T, True

    def split_long(par):
        pieces, cur = [], []
        for s in L.sent_end.split(par):
            us = L.units(s)
            while len(us) > MX:
                if cur: pieces.append(L.join(cur)); cur = []
                i, blind = clause_cut(us); cuts[blind] += 1
                pieces.append(L.join(us[:i])); us = us[i:]
            if len(cur) + len(us) > T and cur:
                pieces.append(L.join(cur)); cur = []
            cur += us
        if cur: pieces.append(L.join(cur))
        return pieces

    n = lambda t: len(L.units(t))
    wc = lambda g: sum(n(t) for _, t, *_ in g)
    chunks = []
    for u in units:
        # items: (is_heading, text, citation or None, kind); the citation is the block's optional
        # third element (cts adapter); a passage cut into pieces cites its continuations as "ref+"
        items = []
        if u.get("title"): items.append((True, u["title"], None, "h"))
        # a heading is cited only when it is all the text of its passage (Ptolemy's table chapters: a
        # heading and the table as figures): no block of prose or verse is cited at or under its reference
        cited = [rest[0] for kind, t, *rest in u["blocks"] if kind != "h" and rest and rest[0] and L.count(t)]
        alone = lambda r: bool(r) and r not in cited and not any(x.startswith(r + ".") for x in cited)
        for kind, t, *rest in u["blocks"]:
            ref = rest[0] if rest and w.marks else None
            if not L.count(t): continue
            if kind == "h":
                r = ref if alone(ref) else None
                if items and items[-1][0] and L.norm(items[-1][1]) == L.norm(t):
                    if r and not items[-1][2]: items[-1] = (True, items[-1][1], r, "h")     # the unit's title is this heading: it takes the citation
                    continue
                items.append((True, t, r, "h"))
            elif kind == "v": items.append((False, t, ref, "v"))         # a verse line or speech: never split
            elif n(t) > MX:
                items += [(False, p, (ref if i == 0 else ref + "+") if ref else None, "p") for i, p in enumerate(split_long(t))]
            else: items.append((False, t, ref, "p"))
        groups, cur = [], []
        def close():
            if not cur: return
            if groups and wc(cur) < MT and not cur[0][0] and wc(groups[-1]) + wc(cur) <= MX + 60:
                groups[-1] += cur
            else:
                groups.append(list(cur))
            cur.clear()
        for it in items:
            if cur and not cur[-1][0] and (it[0] or wc(cur) + n(it[1]) > T): close()
            cur.append(it)
        close()
        def render(g):
            out = ""
            for j, (h, t, ref, kind) in enumerate(g):
                t = w.plain_marks(t)                                        # the text's own ⟦ ⟧ never read as a mark
                piece = (f"{H} " + t) if h else t
                if ref: piece = f"{w.mark(ref)} {piece}"
                # consecutive single verse lines stay one per line; everything else is a paragraph
                sep = "\n" if j and kind == "v" and g[j - 1][3] == "v" and "\n" not in t and "\n" not in g[j - 1][1] else "\n\n"
                out += (sep if j else "") + piece
            return out
        for i, g in enumerate(groups):
            text = render(g)
            rec = {"id": f"{u['id']}.{i:03d}", "unit": u["id"], "source": u["source"],
                   "n_head": sum(h for h, *_ in g), "words": L.count(text), "text": text}
            if w.marks: rec["refs"] = [[ref, kind] for _, _, ref, kind in g if ref]
            chunks.append(rec)
    if units and not sum(c["words"] for c in chunks):
        raise SystemExit(f"chunking found no {w.SRC} words in {len(units)} unit(s): is work.json's source_lang "
                         f"({w.cfg['source_lang']}) the language of the text?")
    os.makedirs(w.work, exist_ok=True)
    _retire_changed_chunks(w, chunks)
    write_json(f"{w.dir}/chunks.json", chunks, indent=0)
    ws = [c["words"] for c in chunks]
    w.log(f"chunked: {len(chunks)} chunks, {sum(ws)} source words, min {min(ws)} max {max(ws)}, "
          f"{sum(x < 60 for x in ws)} under 60; over-long sentences cut at a clause boundary: "
          f"{cuts[0]}, at a bare word: {cuts[1]}")
    return chunks


# ====================================================================== stage helpers
def latest_final(w, cid):
    for k in range(w.max_rounds, -1, -1):
        if w.has(cid, f"final_{k}.txt"): return k, w.rd(cid, f"final_{k}.txt")
    return None, None

def base_text(w, cid):
    """Text after review/revision and terminology conformance (input to the fluency pass)."""
    if w.has(cid, "conform.txt"): return w.rd(cid, "conform.txt")
    return latest_final(w, cid)[1]

def final_state(w, cid, upto=None):
    """(text, review record, released terms, origin) of the current final text: the last
    accepted repair (of rounds <= upto, if given), else the accepted polish, else the base
    text with its last review. The record's mechanical checks are recomputed for that text
    with the current glossary and the terms released for this chunk (by repair or the sense
    check), and the verification of its single-reviewer issues is applied."""
    text = rec = None; rel = []
    for r in range(w.repair_rounds if upto is None else min(upto, w.repair_rounds), 0, -1):
        if w.has(cid, f"repair_{r}.json"):
            j = json.loads(w.rd(cid, f"repair_{r}.json"))
            if j.get("accepted"):
                text, rec, rel, origin = w.rd(cid, f"repaired_{r}.txt"), j["review"], j["release"], f"repair_{r}"; break
    if text is None and w.has(cid, "polish.json"):
        j = json.loads(w.rd(cid, "polish.json"))
        if j.get("accepted"): text, rec, origin = w.rd(cid, "polished.txt"), j["review"], "polish"
    if text is None:
        k, _ = latest_final(w, cid)
        rec = json.loads(w.rd(cid, f"review_{k}.json")) if k is not None and w.has(cid, f"review_{k}.json") else None
        text, origin = base_text(w, cid), f"round_{k}"
    if w.has(cid, "sense.json"): rel = sorted(set(rel) | set(json.loads(w.rd(cid, "sense.json"))["release"]))
    if rec is not None and text is not None:
        c = w.chunk(cid)
        hard, soft = mechanical(w, c["text"], text, c["n_head"], rel)
        issues = apply_verify(w, cid, rec, origin)["issues"]
        rec = dict(rec, issues=issues, mech_hard=hard, mech_soft=soft,
                   passed=not any(not i.get("dismissed") for i in issues) and not hard)
    return text, rec, rel, origin

def apply_verify(w, cid, rec, origin):
    """The record with verify_<origin>.json applied: a confirmed single-reviewer issue gets
    the confirmers added to its agreement count; one rejected by all others is dismissed."""
    if not w.has(cid, f"verify_{origin}.json"): return rec
    v = {tuple(x["lines"]): x for x in json.loads(w.rd(cid, f"verify_{origin}.json"))["issues"]}
    issues = []
    for i in rec["issues"]:
        x = v.get(tuple(i["lines"])) if i["agree"] == 1 else None
        if x: i = dict(i, agree=1 + len(x["confirm"]), by=sorted(i["by"] + x["confirm"]),
                       dismissed=not x["confirm"] and len(x["reject"]) == len(w.reviewers) - 1)
        issues.append(i)
    issues.sort(key=lambda i: -i["agree"])
    return dict(rec, issues=issues)

def single_issues(rec):
    return [i for i in rec["issues"] if i["agree"] == 1 and not i["lines"][0].startswith("- UNPARSED")]

def open_issues(rec):
    return [i for i in rec["issues"] if not i.get("dismissed")]

def final_text(w, cid):
    """The text that goes into the book: the final state with the names stage's spellings applied."""
    return respell(w, final_state(w, cid)[0])

def issue_terms(w, c, issue, modes=("hard", "count")):
    """Glossary entries an issue objects to: it quotes the term in the source and the
    entry's rendering in the target."""
    present = [g for g, _ in w.chunk_gloss(c["text"]) if g["mode"] in modes]
    hit = []
    for line in issue["lines"]:
        q = re.findall(r"«([^»]*)»", line)
        if len(q) < 2: continue
        src_q, tgt_q = q[0], G.fold(q[1])
        for g in present:
            key = g.get("name_key") if g["type"] == "name" else g["key"]
            seq = w.lang.name_seq(src_q) if g["type"] == "name" else w.lang.seq(src_q)
            if key and langs.count_term(seq, key) and g["accept"] and all(a in tgt_q for a in g["accept"]) \
               and g not in hit:
                hit.append(g)
    return hit

_ISSUE = re.compile(r"^\s*-\s*(OMISSION|ADDITION|MISTRANSLATION)", re.I)
def review_ok(text):
    t = text.strip()
    if not t: return False
    return t.upper().rstrip(".") == "OK" or not re.search(_ISSUE.pattern, t, re.M | re.I)

def review_passed(w, cid, k):
    return w.has(cid, f"review_{k}.json") and json.loads(w.rd(cid, f"review_{k}.json"))["passed"]

def pool(w, fn, items, prog):
    with cf.ThreadPoolExecutor(w.parallel) as ex:
        for cid in ex.map(fn, items):
            if prog: prog.tick(cid)

def ask_review(w, model, src, tgt):
    rv = ""
    for _ in range(3):
        rv = ollama(w, model, w.SYS_REVIEW, f"{w.SRC.upper()}:\n{src}\n\n{w.TGT.upper()}:\n{tgt}")
        if rv.strip(): break
    return rv or "[empty review]"

_SECTION = re.compile(r"^\s*#{0,3}\s*PASSAGE\s+(\d+)\s*#*\s*$", re.I | re.M)
def ask_review_batch(w, model, pairs):
    """Review several (source, target) passages in one call: the same checker instructions,
    the passages numbered, the answer sectioned by "## PASSAGE n". Returns one review text per
    passage. A passage whose section is missing or empty after one retry is reviewed alone
    with ask_review, so batching can only save calls, never lose a review. Exists because a
    model with a fixed per-call overhead (a hidden reasoning pass) pays it once per call, not
    once per passage; whether its reviews stay as good is measured per model before the
    option is enabled for it (EFFICIENCY_PLAN E7)."""
    n = len(pairs)
    body = "\n\n".join(f"PASSAGE {i}\n{w.SRC.upper()}:\n{src}\n\n{w.TGT.upper()}:\n{tgt}" for i, (src, tgt) in enumerate(pairs, 1))
    pr = (f"There are {n} independent passages. Check each one on its own.\n\n{body}\n\n"
          f"Report passage by passage: for each passage output a line \"## PASSAGE i\" and then, for that passage only, "
          f"either exactly OK or its problem lines in the required format. Output all {n} sections in order.")
    out = [None] * n
    for _ in range(2):
        rv = ollama(w, model, w.SYS_REVIEW, pr)
        parts = _SECTION.split(rv)
        for j in range(1, len(parts) - 1, 2):
            try: i = int(parts[j]) - 1
            except ValueError: continue
            if 0 <= i < n and out[i] is None and parts[j + 1].strip(): out[i] = parts[j + 1].strip()
        if all(out): break
    for i, (src, tgt) in enumerate(pairs):
        if out[i] is None: out[i] = ask_review(w, model, src, tgt)
    return out

def merge_review_files(w, c, reviews, tgt, release=()):
    """Group reviewers' issues by overlapping quoted source text; record agreement."""
    groups, raw = [], {}
    for key, rv in zip(w.reviewers, reviews):
        raw[key] = rv
        if not review_ok(rv) and not any(_ISSUE.match(l) for l in rv.splitlines()):
            groups.append({"tokens": set(), "keys": {key}, "lines": [f"- UNPARSED | {rv.strip()[:300]}"], "line_keys": {key}})
        for line in (l.strip() for l in rv.splitlines() if _ISSUE.match(l)):
            m = re.search(r"«([^»]*)»", line)
            toks = w.lang.tokens(m.group(1)) if m else set()
            for g in groups:
                inter = len(toks & g["tokens"])
                if toks and g["tokens"] and inter >= max(1, min(3, min(len(toks), len(g["tokens"])) // 2 + 1)):
                    g["tokens"] |= toks; g["keys"].add(key)
                    if key not in g["line_keys"]: g["lines"].append(line)
                    g["line_keys"].add(key); break
            else:
                groups.append({"tokens": toks, "keys": {key}, "lines": [line], "line_keys": {key}})
    hard, soft = mechanical(w, c["text"], tgt, c["n_head"], release)
    issues = sorted(({"agree": len(g["keys"]), "by": sorted(g["keys"]), "lines": g["lines"]} for g in groups),
                    key=lambda i: -i["agree"])
    return {"issues": issues, "raw": raw, "mech_hard": hard, "mech_soft": soft,
            "passed": not issues and not hard}


# ====================================================================== stages
def stage_draft(w, chunks, key):
    model, name = w.drafters[key], f"draft_{key}.txt"
    todo = [c for c in chunks if not w.has(c["id"], name)]
    if not todo: return
    w.log(f"== draft {key} ({model}): {len(todo)} to do")
    prog, tail, T = Progress(w, f"draft_{key}", len(todo)), "", w.cfg["context_tail_chars"]
    for c in chunks:
        if w.has(c["id"], name):
            tail = w.rd(c["id"], name)[-T:]; continue
        pr = (f"[Preceding {w.TGT}, for continuity of terms only; do NOT translate it again]:\n{tail}\n\n" if tail else "")
        pr += w.gloss_block(c["text"]) + f"[{w.SRC} passage to translate]:\n{c['text']}"
        out = clean_output(ollama(w, model, w.SYS_DRAFT, pr))
        if not out:
            out = clean_output(ollama(w, model, w.SYS_DRAFT, pr + "\n\n(Translate the whole passage.)"))
        w.wr(c["id"], name, out or "[no output]"); tail = out[-T:]
        prog.tick(c["id"])
    unload(model)

def final_needs_redraft(w, c):
    """A chunk without a final, or (single draft) whose final fails the passage check or lacks a
    citation marker of the chunk's current text: a passage left as a bare marker or omitted, or one
    the chunker now cites that the final does not (Ptolemy's table chapters), is drafted again when
    the work is resumed or run again, so a finished work goes through the current chunking and
    check on `requeue` instead of being edited."""
    if not w.has(c["id"], "final_0.txt"): return True
    final = w.rd(c["id"], "final_0.txt")
    if w.marks and set(w.cite_ids(c["text"])) - set(w.cite_ids(final)): return True
    return bool(passage_problems(mechanical(w, c["text"], final, c["n_head"])[0]))

def single_draft_final(w, c, model, key, start=None):
    """Effort low: the draft is the text once it passes the hard mechanical checks. A failing draft
    is redrafted up to `single_draft_retries` times with the problems listed (and the problems of
    rejected redrafts, so a deterministic model does not repeat itself); each redraft replaces the
    text only when it has fewer hard problems. The best text is kept even if problems remain:
    assembly and the exporter handle what they can and refuse the rest. With `start`, the text to
    improve is that (a fallback model's turn on the drafter's best text) instead of the draft file."""
    out = restore_marks(w, c["text"], w.rd(c["id"], f"draft_{key}.txt") if start is None else start)
    hard, _ = mechanical(w, c["text"], out, c["n_head"]); rejected = []
    for _ in range(w.cfg["single_draft_retries"]):
        if not hard: break
        pr = (w.gloss_block(c["text"]) + f"[{w.SRC} passage to translate]:\n{c['text']}\n\n[Previous {w.TGT} attempt]:\n{out}\n\n"
              "Translate the passage again, avoiding these problems:\n" + "\n".join(f"- {h}" for h in hard))
        if rejected: pr += "\n\nA further attempt was rejected for these problems; avoid them too:\n" + "\n".join(f"- {h}" for h in rejected[-6:])
        out2 = restore_marks(w, c["text"], clean_output(ollama(w, model, w.SYS_DRAFT, pr)))
        hard2 = mechanical(w, c["text"], out2, c["n_head"])[0] if out2 else ["empty output"]
        if out2 and len(hard2) < len(hard): out, hard = out2, hard2
        else: rejected += hard2
    return out

def stage_synth(w, chunks):
    if len(w.drafters) == 1:                              # one draft (effort low): it is the text, after the mechanical check
        key = next(iter(w.drafters)); model = w.drafters[key]
        todo = [c for c in chunks if final_needs_redraft(w, c)]
        if not todo: return
        w.log(f"== single draft check ({model}): {len(todo)} to do")
        prog = Progress(w, "synth", len(todo))
        def one(c):
            if w.has(c["id"], "conform.json"): os.remove(f"{w.work}/{c['id']}/conform.json")   # a later stage's record of the old final
            w.wr(c["id"], "final_0.txt", single_draft_final(w, c, model, key)); return c["id"]
        pool(w, one, todo, prog); unload(model)
        # a chunk the drafter cannot get past the passage check in its retries (Nicander, Theriaca 230: the last
        # line left empty and the others shifted, three times over) is taken up by each other model in turn,
        # one model loaded at a time; the chunk records which model's text it keeps (fallback.json)
        failing = lambda c: cite_problems(mechanical(w, c["text"], w.rd(c["id"], "final_0.txt"), c["n_head"])[0])
        for other in [m for m in w.all_drafters.values() if m != model]:
            left = [c for c in todo if failing(c)]
            if not left: break
            w.log(f"== single draft fallback ({other}): {len(left)} chunk(s) still fail the passage or marker check")
            def again(c):
                before = w.rd(c["id"], "final_0.txt")
                out = single_draft_final(w, c, other, key, start=before)
                if out != before: w.wr(c["id"], "final_0.txt", out); w.wr(c["id"], "fallback.json", json.dumps({"model": other}))
                return c["id"]
            pool(w, again, left, Progress(w, "synth", len(left))); unload(other)
        return
    todo = [c for c in chunks if not w.has(c["id"], "final_0.txt")]
    if not todo: return
    w.log(f"== synthesis ({w.synth}): {len(todo)} to do")
    prog, tail, T = Progress(w, "synth", len(todo)), "", w.cfg["context_tail_chars"]
    for c in chunks:
        if w.has(c["id"], "final_0.txt"):
            tail = latest_final(w, c["id"])[1][-T:]; continue
        drafts = "\n\n".join(f"[Draft {k.upper()}]:\n{w.rd(c['id'], f'draft_{k}.txt')}" for k in w.drafters)
        pr = (f"[Preceding final {w.TGT}, for continuity only; do NOT translate it again]:\n{tail}\n\n" if tail else "")
        pr += w.gloss_block(c["text"]) + f"[{w.SRC} passage]:\n{c['text']}\n\n{drafts}\n\nNow write the final {w.TGT} translation of the {w.SRC} passage."
        out = restore_marks(w, c["text"], clean_output(ollama(w, w.synth, w.SYS_SYNTH, pr)))
        hard, _ = mechanical(w, c["text"], out, c["n_head"])
        if hard:
            out2 = restore_marks(w, c["text"], clean_output(ollama(w, w.synth, w.SYS_SYNTH, pr + "\n\nAvoid these problems:\n" + "\n".join(f"- {h}" for h in hard))))
            if len(mechanical(w, c["text"], out2, c["n_head"])[0]) < len(hard): out = out2
        w.wr(c["id"], "final_0.txt", out); tail = out[-T:]
        prog.tick(c["id"])
    unload(w.synth)

def needs_review(w, cid, k):
    return w.has(cid, f"final_{k}.txt") and (k == 0 or not review_passed(w, cid, k - 1))

def review_set(w, key, model, todo, tgt_name, out_name, stage, label):
    """Reviewer `key` checks every chunk in `todo` (target text in work/<cid>/<tgt_name>) and
    writes work/<cid>/<out_name>. One passage per call, or `review_batch[key]` passages per
    call through ask_review_batch. Used by the review rounds, the fluency fidelity check and
    the repair checks, so the batching decision for a model applies to all its reviews."""
    if not todo: return
    b = w.review_batch.get(key, 1)
    w.log(f"== {label} by {key} ({model}): {len(todo)} to do" + (f", {b} per call" if b > 1 else ""))
    prog = Progress(w, stage, len(todo))
    if b > 1:
        def one(g):
            outs = ask_review_batch(w, model, [(c["text"], w.rd(c["id"], tgt_name)) for c in g])
            for c, rv in zip(g, outs): w.wr(c["id"], out_name, rv); prog.tick(c["id"])
            return g[-1]["id"]
        pool(w, one, [todo[i:i + b] for i in range(0, len(todo), b)], None)
    else:
        def one(c):
            w.wr(c["id"], out_name, ask_review(w, model, c["text"], w.rd(c["id"], tgt_name)))
            return c["id"]
        pool(w, one, todo, prog)
    unload(model)

def stage_review(w, chunks, k):
    for key, model in w.reviewers.items():
        name = f"review_{k}_{key}.txt"
        todo = [c for c in chunks if needs_review(w, c["id"], k) and not w.has(c["id"], name)]
        review_set(w, key, model, todo, f"final_{k}.txt", name, f"review_{k}_{key}", f"review {k}")
    for c in chunks:
        if needs_review(w, c["id"], k) and not w.has(c["id"], f"review_{k}.json") and \
           all(w.has(c["id"], f"review_{k}_{key}.txt") for key in w.reviewers):
            rec = merge_review_files(w, c, [w.rd(c["id"], f"review_{k}_{key}.txt") for key in w.reviewers],
                                     w.rd(c["id"], f"final_{k}.txt"))
            w.wr(c["id"], f"review_{k}.json", json.dumps(rec, ensure_ascii=False, indent=1))

def stage_revise(w, chunks, k):
    name = f"final_{k}.txt"
    todo = [c for c in chunks if w.has(c["id"], f"review_{k-1}.json") and not review_passed(w, c["id"], k - 1)
            and not w.has(c["id"], name)]
    if not todo: return
    w.log(f"== revise {k} ({w.synth}): {len(todo)} to do")
    def one(c):
        prev = w.rd(c["id"], f"final_{k-1}.txt")
        rec = json.loads(w.rd(c["id"], f"review_{k-1}.json"))
        n = len(w.reviewers)
        probs = [f"[flagged by {i['agree']}/{n} reviewers]\n" + "\n".join(i["lines"]) for i in rec["issues"]]
        fresh = mechanical(w, c["text"], prev, c["n_head"])[0]     # current glossary (after feedback)
        probs += [f"[automatic check] {h}" for h in fresh]
        pr = (w.gloss_block(c["text"]) + f"[{w.SRC} passage]:\n{c['text']}\n\n[Current {w.TGT}]:\n{prev}\n\n"
              f"[Possible problems]:\n" + "\n".join(probs) + f"\n\nNow output the complete revised {w.TGT}.")
        out = restore_marks(w, c["text"], clean_output(ollama(w, w.synth, w.SYS_REVISE, pr)))
        if not out or len(out.split()) < 0.7 * len(prev.split()) or \
           len(mechanical(w, c["text"], out, c["n_head"])[0]) > len(fresh) or \
           (cites_ok(w, c["text"], prev) and not cites_ok(w, c["text"], out)):       # a revision never loses the citations
            out = prev
        w.wr(c["id"], name, out)
        return c["id"]
    pool(w, one, todo, Progress(w, f"revise_{k}", len(todo)))

def build_glossary(w):
    w.stage = "glossary"
    G.Builder(w, ollama, unload).build()
    w.gloss = w._load_glossary()
    w.log(f"glossary: {len(w.gloss)} entries ({sum(g['mode']=='hard' for g in w.gloss)} hard, "
          f"{sum(g['mode']=='count' for g in w.gloss)} formulas, {sum(g['mode']=='soft' for g in w.gloss)} soft)")

def glossary_feedback(w, chunks):
    """Find mandated renderings the round-0 reviewers object to repeatedly (an issue quoting
    the term in the source and the rendering in the target) and send them back to the
    glossary adjudicator, which makes each such entry advisory (glossary.py feedback). Runs
    once, after review round 0, so the revision rounds and terminology conformance work with
    one settled glossary; a later pass would change core vocabulary after most chunks had
    passed review and force the change through the whole text."""
    f = f"{w.work}/glossary_feedback.json"
    if os.path.exists(f) or not w.gloss: return
    occ, obj = collections.Counter(), collections.defaultdict(list)
    for c in chunks:
        if not w.has(c["id"], "review_0.json"): continue
        rec = json.loads(w.rd(c["id"], "review_0.json"))
        present = [g for g, _ in w.chunk_gloss(c["text"]) if g["mode"] in ("hard", "count")]
        for g in present: occ[g["src"]] += 1
        for i in rec["issues"]:
            for line in i["lines"]:
                for g in issue_terms(w, c, {"lines": [line]}):
                    obj[g["src"]].append(line)
    hot = {t: ls for t, ls in obj.items() if len(ls) >= 2 and len(ls) >= 0.1 * occ[t]}
    write_json(f, {"occurrences": dict(occ), "objections": {t: len(v) for t, v in obj.items()}, "revised": sorted(hot)}, indent=1)
    if not hot: return
    w.log(f"== glossary feedback from reviews: {len(hot)} entries objected to repeatedly: {sorted(hot)}")
    n = G.Builder(w, ollama, unload).feedback(hot)
    w.gloss = w._load_glossary()
    w.log(f"glossary feedback: {n} entries re-decided, now advisory")

def stage_conform(w, chunks):
    """Terminology conformance. Glossary feedback (after round 0) may change renderings after
    some chunks have already passed review with the old ones, and a revision may miss a
    mandated term; every chunk whose text still fails a terminology or formula check gets a
    targeted revision that changes only those terms.
    Guards keep an edit only if it is small (similar length, ≥ 85% character similarity),
    reduces the terminology problems and adds no other mechanical problem."""
    import difflib
    todo = [c for c in chunks if latest_final(w, c["id"])[0] is not None and not w.has(c["id"], "conform.json")]
    if not todo: return
    w.log(f"== terminology conformance ({w.synth}): {len(todo)} chunks to check")
    def one(c):
        prev = latest_final(w, c["id"])[1]
        hard = mechanical(w, c["text"], prev, c["n_head"])[0]
        terms = [h for h in hard if h.startswith("Terminology") or "formula" in h]
        rec = {"needed": bool(terms), "before": len(terms)}
        if terms:
            pr = (w.gloss_block(c["text"]) + f"[{w.SRC} passage]:\n{c['text']}\n\n[Current {w.TGT}]:\n{prev}\n\n"
                  "[Possible problems]:\n" + "\n".join(f"[automatic check] {t}" for t in terms)
                  + f"\n\nChange ONLY the wording these terminology problems require; leave every other "
                    f"word unchanged. Now output the complete revised {w.TGT}.")
            out = restore_marks(w, c["text"], clean_output(ollama(w, w.synth, w.SYS_REVISE, pr)))
            h2 = mechanical(w, c["text"], out, c["n_head"])[0] if out else hard
            t2 = [h for h in h2 if h.startswith("Terminology") or "formula" in h]
            ok = (bool(out) and 0.9 <= len(out.split()) / max(1, len(prev.split())) <= 1.1
                  and difflib.SequenceMatcher(None, prev, out).ratio() >= 0.85
                  and len(t2) < len(terms) and len(h2) - len(t2) <= len(hard) - len(terms)
                  and (cites_ok(w, c["text"], out) or not cites_ok(w, c["text"], prev)))
            rec.update({"accepted": ok, "after": len(t2)})
            if ok: w.wr(c["id"], "conform.txt", out)
        w.wr(c["id"], "conform.json", json.dumps(rec))
        return c["id"]
    pool(w, one, todo, Progress(w, "conform", len(todo)))

def run(w, chunks):
    t0 = time.time()
    w.log(f"### RUN start: {len(chunks)} chunks, {sum(c['words'] for c in chunks)} source words")
    if not w.gloss and w.cfg["glossary_build"]:
        build_glossary(w)
    for key in w.drafters: stage_draft(w, chunks, key)
    calibrate(w, w.chunks())
    stage_synth(w, chunks)
    if w.reviewers:                                       # effort low has no reviewers: the draft is the text
        stage_review(w, chunks, 0)
        glossary_feedback(w, chunks)
        for k in range(1, w.max_rounds + 1):
            stage_revise(w, chunks, k); unload(w.synth)
            stage_review(w, chunks, k)
    stage_conform(w, chunks); unload(w.synth)
    w.log(f"### RUN done in {(time.time()-t0)/3600:.2f} h")


# ====================================================================== fluency pass
def fluency_targets(w, cid):
    tgt = base_text(w, cid)
    out = []
    for line in w.rd(cid, "fluency_list.txt").splitlines():
        m = re.match(r"^\s*-\s*«(.+?)»\s*(?:\|\s*(.*))?$", line.strip())
        if m and len(m.group(1)) > 15 and m.group(1) in tgt and not m.group(1).startswith("##"):
            out.append((m.group(1), (m.group(2) or "").strip()))
    return out

def parse_edits(raw):
    m = re.search(r"\[.*\]", raw, re.S)
    try: items = json.loads(m.group(0)) if m else []
    except Exception: return []
    return [(i["old"], i["new"]) for i in items if isinstance(i, dict)
            and isinstance(i.get("old"), str) and isinstance(i.get("new"), str)]

def burden(rec):
    return sum(i["agree"] for i in rec["issues"] if not i.get("dismissed")) + 2 * len(rec["mech_hard"])

def polish(w, chunks):
    if not w.cfg["polish"]: return                        # effort low and medium
    t0 = time.time()
    w.log(f"### POLISH start: {len(chunks)} chunks")
    # 1. editor reads the translation alone and lists unclear sentences
    todo = [c for c in chunks if latest_final(w, c["id"])[0] is not None and not w.has(c["id"], "fluency_list.txt")]
    if todo:
        w.log(f"== fluency list ({w.synth}): {len(todo)} to do")
        def one(c):
            w.wr(c["id"], "fluency_list.txt", ollama(w, w.synth, w.SYS_FLUENCY, base_text(w, c["id"])) or "OK")
            return c["id"]
        pool(w, one, todo, Progress(w, "fluency_list", len(todo)))
    # 2. rewrite only those sentences, applied as exact replacements
    todo = [c for c in chunks if w.has(c["id"], "fluency_list.txt") and not w.has(c["id"], "polish.json")
            and not w.has(c["id"], "polished.txt")]
    if todo:
        w.log(f"== fluency fix ({w.synth}): {len(todo)} candidates")
        def one(c):
            tgt, targets = base_text(w, c["id"]), fluency_targets(w, c["id"])
            applied = []
            if targets:
                pr = (w.gloss_block(c["text"]) + f"[{w.SRC} passage]:\n{c['text']}\n\n[Current {w.TGT}]:\n{tgt}\n\n[Sentences to improve]:\n"
                      + "\n".join(f"- «{t}» | {r}" for t, r in targets) + "\n\nNow output the JSON array.")
                allowed, new = {t for t, _ in targets}, tgt
                for old, rep in parse_edits(ollama(w, w.synth, w.SYS_FLUENCY_FIX, pr)):
                    if old in allowed and old in new and rep.strip() and rep != old and \
                       0.6 <= len(rep.split()) / max(1, len(old.split())) <= 1.6 and not w.lang.script.search(rep):
                        new = new.replace(old, rep.strip(), 1); applied.append({"old": old, "new": rep.strip()})
                tgt = new
            w.wr(c["id"], "polish_edits.json", json.dumps(applied, ensure_ascii=False, indent=1))
            if applied: w.wr(c["id"], "polished.txt", tgt)
            else: w.wr(c["id"], "polish.json", json.dumps({"accepted": False, "reason": "no edits"}))
            return c["id"]
        pool(w, one, todo, Progress(w, "fluency_fix", len(todo)))
    unload(w.synth)
    # 3. cross-validated fidelity check; keep polish only if not worse
    todo = [c for c in chunks if w.has(c["id"], "polished.txt") and not w.has(c["id"], "polish.json")]
    for key, model in w.reviewers.items():
        sub = [c for c in todo if not w.has(c["id"], f"review_p_{key}.txt")]
        review_set(w, key, model, sub, "polished.txt", f"review_p_{key}.txt", f"review_p_{key}", "fluency fidelity check")
    for c in todo:
        cid = c["id"]
        if not all(w.has(cid, f"review_p_{key}.txt") for key in w.reviewers): continue
        k, _ = latest_final(w, cid)
        before = json.loads(w.rd(cid, f"review_{k}.json")) if w.has(cid, f"review_{k}.json") else None
        after = merge_review_files(w, c, [w.rd(cid, f"review_p_{key}.txt") for key in w.reviewers], w.rd(cid, "polished.txt"))
        ok = before is not None and burden(after) <= burden(before) and len(after["mech_hard"]) <= len(before["mech_hard"]) and cites_kept(before, after)
        w.wr(cid, "polish.json", json.dumps({"accepted": ok, "burden_before": burden(before) if before else None,
                                             "burden_after": burden(after), "review": after}, ensure_ascii=False, indent=1))
    w.log(f"### POLISH done in {(time.time()-t0)/3600:.2f} h")


# ====================================================================== targeted repair
def agreed_burden(rec):
    """Issues raised by 2+ reviewers, weighted by agreement, plus hard mechanical failures."""
    return sum(i["agree"] for i in rec["issues"] if i["agree"] >= 2 and not i.get("dismissed")) + 2 * len(rec["mech_hard"])

def agreed_issues(rec):
    return [i for i in rec["issues"] if i["agree"] >= 2 and not i.get("dismissed")]

def same_place(w, a, b):
    """Two issues are about the same place when their quoted source words overlap as merge_review_files
    groups reviewers' lines: at least max(1, min(3, half the shorter quote + 1)) shared source tokens."""
    def toks(i):
        m = re.search(r"«([^»]*)»", i["lines"][0]); return w.lang.tokens(m.group(1)) if m else set()
    ta, tb = toks(a), toks(b)
    return bool(ta and tb) and len(ta & tb) >= max(1, min(3, min(len(ta), len(tb)) // 2 + 1))

def edit_outcome(w, before, after, edits):
    """What an edit did to the agreed issues it was asked about: (targeted, resolved, persisting, new_in_edit).
    A targeted issue (2+ reviewers before the edit) persists when an agreed issue of the edited text is about
    the same place (same_place); a new agreed issue lies inside the edit when its quoted target words occur in
    the edit's new text (as a substring, or sharing 3+ words). Rule justified by the survey of 2026-11-28 over
    the 13 failed high runs (2,926 repair rounds, 1,937 rejected): 1,216 rejections left a targeted issue
    standing, 235 resolved every targeted issue but a new agreed issue lay inside the edit, and 352 resolved
    every targeted issue and were rejected only for new agreed issues elsewhere in the passage, which the
    reviewers raised against text the edit had not touched and had not raised against the same words before."""
    targeted = agreed_issues(before); aft = agreed_issues(after)
    persisting = [t for t in targeted if any(same_place(w, t, a) for a in aft)]
    resolved = [t for t in targeted if t not in persisting]
    new = [a for a in aft if not any(same_place(w, a, b) for b in before["issues"])]
    edited = G.fold(" ".join(e["new"] for e in edits))
    def in_edit(a):
        q = re.findall(r"«([^»]*)»", a["lines"][0]); q = G.fold(q[1]) if len(q) > 1 else ""
        return bool(q.strip()) and (q in edited or len(set(q.split()) & set(edited.split())) >= 3)
    return targeted, resolved, persisting, [a for a in new if in_edit(a)]

def repair_model(w, r, prev, agreed):
    """Who writes round r's correction of a chunk: the synthesis model for a chunk's first attempt; after an
    attempt (accepted with an issue standing, rejected, or without edits) one of the reviewers who raised the
    open agreed issues, other than the last writer, taken in turn by round. Returns (key, model); the synthesis
    model's key is "synth"."""
    if not prev: return "synth", w.synth
    cands = [k for k in w.reviewers if any(k in i["by"] for i in agreed) and w.reviewers[k] != prev.get("model")]
    if not cands: return "synth", w.synth
    k = cands[(r - 1) % len(cands)]
    return k, w.reviewers[k]

def stage_sense(w, chunks):
    """Sense check for mandated terms the final text does not render and no reviewer
    objected to. A hard term can be used in another sense in a particular passage (نفس
    "soul" vs "self"); the term check would then flag a correct translation, and forcing the
    rendering would make it wrong. Every reviewer model reads the source passage and says,
    per term, whether the mandated rendering fits its sense here. A majority NO releases the
    term for this chunk (sense.json); otherwise it stays a problem for repair. The vote sees
    the source only, not the translation."""
    todo = []
    for c in chunks:
        if latest_final(w, c["id"])[0] is None or all(w.has(c["id"], f"sense_{key}.txt") for key in w.reviewers): continue
        text, rec, rel, _ = final_state(w, c["id"])
        if rec is None: continue
        ft = G.fold(text)
        miss = [g for g, _ in w.chunk_gloss(c["text"]) if g["mode"] == "hard" and g["src"] not in rel
                and not all(a in ft for a in g["accept"])]
        if miss: todo.append((c, miss))
    if not todo: return
    released = sense_vote(w, todo)
    w.log(f"sense check: {len(todo)} chunks, {released} term occurrences released")

def sense_vote(w, todo, tag=""):
    """The vote of stage_sense for `todo` = [(chunk, [glossary entries])]: every reviewer reads the source
    passage alone and answers YES or NO per term (work/<cid>/sense<tag>_<key>.txt); a majority NO releases the
    term for the chunk. The releases are merged into sense.json (checked, votes, release), which final_state
    applies to every later text of the chunk. Returns the number of term occurrences released. Called by
    stage_sense for the terms the final text does not render and by repair for a mandated rendering an edit
    removed (tag "_r<round>")."""
    if not todo: return 0
    for key, model in w.reviewers.items():
        sub = [(c, m) for c, m in todo if not w.has(c["id"], f"sense{tag}_{key}.txt")]
        if not sub: continue
        w.log(f"== sense check{' repair ' + tag[2:] if tag else ''} by {key} ({model}): {len(sub)} chunks")
        def one(item):
            c, miss = item
            pr = (f"[{w.SRC} passage]:\n{c['text']}\n\n[Terms]:\n"
                  + "\n".join(f"{g['src']} = \"{g['show']}\"" for g in miss))
            w.wr(c["id"], f"sense{tag}_{key}.txt", ollama(w, model, w.SYS_SENSE, pr) or "[empty]")
            return c["id"]
        pool(w, one, sub, Progress(w, f"sense{tag}_{key}", len(sub)))
        unload(model)
    released = 0
    for c, miss in todo:
        if not all(w.has(c["id"], f"sense{tag}_{key}.txt") for key in w.reviewers): continue
        votes = {}
        for key in w.reviewers:
            for line in w.rd(c["id"], f"sense{tag}_{key}.txt").splitlines():
                parts = [p.strip() for p in line.strip().lstrip("-• ").split("|")]
                if len(parts) < 2 or parts[1].upper() not in ("YES", "NO"): continue
                for g in miss:
                    if w.lang.norm(parts[0].split("=")[0].strip()) == w.lang.norm(g["src"]):
                        votes.setdefault(g["src"], {})[key] = parts[1].upper()
        rel = sorted(t for t, v in votes.items() if sum(x == "NO" for x in v.values()) * 2 > len(w.reviewers))
        released += len(rel)
        old = json.loads(w.rd(c["id"], "sense.json")) if w.has(c["id"], "sense.json") else {"checked": [], "votes": {}, "release": []}
        w.wr(c["id"], "sense.json", json.dumps({"checked": sorted(set(old["checked"]) | {g["src"] for g in miss}),
                                               "votes": {**old["votes"], **votes}, "release": sorted(set(old["release"]) | set(rel))},
                                              ensure_ascii=False, indent=1))
    return released

def stage_verify(w, chunks):
    """Cross-validation of single-reviewer issues in the final text. Each issue raised by
    one reviewer goes to every other reviewer, who answers VALID or INVALID after checking
    the source. If any confirms it, its agreement count rises (and repair treats it as
    agreed); if all others reject it, it is dismissed and no longer blocks a pass. Results
    are tied to the text they judged (verify_<origin>.json), so a repaired text is verified
    afresh."""
    todo = []
    for c in chunks:
        if latest_final(w, c["id"])[0] is None: continue
        text, rec, rel, origin = final_state(w, c["id"])
        if rec is None or w.has(c["id"], f"verify_{origin}.json"): continue
        singles = single_issues(rec)
        if singles: todo.append((c, text, origin, singles))
    verify_singles(w, todo)

def verify_singles(w, todo):
    """Ask every other reviewer about each single-reviewer issue; todo holds
    (chunk, text, origin, issues). Writes verify_<origin>_<key>.txt and verify_<origin>.json."""
    if not todo: return
    for key, model in w.reviewers.items():
        sub = [t for t in todo if not w.has(t[0]["id"], f"verify_{t[2]}_{key}.txt")
               and any(key not in i["by"] for i in t[3])]
        if not sub: continue
        w.log(f"== verify single-reviewer issues by {key} ({model}): {len(sub)} chunks")
        def one(t):
            c, text, origin, singles = t
            mine = [(n, i) for n, i in enumerate(singles, 1) if key not in i["by"]]
            pr = (f"[{w.SRC} passage]:\n{c['text']}\n\n[{w.TGT} translation]:\n{text}\n\n[Objections]:\n"
                  + "\n".join(f"{n}. " + i["lines"][0].lstrip("- ") for n, i in mine))
            w.wr(c["id"], f"verify_{origin}_{key}.txt", ollama(w, model, w.SYS_VERIFY, pr) or "[empty]")
            return c["id"]
        pool(w, one, sub, Progress(w, f"verify_{key}", len(sub)))
        unload(model)
    tally = collections.Counter()
    for c, text, origin, singles in todo:
        out = []
        for n, i in enumerate(singles, 1):
            conf, rej = [], []
            for key in w.reviewers:
                if key in i["by"] or not w.has(c["id"], f"verify_{origin}_{key}.txt"): continue
                for line in w.rd(c["id"], f"verify_{origin}_{key}.txt").splitlines():
                    m = re.match(r"^\s*[-•]?\s*(\d+)\s*[.|:)]\s*\|?\s*(VALID|INVALID)\b", line.strip(), re.I)
                    if m and int(m.group(1)) == n:
                        (conf if m.group(2).upper() == "VALID" else rej).append(key); break
            out.append({"lines": i["lines"], "by": i["by"], "confirm": conf, "reject": rej})
            tally["confirmed" if conf else "dismissed" if len(rej) == len(w.reviewers) - 1 else "undecided"] += 1
        w.wr(c["id"], f"verify_{origin}.json", json.dumps({"issues": out}, ensure_ascii=False, indent=1))
    w.log(f"verify: {len(todo)} chunks; single-reviewer issues {dict(tally)}")

REPAIR_FILE = re.compile(r"(?:repair_|repaired_|review_r|verify_repair_|sense_r)(\d+)[._]")   # what a repair round writes in work/<cid>/

def drop_repair_rounds(w, cid, r0):
    """Remove repair rounds >= r0 of a chunk (their starting text is no longer final). Returns the count."""
    d = os.path.dirname(w.path(cid, "x")); n = 0
    for f in os.listdir(d):
        m = REPAIR_FILE.match(f)
        if m and int(m.group(1)) >= r0: os.remove(os.path.join(d, f)); n += 1
    return n

RETIRABLE = ("repair", "draft", "title")   # what `kit.py retire --stage` can set back: a stage's files and those of every later stage (repair);
                                  # or, for `draft`, only the chunks the current hard checks reject, from the start

def retire_stage(w, stage):
    """Set a finished work back to before `stage`, so a resume (`kit.py all`, or the queue's run) redoes
    that stage and everything after it with the current code, from the stages before it unchanged. Like
    _retire_changed_chunks this removes files and never edits one: the work is re-run through the fixed
    process. For `repair`: every repair round of every chunk (REPAIR_FILE: the edits, the repaired texts,
    their cross-reviews and verifications, the rounds' sense votes), the reports and evaluation (out/), the
    export copies and STATUS.txt. Kept: the first sense check and the verification of the text before repair
    (they are about that text, which stays the starting point), sense.json (a release is the reviewers'
    judgement that the mandated rendering does not fit the passage, true of the passage whichever round
    asked), and names.json (its votes are cached by spelling group; the stage recomputes the map when the
    book's text changes). For `draft`: only the chunks whose final text fails a hard mechanical check
    under the current rules (a check added after the run, like BARE_HEADING) lose all their files, so
    the resume translates them again from the start; every other chunk keeps everything. This is how a
    finished work is brought up to a stricter check without touching what passes it. Returns the number
    of files removed from the chunks."""
    import shutil
    if stage not in RETIRABLE: raise SystemExit(f"retire: stage must be one of {', '.join(RETIRABLE)}")
    n = m = 0
    if stage == "draft":
        for c in w.chunks():
            cid = c["id"]; d = os.path.join(w.work, cid)
            if not os.path.isdir(d) or latest_final(w, cid)[0] is None: continue
            text, rec, rel, origin = final_state(w, cid)
            hard = mechanical(w, c["text"], text, c["n_head"], rel)[0]
            if not hard: continue
            k = sum(len(fs) for _, _, fs in os.walk(d)); shutil.rmtree(d); n += k; m += 1
            w.log(f"retire draft: {cid} fails a hard check and is translated again: {hard[0]}")
    for cid in sorted(os.listdir(w.work)) if (stage == "repair" and os.path.isdir(w.work)) else []:
        if not os.path.isdir(os.path.join(w.work, cid)): continue
        k = drop_repair_rounds(w, cid, 1)
        n += k; m += bool(k)
    if stage == "title" and os.path.exists(f"{w.dir}/titles.json"): os.remove(f"{w.dir}/titles.json"); n += 1   # the English names are asked again; every chunk stays
    for d in ("out", "export"): shutil.rmtree(f"{w.dir}/{d}", ignore_errors=True)
    if os.path.exists(f"{w.dir}/STATUS.txt"): os.remove(f"{w.dir}/STATUS.txt")
    w.log(f"retire {stage}: {n} files of {m} chunks removed; out/, export/ and STATUS.txt removed; the next run redoes "
          + ("the retired chunks from the start" if stage == "draft" else f"{stage} and the stages after it"))
    return n

def repair(w, chunks):
    """Targeted repair of the final text. Whole-passage revision often fails on agreed
    issues: the rewrite is rejected by a guard, or a mandated glossary rendering is the error
    (a hard term used in another sense here) and the term check blocks the fix. Here the
    synthesis model sees only issues raised by 2+ reviewers and failing mechanical checks,
    and answers with exact old→new replacements. A hard term that 2+ reviewers object to in
    this passage is released for it (preferred, not mandatory); a mandated rendering that an
    edit removes goes to the sense vote (sense_vote), and a majority NO releases it too. The
    edited text is cross-reviewed by every reviewer, its single-reviewer issues are verified
    like those of the text before, and it is kept when it resolves at least one of the issues
    it was asked about, leaves no new agreed issue inside the edited text, adds no hard
    mechanical failure and keeps the citations (edit_outcome); an edit asked only about
    failing checks is kept when the agreed burden goes down. Rounds repeat until one
    resolves less than repair_min_gain of the issues it targeted, at most repair_rounds
    times; a later round continues chunks whose previous repair was accepted, retries
    rejected ones (showing the model the rejected edits and the reviewers' objections to
    them) and takes up newly confirmed issues. A chunk's first correction is written by the
    synthesis model, the later ones by the reviewers who raised the standing issues in turn
    (repair_model). Decisions not made by the verified gate are made again; when one changes,
    the chunk's later rounds are redone. A chunk for which the model proposes no edit is asked
    once more, in the same round, about its failing automatic checks alone; if that also
    yields no edit, another model is asked in the next round, and the chunk is not retried
    after that one proposes no edit either. The sense check and verification run first."""
    if not w.repair_rounds or not w.reviewers: return    # effort low and medium: no sense check, verification or repair
    t0 = time.time()
    w.log(f"### REPAIR start: {len(chunks)} chunks")
    n = len(w.reviewers)
    stage_sense(w, chunks)
    stage_verify(w, chunks)
    for r in range(1, w.repair_rounds + 1):
        # 1. edits for every chunk with agreed issues or hard mechanical failures
        todo = []
        for c in chunks:
            cid = c["id"]
            if latest_final(w, cid)[0] is None or w.has(cid, f"repair_{r}_edits.json"): continue
            prev = json.loads(w.rd(cid, f"repair_{r-1}.json")) if r > 1 and w.has(cid, f"repair_{r-1}.json") else None
            text, rec, rel, _ = final_state(w, cid, upto=r - 1)
            if rec is None: continue
            agreed = [i for i in rec["issues"] if i["agree"] >= 2]
            key, model = repair_model(w, r, prev, agreed)
            if prev and prev.get("reason") == "no edits" and (prev.get("model", w.synth) != w.synth or key == "synth"):
                continue                               # two models (or the only one available) found nothing to change
            new_rel = [g for i in agreed for g in issue_terms(w, c, i, ("hard",)) if g["src"] not in rel]
            release = sorted(set(rel) | {g["src"] for g in new_rel})
            hard = mechanical(w, c["text"], text, c["n_head"], release)[0]
            retry = prev if prev and not prev.get("accepted") and prev.get("reason") != "no edits" else None
            stood = prev if prev and prev.get("accepted") and prev.get("persisting") else None
            if agreed or hard: todo.append((c, text, dict(rec, mech_hard=hard), release, new_rel, retry, stood, key, model))
        if todo:
            by_model = collections.Counter(m for *_, m in todo)
            w.log(f"== repair {r} edits ({', '.join(f'{m}: {k}' for m, k in by_model.items())}): {len(todo)} chunks")
            def one(item):
                c, text, before, release, new_rel, retry, stood, key, model = item
                agreed = [i for i in before["issues"] if i["agree"] >= 2]
                probs = [f"[flagged by {i['agree']}/{n} reviewers]\n" + "\n".join(i["lines"]) for i in agreed]
                probs += [f"[automatic check] {h}" for h in before["mech_hard"]]
                probs += [f"[note] Reviewers object to \"{g['show']}\" for {g['src']} in this passage; render "
                          f"{g['src']} as this context requires." for g in {g["src"]: g for g in new_rel}.values()]
                if retry:                              # the previous attempt and why it was rejected
                    tried = json.loads(w.rd(c["id"], f"repair_{r-1}_edits.json"))["edits"]
                    left = [i for i in retry["review"]["issues"] if i["agree"] >= 2] or retry["review"]["issues"]
                    probs += ["[note] A previous correction was rejected by the reviewers. It made these edits:\n"
                              + "\n".join(f"  «{e['old']}» → «{e['new']}»" for e in tried)
                              + "\nAfter it, the reviewers raised:\n" + "\n".join(l for i in left for l in i["lines"])
                              + "\nPropose a different correction."]
                elif stood:                            # the previous attempt was kept but left an objection standing
                    tried = json.loads(w.rd(c["id"], f"repair_{r-1}_edits.json"))["edits"]
                    probs += ["[note] A previous correction made these edits:\n"
                              + "\n".join(f"  «{e['old']}» → «{e['new']}»" for e in tried)
                              + "\nThe problems listed above are what the reviewers still raise after it; correct them differently."]
                head = w.gloss_block(c["text"], release) + f"[{w.SRC} passage]:\n{c['text']}\n\n[Current {w.TGT}]:\n{text}\n\n"
                def ask(probs):
                    cur, applied = text, []
                    for old, rep in parse_edits(ollama(w, model, w.SYS_REPAIR, head + "[Problems]:\n" + "\n".join(probs) + "\n\nNow output the JSON array.")):
                        rep = rep.strip()
                        if old.strip() and cur.count(old) == 1 and rep and rep != old and not w.lang.script.search(rep):
                            cur = cur.replace(old, rep, 1); applied.append({"old": old, "new": rep})
                    return cur, applied
                cur, applied = ask(probs)
                checks_only = False
                if not applied and before["mech_hard"]:  # no edit at all: ask once more about the failing checks alone
                    checks_only = True
                    probs = [f"[automatic check] {h}" for h in before["mech_hard"]] + [
                        "[note] A previous correction proposed no edit. Each automatic check above compares the "
                        f"translation with the {w.SRC} mechanically; find the place in the passage it points to "
                        "and correct it if the problem is real."]
                    cur, applied = ask(probs)
                w.wr(c["id"], f"repair_{r}_edits.json", json.dumps(
                    {"release": release, "problems": probs, "edits": applied, "before": before, "model": model,
                     "base_sha": _sha_text(text), "checks_only": checks_only}, ensure_ascii=False, indent=1))
                if applied: w.wr(c["id"], f"repaired_{r}.txt", cur)
                else: w.wr(c["id"], f"repair_{r}.json", json.dumps({"accepted": False, "reason": "no edits", "release": release,
                                                                    "checks_only": checks_only, "model": model}))
                return c["id"]
            pool(w, one, todo, Progress(w, f"repair_{r}", len(todo)))
            for m in by_model: unload(m)
        # 2. cross-validated check of the edited text (a decision made before the gate
        #    verified both sides is made again)
        def gated(cid):
            return w.has(cid, f"repair_{r}.json") and json.loads(w.rd(cid, f"repair_{r}.json")).get("gate") == "verified"
        pend = [c for c in chunks if w.has(c["id"], f"repaired_{r}.txt") and not gated(c["id"])]
        for key, model in w.reviewers.items():
            sub = [c for c in pend if not w.has(c["id"], f"review_r{r}_{key}.txt")]
            review_set(w, key, model, sub, f"repaired_{r}.txt", f"review_r{r}_{key}.txt", f"review_r{r}_{key}", f"repair {r} check")
        # 3. verify the single-reviewer issues of the edited text, so that both sides of the
        #    comparison are cross-validated (the text before was verified as the final text)
        ready, vtodo = [], []
        for c in pend:
            cid = c["id"]
            if not all(w.has(cid, f"review_r{r}_{key}.txt") for key in w.reviewers): continue
            e = json.loads(w.rd(cid, f"repair_{r}_edits.json"))
            base, before = final_state(w, cid, upto=r - 1)[:2]
            if e.get("base_sha", _sha_text(base)) != _sha_text(base):   # built on a text no longer final
                drop_repair_rounds(w, cid, r); continue
            after = merge_review_files(w, c, [w.rd(cid, f"review_r{r}_{key}.txt") for key in w.reviewers],
                                       w.rd(cid, f"repaired_{r}.txt"), e["release"])
            ready.append((c, e, before, after))
            if single_issues(after) and not w.has(cid, f"verify_repair_{r}.json"):
                vtodo.append((c, w.rd(cid, f"repaired_{r}.txt"), f"repair_{r}", single_issues(after)))
        verify_singles(w, vtodo)
        # 3b. a mandated rendering the edit removed (a hard term check the text before passed and the edited
        #     text fails) goes to the sense vote; a majority NO releases the term for the chunk, and both sides
        #     are then checked without it. The glossary is built by the models and can be wrong for a passage
        #     (a stem shared with another word, a name conflated with a place, a word in another sense): in
        #     the survey of 2026-11-28, 119 of the 1,937 rejected rounds failed a term check the text before
        #     had passed, 26 of them with every targeted issue resolved and no other objection.
        vote = []
        for c, e, before, after in ready:
            gone = [m for m in after["mech_hard"] if m.startswith("Terminology") and m not in before["mech_hard"]]
            terms = [g for g, _ in w.chunk_gloss(c["text"]) if g["mode"] == "hard" and g["src"] not in e["release"]
                     and any(f" contains {g['src']};" in m for m in gone)]
            if terms: vote.append((c, terms))
        if vote:
            w.log(f"repair {r}: {sense_vote(w, vote, f'_r{r}')} mandated rendering(s) removed by an edit released by the sense vote ({len(vote)} chunks)")
            for n_, (c, e, before, after) in enumerate(ready):
                cid = c["id"]
                rel = set(e["release"]) | set(json.loads(w.rd(cid, "sense.json"))["release"]) if w.has(cid, "sense.json") else set(e["release"])
                if rel == set(e["release"]): continue
                e["release"] = sorted(rel)
                w.wr(cid, f"repair_{r}_edits.json", json.dumps(e, ensure_ascii=False, indent=1))
                before = final_state(w, cid, upto=r - 1)[1]
                after = merge_review_files(w, c, [w.rd(cid, f"review_r{r}_{key}.txt") for key in w.reviewers],
                                           w.rd(cid, f"repaired_{r}.txt"), e["release"])
                ready[n_] = (c, e, before, after)
        # 4. keep an edit that resolves at least one of the issues it was asked about and leaves no new agreed
        #    issue inside the edited text; new agreed issues elsewhere in the passage stay in the record and
        #    are taken up by the next round (edit_outcome). An edit asked only about failing checks is kept
        #    when the agreed burden goes down. Nothing may add a hard mechanical failure or lose a citation.
        acc = 0; tally = collections.Counter()
        for c, e, before, after in ready:
            cid = c["id"]
            after = apply_verify(w, cid, after, f"repair_{r}")
            targeted, resolved, persisting, new_in_edit = edit_outcome(w, before, after, e["edits"])
            better = (bool(resolved) and not new_in_edit) if targeted else agreed_burden(after) < agreed_burden(before)
            ok = better and len(after["mech_hard"]) <= len(before["mech_hard"]) and cites_kept(before, after)
            old = json.loads(w.rd(cid, f"repair_{r}.json")) if w.has(cid, f"repair_{r}.json") else None
            if old is not None and bool(old.get("accepted")) != ok:
                drop_repair_rounds(w, cid, r + 1)      # later rounds started from the other text
            acc += ok
            # counted for the stop rule: the targeted issues, or for an edit asked only about failing checks the
            # checks themselves, and how many the edit resolved (the stop rule counts kept edits only)
            tn = len(targeted) or len(before["mech_hard"])
            rn = len(resolved) if targeted else max(0, len(before["mech_hard"]) - len(after["mech_hard"]))
            tally["targeted"] += tn; tally["resolved"] += rn if ok else 0
            tally["persisting"] += len(persisting); tally["new_in_edit"] += len(new_in_edit)
            w.wr(cid, f"repair_{r}.json", json.dumps(
                {"accepted": ok, "gate": "verified", "release": e["release"], "model": e.get("model", w.synth),
                 "targeted": tn, "resolved": rn, "persisting": len(persisting), "new_in_edit": len(new_in_edit),
                 "agreed_before": agreed_burden(before), "agreed_after": agreed_burden(after),
                 "burden_before": burden(before), "burden_after": burden(after), "review": after}, ensure_ascii=False, indent=1))
        if ready: w.log(f"repair {r}: {acc} of {len(ready)} edited chunks accepted; targeted issues {tally['targeted']}, "
                        f"resolved by accepted edits {tally['resolved']}, persisting {tally['persisting']}, new inside the edits {tally['new_in_edit']}")
        # 5. stop when a round resolves too little of what it targeted (or nothing is left)
        start = sum(j["targeted"] for c in chunks if w.has(c["id"], f"repair_{r}.json")
                    for j in [json.loads(w.rd(c["id"], f"repair_{r}.json"))] if "targeted" in j)
        gain = sum(j["resolved"] for c in chunks if w.has(c["id"], f"repair_{r}.json")
                   for j in [json.loads(w.rd(c["id"], f"repair_{r}.json"))] if j.get("accepted") and "targeted" in j)
        frac = gain / start if start else 0.0
        w.log(f"repair {r}: targeted issues {start}, resolved {gain} ({frac:.1%})")
        if not any(w.has(c["id"], f"repair_{r}_edits.json") for c in chunks) or frac < w.repair_min_gain:
            if r < w.repair_rounds: w.log(f"repair: stopping after round {r} (gain below {w.repair_min_gain:.0%})")
            break
    stage_verify(w, chunks)                            # repaired texts carry fresh, unverified reviews
    w.log(f"### REPAIR done in {(time.time()-t0)/3600:.2f} h")


# ====================================================================== name spelling
def stage_names(w, chunks):
    """Name-spelling conformance, work-wide. The glossary fixes the spelling of the names it
    holds; every other name is spelled by each model as it goes, so the book ends up with
    Abū and Abu, ʿAbd and Abd. Here the spellings of the whole final text are grouped by
    variant_key (same letters once diacritics, ʿ/ʾ, apostrophes, hyphens and the article are
    ignored), and each group with more than one spelling gets one spelling:
      1. a spelling used by a glossary name wins (the glossary is the work's convention);
      2. otherwise every reviewer model sees the group with a passage per spelling and says
         whether the spellings are one name and which spelling the language's convention
         requires; a majority must agree they are one name; a spelling at least two models
         give wins, else the synthesis model adjudicates among the proposals;
      3. a proposal is valid only if it is the same name (same letters, G.same_name) and
         contains no source script.
    The map (names.json) is applied to whole tokens when the book is assembled or judged;
    the per-chunk state is untouched, so repair can continue underneath. The map is kept only
    where it adds no hard mechanical problem to any chunk. Votes are cached per group, so a
    rerun after more repair asks only about new groups."""
    if not w.cfg["names"] or not w.reviewers: return     # effort low: nobody to vote
    import unicodedata
    nfc = lambda x: unicodedata.normalize("NFC", x)
    done = [c for c in chunks if latest_final(w, c["id"])[0] is not None]
    if not done: return
    texts = {c["id"]: final_state(w, c["id"])[0] for c in done}
    book = "\n".join(texts[c["id"]] for c in done)
    sha = _sha_text(book)
    f = f"{w.work}/names.json"
    old = read_json(f) if os.path.exists(f) else {}
    if old.get("sha") == sha: return
    w.log(f"### NAMES start: {len(done)} chunks")
    groups = spelling_variants(book)
    votes = old.get("votes", {})
    ctx = {}                                           # first passage per spelling
    for m, base in name_tokens(book):
        if base not in ctx:
            a, b = max(0, m.start() - 60), min(len(book), m.end() + 60)
            ctx[base] = re.sub(r"\s+", " ", book[a:b]).strip()
    gl = {base for g in w.gloss if g["type"] == "name" for _, base in name_tokens(g["show"])}
    def valid(sp, var):
        sp = nfc((sp or "").strip())
        if sp.startswith("al-"): sp = sp[3:]
        m = NAME_TOKEN.fullmatch(sp)
        if not m or m.group(1) or w.lang.script.search(sp) or not any(G.same_name(sp, x) for x in var): return None
        return sp
    decisions, need = [], []
    for v in groups:
        var = dict(v); sig = "|".join(sorted(var))
        ingl = [x for x in var if x in gl]
        if ingl: decisions.append({"variants": var, "spelling": max(ingl, key=lambda x: var[x]), "how": "glossary"})
        else: need.append((sig, var))
    def block(n, var):
        return (f"{n}. " + " / ".join(f'"{x}" ({c}×)' for x, c in sorted(var.items(), key=lambda t: -t[1])) + "\n"
                + "\n".join(f"   - «…{ctx.get(x, x)}…»" for x in var))
    for key, model in w.reviewers.items():
        sub = [(sig, var) for sig, var in need if key not in votes.get(sig, {})]
        if not sub: continue
        w.log(f"== name spelling vote by {key} ({model}): {len(sub)} groups")
        prog = Progress(w, f"names_{key}", len(sub))
        for b in range(0, len(sub), 15):
            part = sub[b:b + 15]
            got = {}
            for x in G.parse_json_list(ollama(w, model, w.SYS_NAMES, "\n\n".join(block(n, var) for n, (_, var) in enumerate(part, 1)))):
                try: got[int(x.get("group"))] = x
                except Exception: pass
            for n, (sig, var) in enumerate(part, 1):
                x = got.get(n)
                votes.setdefault(sig, {})[key] = ({"same": bool(x.get("same")), "spelling": str(x.get("spelling") or "")}
                                                  if isinstance(x, dict) else None)
                prog.tick(sig[:30])
            write_json(f, {**old, "sha": None, "votes": votes}, indent=1)      # checkpoint; map unchanged
        unload(model)
    n_rev, adj = len(w.reviewers), []
    for sig, var in need:
        vs = [v for v in votes.get(sig, {}).values() if v]
        if not vs: decisions.append({"variants": var, "spelling": None, "how": "no answer"}); continue
        if sum(v["same"] for v in vs) * 2 <= n_rev:
            decisions.append({"variants": var, "spelling": None, "how": "not the same name"}); continue
        props = [p for p in (valid(v["spelling"], var) for v in vs if v["same"]) if p]
        cnt = collections.Counter(props)
        if cnt and cnt.most_common(1)[0][1] >= 2:
            decisions.append({"variants": var, "spelling": cnt.most_common(1)[0][0], "how": f"vote {cnt.most_common(1)[0][1]}/{len(vs)}"})
        elif props: adj.append((var, sorted(set(props))))
        else: decisions.append({"variants": var, "spelling": None, "how": "no valid proposal"})
    if adj:
        w.log(f"== name spelling adjudication ({w.synth}): {len(adj)} groups without a majority")
        for var, props in adj:
            pr = (block(1, var) + "\nSpellings proposed by independent translators: " + ", ".join(f'"{p}"' for p in props)
                  + '\nChoose the one spelling to use everywhere. Output ONLY JSON: {"spelling": "..."}')
            m = re.search(r"\{.*\}", ollama(w, w.synth, w.SYS_NAMES, pr), re.S)
            try: sp = valid(json.loads(m.group(0)).get("spelling", ""), var) if m else None
            except Exception: sp = None
            decisions.append({"variants": var, "spelling": sp, "how": "adjudicated" if sp else "adjudication invalid"})
        unload(w.synth)
    def build_map():
        return {x: d["spelling"] for d in decisions if d["spelling"] for x in d["variants"] if x != d["spelling"]}
    w.names = build_map()
    bad = set()                                        # chunks where the respelling adds a hard problem
    for c in done:
        t = texts[c["id"]]
        if len(mechanical(w, c["text"], respell(w, t), c["n_head"])[0]) > len(mechanical(w, c["text"], t, c["n_head"])[0]):
            bad |= {base for _, base in name_tokens(t)}
    for d in decisions:
        if d["spelling"] and any(x in bad for x in d["variants"]):
            d.update(spelling=None, how=d["how"] + "; dropped: adds a mechanical problem")
    w.names = build_map()
    write_json(f, {"sha": sha, "groups": decisions, "votes": votes, "map": w.names}, indent=1)
    how = collections.Counter(d["how"].split(" ")[0] for d in decisions)
    w.log(f"### NAMES done: {len(groups)} variant groups; unified {sum(1 for d in decisions if d['spelling'])} "
          f"(glossary {how['glossary']}, vote {how['vote']}, adjudicated {how['adjudicated']}); "
          f"different names {how['not']}; undecided {len(decisions) - sum(1 for d in decisions if d['spelling']) - how['not']}; "
          f"{len(w.names)} spellings replaced")

# ====================================================================== assembly
def uncertainty_items(rec, n_rev):
    """The grounds on which the kit itself regards a chunk's final text as uncertain, one item each:
    an open issue raised or confirmed by 2+ reviewers (with the phrase it concerns, as the reviewer
    quoted it) or a failing hard mechanical check. Composed from the review record, not by a model;
    the translation is left as it is."""
    if rec is None: return []
    parts = []
    for i in open_issues(rec):
        if i["agree"] < 2: continue
        line = i["lines"][0]
        m = re.match(r"^\s*-\s*(OMISSION|ADDITION|MISTRANSLATION)", line, re.I)
        kind = m.group(1).lower() if m else "problem"
        q = [x.strip() for x in re.findall(r"«([^»]*)»", line)]
        at = f" at «{q[1]}»" if len(q) > 1 and q[1] else (f" of «{q[0]}»" if q and q[0] else "")
        parts.append(f"possible {kind}{at} (flagged by {i['agree']} of {n_rev} reviewers)")
    parts += [f"automatic check: {h.rstrip('.')}" for h in rec["mech_hard"]]
    return parts

def uncertainty_text(items):
    """The wording of an uncertainty note from its items; the book sets it as an italic blockquote."""
    return "Uncertain passage: " + "; ".join(items) + ". See QUALITY_REPORT.md." if items else ""

def uncertainty_note(w, rec, n_rev):
    """Note placed under a chunk in the book when the kit regards its final text as uncertain
    (uncertainty_items); the reader sees where the doubt lies and what it concerns."""
    t = uncertainty_text(uncertainty_items(rec, n_rev))
    return f"> *{t}*" if t else ""

def place_uncertainty(items, passages):
    """Where a chunk's uncertainty goes in the cited edition, where every passage is read alone: each
    item under the first of the chunk's passages whose text holds the phrase it quotes (the «…» the
    reviewer gave), the others (a mechanical check, an issue without a quotation, a quotation the
    revision has since changed) under the chunk's last passage; one note per passage, in the book's
    wording. A note already worded (a string) goes under the last passage."""
    if not items or not passages: return []
    if isinstance(items, str): return [(passages[-1][0], re.sub(r"^>\s*", "", items, flags=re.M).strip())]
    by_key = {}
    for it in items:
        quoted = [" ".join(q.split()) for q in re.findall(r"«([^»]*)»", it) if q.strip()]
        home = next((k for k, t in passages if any(q in " ".join(t.split()) for q in quoted)), passages[-1][0])
        by_key.setdefault(home, []).append(it)
    return [(k, f"*{uncertainty_text(v)}*") for k, v in by_key.items()]

def method_sentence(w):
    """The book's header: what was done to the text, by effort level (METHOD 13)."""
    e = w.cfg["effort"]
    if e == "low":
        return (f"*A new {w.TGT} translation of {w.name} made from the {w.SRC} text by one local language model "
                f"({w.synth}) in a single draft, checked only by automatic tests (length, numbers, structure). "
                f"It has not been reviewed by any model or person. No published translation was used.*")
    if e == "medium":
        return (f"*A new {w.TGT} translation of {w.name} made from the {w.SRC} text by local language models "
                f"(independent drafts, a synthesis decided from the {w.SRC}, one round of cross-validated fidelity "
                f"review with revision). No published translation was used. Where the reviewing models still "
                f"disagree with the final text, a note in a blockquote follows the passage; QUALITY_REPORT.md has the details.*")
    return (f"*A new {w.TGT} translation of {w.name} made from the {w.SRC} text by local language models "
            f"(independent drafts, a synthesis decided from the {w.SRC}, cross-validated fidelity review with "
            f"revision, and a fidelity-checked fluency pass). No published translation was used. Where the reviewing "
            f"models still disagree with the final text, a note in a blockquote follows the passage; "
            f"QUALITY_REPORT.md has the details.*")

def assemble(w, chunks):
    os.makedirs(w.out, exist_ok=True)
    n_rev = len(w.reviewers)
    header = w.cfg["book_header"] or method_sentence(w)
    book = [f"# {w.cfg['title'] or 'Translation'}", "", header, ""]
    stats, open_flags, soft, missing = collections.Counter(), [], collections.Counter(), []
    cited = {}                                          # edition URN -> ordered {ref: passage} (cts.json)
    for c in chunks:
        k, _ = latest_final(w, c["id"])
        if k is None: missing.append(c["id"]); continue
        text, rec, _, origin = final_state(w, c["id"])
        stats[f"final_round_{k}"] += 1; stats[f"from_{origin}"] += 1
        if rec is None: stats["unreviewed"] += 1
        elif rec["passed"]: stats["passed"] += 1
        else: stats["still_flagged"] += 1; open_flags.append((c, origin, rec))
        for s in (rec or {}).get("mech_soft", []): soft[s] += 1
        if w.has(c["id"], "conform.json"):
            cj = json.loads(w.rd(c["id"], "conform.json"))
            if cj.get("needed"): stats["conform_applied" if cj.get("accepted") else "conform_rejected"] += 1
        if w.has(c["id"], "polish.json"):
            pj = json.loads(w.rd(c["id"], "polish.json"))
            stats["polish_accepted" if pj.get("accepted") else
                  ("polish_no_edits" if pj.get("reason") == "no edits" else "polish_reverted")] += 1
        for r in range(1, w.repair_rounds + 1):
            if w.has(c["id"], f"repair_{r}.json"):
                rj = json.loads(w.rd(c["id"], f"repair_{r}.json"))
                stats[f"repair{r}_" + ("accepted" if rj.get("accepted") else
                                      "no_edits" if rj.get("reason") == "no edits" else "rejected")] += 1
        if w.has(c["id"], "fallback.json"): stats["drafted_by_fallback_model"] += 1
        text = heading_after_marks(w, respell(w, text).strip())   # "## ⟦ref⟧ …": the passage begins at the marker
        if w.marks and not cites_ok(w, c["text"], text):
            fixed = restore_marks(w, c["text"], text)
            if fixed != text: stats["citations_restored"] += 1; text = fixed
            if not cites_ok(w, c["text"], text):
                forced = force_marks(w, c["text"], text)
                if forced != text: stats["citations_forced"] += 1; text = forced
        if w.marks:
            text, nf = drop_foreign_marks(w, c, text)              # a marker that is not the chunk's own is no passage
            stats["citations_foreign"] += nf
        items = [respell(w, p) for p in uncertainty_items(rec, n_rev)]   # quotes follow the book's spellings
        note = f"> *{uncertainty_text(items)}*" if items else ""
        if w.marks:
            stats["headings_to_text"] += add_passages(w, cited, c, text, items)
            text = w.MARK_RE.sub(lambda m: f"**{m.group(1).rstrip('+')}**" if not m.group(1).endswith("+") else "", text)
        else: add_chunk_passage(w, cited, c, text, note)
        book += [text, ""]
        if note: book += [note, ""]; stats["uncertain"] += 1
    write_text(f"{w.out}/{w.cfg['output_name']}", re.sub(r"\n{3,}", "\n\n", "\n".join(book)))
    write_cts_json(w, cited)
    for key, model in w.drafters.items():
        parts = [f"# Draft {key.upper()} ({model}) — unreviewed by-product\n"]
        parts += [w.rd(c["id"], f"draft_{key}.txt") for c in chunks if w.has(c["id"], f"draft_{key}.txt")]
        write_text(f"{w.out}/draft_{key}_{model.split(':')[0]}.md", "\n\n".join(parts))

    open_flags.sort(key=lambda x: -max([i["agree"] for i in open_issues(x[2])] + [0]))
    agree = collections.Counter(i["agree"] for _, _, rec in open_flags for i in open_issues(rec))
    dismissed = sum(1 for c in chunks for i in ((final_state(w, c["id"])[1] or {"issues": []})["issues"]) if i.get("dismissed"))
    # the run's figures for the exporter's quality note (export.quality_part): what QUALITY_REPORT.md says, as numbers
    write_json(f"{w.out}/quality.json", {
        "source_words": sum(c["words"] for c in chunks), "chunks": len(chunks), "translated": len(chunks) - len(missing),
        "reviewed": stats["passed"] + stats["still_flagged"], "passed_review": stats["passed"],
        "open_issues": {str(a): agree.get(a, 0) for a in range(n_rev, 0, -1)}, "dismissed": dismissed,
        "reviewers": n_rev, "effort": w.cfg.get("effort", "high"), "final_sha": final_sha(w, chunks)}, indent=1)
    nj = read_json(f"{w.work}/names.json") if os.path.exists(f"{w.work}/names.json") else None
    names_line = [] if nj is None else [
        f"Name spelling — variant groups: {len(nj['groups'])} · unified: {sum(1 for d in nj['groups'] if d['spelling'])} "
        f"(from the glossary: {sum(1 for d in nj['groups'] if d['how'] == 'glossary')}) · judged different names: "
        f"{sum(1 for d in nj['groups'] if d['how'] == 'not the same name')} · undecided: "
        f"{sum(1 for d in nj['groups'] if not d['spelling'] and d['how'] != 'not the same name')}", ""]
    r = ["# Quality report", "",
         f"Chunks: {len(chunks)} · translated: {len(chunks)-len(missing)} · passed review: {stats['passed']} · "
         f"still flagged: {stats['still_flagged']} · unreviewed: {stats['unreviewed']} · "
         f"marked uncertain in the book: {stats['uncertain']} · citation markers restored at assembly: {stats['citations_restored']} · chunks cited as a range because dropped markers could not be placed: {stats['citations_forced']} · markers removed because they were not the chunk's own: {stats['citations_foreign']} · passages rendered only as headings where the source has none, kept as text: {stats['headings_to_text']}", "",
         f"Single-reviewer issues dismissed by every other reviewer: {dismissed}", "",
         "Final text came from: " + ", ".join(f"round {k}: {stats[f'final_round_{k}']}" for k in range(w.max_rounds + 1)), "",
         f"Terminology conformance — applied: {stats['conform_applied']} · rejected by guards: {stats['conform_rejected']}", "",
         f"Fluency pass — accepted: {stats['polish_accepted']} · reverted (fidelity worse): {stats['polish_reverted']} · "
         f"nothing to change: {stats['polish_no_edits']}", ""] + [
         f"Targeted repair, round {r} — accepted: {stats[f'repair{r}_accepted']} · rejected by cross-review: "
         f"{stats[f'repair{r}_rejected']} · no edit proposed: {stats[f'repair{r}_no_edits']}"
         for r in range(1, w.repair_rounds + 1) if any(stats[f"repair{r}_{x}"] for x in ("accepted", "rejected", "no_edits"))] + ["",
         *names_line, "Review status below is that of the final text (after polish, repair and name spelling, where accepted).", "",
         f"Passed on first review: {sum(1 for c in chunks if review_passed(w, c['id'], 0))}", "",
         "## Advisory terminology (soft glossary terms not rendered as preferred; often legitimate)", ""]
    r += [f"- {n}× {s}" for s, n in soft.most_common()] or ["(none)"]
    r += ["", f"## Passages still flagged ({len(open_flags)})", "",
          "Open issues by reviewer agreement: " + ", ".join(f"{a}/{n_rev}: {agree.get(a, 0)}" for a in range(n_rev, 0, -1)), "",   # every level, zeros included: a count the queue cannot read fails its gate
          f"Open objections to the final text, highest agreement first. A 1/{n_rev} flag still open was not "
          f"rejected by every other reviewer; higher agreement deserves a look first.", ""]
    for c, origin, rec in open_flags:
        r.append(f"### {c['id']} ({origin.replace('_', ' ')}) — {c['source'][-60:]}")
        for i in open_issues(rec):
            r.append(f"- flagged by {i['agree']}/{n_rev} ({', '.join(i['by'])}):")
            r += [f"  {l}" for l in i["lines"]]
        r += [f"- AUTOMATIC | {h}" for h in rec["mech_hard"]]
        r.append("")
    var = spelling_variants("\n".join(book))
    r += ["", f"## Possible name-spelling variants ({len(var)})", "",
          "Capitalized words that differ only in diacritics, apostrophes, hyphens or a leading article, after the "
          "names stage. Groups the models judged to be different names, or could not decide, are left as they are.", ""]
    r += ["- " + " · ".join(f"{x} ({n})" for x, n in v) for v in var[:200]]
    if missing: r += ["", "## Not yet translated", "", ", ".join(missing)]
    write_text(f"{w.out}/QUALITY_REPORT.md", "\n".join(r))
    w.log(f"assembled: {dict(stats)}; missing {len(missing)}")
    return stats

LANG3 = {"ar": "ara", "fa": "per", "la": "lat", "grc": "grc", "en": "eng", "fr": "fre", "de": "ger", "es": "spa", "he": "heb", "it": "ita"}
NAMESPACES = {"ar": "arabicLit", "grc": "greekLit", "la": "latinLit", "fa": "persianLit", "he": "hebrewLit"}

def slug(text):
    """ASCII letters and digits of a name, lower-cased, for a CTS identifier ("Ibn Khaldūn" → "ibnkhaldun")."""
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower())

def cts_ids(w):
    """URNs of the CTS edition the exporter builds for a work whose source has no citation scheme of its
    own (a web text read by the wikisource adapter): namespace from the language, textgroup from the
    author, work from the output name, edition `kit-<lang>1`; `cts` in work.json overrides any part."""
    c = w.cfg; lang = c["source_lang"]
    ids = {"namespace": NAMESPACES.get(lang, f"{lang}Lit"), "textgroup": slug(c["author"]) or "anonymous",
           "work": slug(re.sub(r"_en$", "", os.path.splitext(c["output_name"])[0])) or "work", "lang": LANG3.get(lang, lang)}
    ids["edition"] = f"kit-{ids['lang']}1"
    ids.update(c.get("cts") or {})
    ids["work_urn"] = f"urn:cts:{ids['namespace']}:{ids['textgroup']}.{ids['work']}"
    ids["edition_urn"] = f"{ids['work_urn']}.{ids['edition']}"
    return ids

def chunk_ref(cid):
    """Reference of a chunk in the kit's own scheme: chapter = the adapter's unit, section = the chunk
    ("U000.003" → "1.4"); both count from 1."""
    m = re.match(r"U(\d+)\.(\d+)$", cid)
    if not m: raise ValueError(f"chunk id {cid!r} is not U<unit>.<chunk>")
    return f"{int(m.group(1)) + 1}.{int(m.group(2)) + 1}"

def add_chunk_passage(w, cited, c, text, note):
    """A work without citation markers is cited chunk by chunk (chunk_ref): the exporter builds the
    source edition in the same scheme, so source and translation align section by section."""
    ids = cts_ids(w)
    book = cited.setdefault(ids["edition_urn"], {})
    ref = chunk_ref(c["id"])
    book[ref] = {"ref": ref, "text": text, "kind": "p", "notes": [re.sub(r"^>\s*", "", note, flags=re.M).strip()] if note else []}

def source_heads(w, c):
    """{reference: heading markers under it in the chunk's source text} (a "+" continuation counts to its reference)."""
    hm = w.MARK_RE.fullmatch(w.cfg["heading_marker"] or ""); hm = hm.group(1) if hm else None
    out, cur = {}, None
    for ref in w.MARK_RE.split(c["text"])[1::2]:
        if ref == hm:
            if cur is not None: out[cur] += 1
        else: cur = ref.rstrip("+"); out.setdefault(cur, 0)
    return out

def headings_to_text(w, c, refs, bodies):
    """A passage rendered as nothing but "## " heading lines, where its source passage has no
    heading marker, is text a model set as a heading: the markers go and the lines stay. Greek
    low pass, 247 works: 1,144 such passages in 41 works, nearly all prose: a chapter whose
    bracketed title opens its paragraph ("## [4. On …]. Someone used …"), a lexicon's one-line
    entries, every line of a papyrus fragment or of a quoted speech in an epic. Exported as they
    stand they empty a line-level passage (the export refuses the file) or make a whole section a
    `head`. A heading line standing before other text (522 passages, 396 of them rendering a short
    Greek paragraph set off by a blank line: an epigram's lemma, a chapter title) stays, as does a
    heading-only passage whose source has heading markers (a table chapter). Returns (bodies, n)."""
    heads = source_heads(w, c); n = 0; out = []
    for ref, body in zip(refs, bodies):
        lines = [l.strip() for l in body.split("\n") if l.strip()]
        if lines and all(l.startswith("## ") for l in lines) and not heads.get(ref.rstrip("+")):
            body = "\n".join(re.sub(r"^##\s+", "", l) for l in lines); n += 1
        out.append(body)
    return out, n

def add_passages(w, cited, c, text, note):
    """Split a chunk's final text at its citation markers into passages of the edition it came
    from (chunk source = edition URN + ":" + range). Text before the first marker (a heading)
    goes with the first passage; a passage that is only heading lines where the source has no heading
    is text (headings_to_text, first); then a heading line right before a marker goes with that marker's
    passage (shift_trailing_heading); a "ref+" continuation is appended to its passage; the chunk's
    uncertainty (`note`: its items, or a worded note) is placed by place_uncertainty. Returns the number
    of passages headings_to_text changed."""
    urn = c["source"].rsplit(":", 1)[0]
    book = cited.setdefault(urn, {})
    kinds = {r: k for r, k in c.get("refs", [])}
    parts = w.MARK_RE.split(text)                       # [lead, ref1, text1, ref2, text2, ...]
    lead, last, keys = parts[0].strip(), None, []
    bodies, n_text = headings_to_text(w, c, parts[1::2], [b.strip() for b in parts[2::2]])   # before the shift: a wrongly marked last line is not a heading to move
    bodies = shift_trailing_heading(bodies, lambda l: l.startswith("## "))
    for ref, body in zip(parts[1::2], bodies):
        body = body.strip()
        if lead: body, lead = (lead + "\n\n" + body).strip(), ""
        key = ref.rstrip("+")
        if key in book: book[key]["text"] = (book[key]["text"] + "\n\n" + body).strip()
        else: book[key] = {"ref": key, "text": body, "kind": kinds.get(key, "p"), "notes": []}
        last = key
        if key not in keys: keys.append(key)
    if lead and last is None and book:                  # a chunk without markers continues the previous passage
        last = next(reversed(book)); book[last]["text"] = (book[last]["text"] + "\n\n" + lead).strip(); keys.append(last)
    for key, worded in place_uncertainty(note, [(k, book[k]["text"]) for k in keys]): book[key]["notes"].append(worded)
    return n_text

SYS_TITLE = """You name a work and its author in {TGT} for the title page and cover of a translation. You receive the author's name and the work's title as the library catalogue gives them, often in Latin or in the source language, and the opening of the text with its translation. Answer with one JSON object and nothing else: {{"author": "...", "title": "..."}}. Give the author's name in the form {TGT} scholarship uses (an epithet of origin becomes "of ..."; no honorifics, dates or descriptions) and the work's title as it is known in {TGT} where a customary title exists, otherwise a plain rendering of the catalogue title. Keep a parenthesis of the catalogue title that distinguishes the work (an epitome, a fragment, a book number). Add nothing the catalogue does not say."""


SYS_TITLE_PICK = """Two renderings of a work's title (or of its author's name) in {TGT} are given, with the library catalogue's form and the opening of the text. Answer with the number of the rendering that is correct and customary in {TGT} scholarship, spelled correctly, and nothing else: 1 or 2."""


def stage_title(w, chunks):
    """English names for the front matter and cover (titles.json): for each source edition, the author
    and title as the clone's own metadata gives them (sources.cts_names, Latin for most of First1K)
    rendered into the target language, shown the opening of the text with its final translation. A
    name on a cover must be spelled right, and one model alone misspells ("Strategems"): the synthesis
    model and a second model each render the names, a name both give (case and spacing aside) stands,
    and where they differ a third model picks one of the two (SYS_TITLE_PICK); a name that wins no such
    majority is not written, and the edition keeps the catalogue's (the viewer then shows those). An
    answer is read only when it is one JSON object whose two strings are non-empty, on one line, under
    160 characters and free of the source script. Cached by the inputs' hash: a rerun asks again only
    when the names, the opening or the models changed. The exporter writes the names into the
    translation's TEI header (`title` and `author` with xml:lang="eng") beside the catalogue's."""
    src = w.cfg.get("source") or {}
    if src.get("adapter") != "cts" or not src.get("urns"): return
    done = [c for c in chunks if latest_final(w, c["id"])[0] is not None]
    if not done: return
    f = f"{w.dir}/titles.json"
    out = read_json(f) if os.path.exists(f) else {}
    w.stage = "title"
    for urn in src["urns"]:
        author, title = sources.cts_names(src["repo"], urn)
        author, title = author or w.cfg.get("author", ""), title or w.cfg.get("title", "")
        cs = [c for c in done if c["source"] == urn or c["source"].startswith(urn + ":")]
        if not cs or not (author or title): continue
        grc = re.sub(r"\s+", " ", w.MARK_RE.sub(" ", cs[0]["text"]) if w.MARK_RE else cs[0]["text"]).strip()[:500]
        eng = re.sub(r"\s+", " ", final_state(w, cs[0]["id"])[0]).strip()[:500]
        models = title_models(w)
        key = _sha_text(f"{author}|{title}|{grc}|{eng}|{'|'.join(models)}")
        if out.get(urn, {}).get("sha") == key: continue
        prompt = (f"Catalogue author: {author or '(none)'}\nCatalogue title: {title or '(none)'}\n\n"
                  f"Opening of the {w.SRC} text:\n{grc}\n\nIts {w.TGT} translation:\n{eng}\n\nJSON:")
        votes = [parse_names(w, ollama(w, m, SYS_TITLE.format(TGT=w.TGT), prompt)) for m in models[:2]]
        picks = {}
        for i, what in enumerate(("author", "title")):
            cands = [v[i] for v in votes if v[i]]
            same = lambda a, b: " ".join(a.split()).casefold() == " ".join(b.split()).casefold()
            if len(cands) == 2 and same(*cands): picks[what] = cands[0]
            elif len(cands) == 2 and len(models) > 2:
                q = (f"Catalogue {what}: {(author if what == 'author' else title) or '(none)'}\n\n1. {cands[0]}\n2. {cands[1]}\n\n"
                     f"Opening of the {w.SRC} text:\n{grc}\n\nIts {w.TGT} translation:\n{eng}\n\nAnswer 1 or 2:")
                a = ollama(w, models[2], SYS_TITLE_PICK.format(TGT=w.TGT), q)
                m = re.search(r"\b([12])\b", a or "")
                picks[what] = cands[int(m.group(1)) - 1] if m else ""
            elif len(cands) == 1 and len(models) == 1: picks[what] = cands[0]     # one model only (a work with no other): its word stands
            else: picks[what] = ""                                                # no majority: the catalogue's name stays
        out[urn] = {"author_en": picks["author"], "title_en": picks["title"], "from": {"author": author, "title": title},
                    "models": models, "votes": [{"author": v[0], "title": v[1]} for v in votes], "sha": key}
        w.log(f"title {urn.split(':')[-1]}: {author!r} / {title!r} -> {picks['author']!r} / {picks['title']!r} (votes {[v[1] for v in votes]})")
    write_json(f, out, indent=1)


def title_models(w):
    """The models that name a work: the synthesis model first, then the other drafters the work knows
    (at effort low the fallback drafters, so a vote is possible even where one model translates)."""
    others = [m for m in dict.fromkeys(list(w.all_drafters.values()) + list(w.drafters.values())) if m != w.synth]
    return [w.synth] + others[:2]


def parse_names(w, ans):
    """(author, title) from the model's answer: the first JSON object with string values, each
    stripped, kept only when non-empty, one line, under 160 characters and without a letter of the
    source script; an unreadable answer or a failing value is empty."""
    m = re.search(r"\{.*?\}", ans or "", re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except ValueError:
        d = {}
    def ok(v):
        v = re.sub(r"\s+", " ", v).strip() if isinstance(v, str) else ""
        return v if v and len(v) < 160 and not w.lang.script.search(v) else ""
    return ok(d.get("author")), ok(d.get("title"))


def write_cts_json(w, cited):
    """out/<stem>.cts.json: one entry per edition with its passages; the edition's own author and title
    (sources.cts_names, else the work's) and the English names the title stage made (titles.json)."""
    src = w.cfg.get("source") or {}
    titles = read_json(f"{w.dir}/titles.json") if os.path.exists(f"{w.dir}/titles.json") else {}
    out = []
    for urn, book in cited.items():
        author, title = sources.cts_names(src["repo"], urn) if src.get("adapter") == "cts" and src.get("repo") else ("", "")
        en = titles.get(urn, {})
        out.append({"edition_urn": urn, "work_urn": urn.rsplit(".", 1)[0], "title": title or w.cfg["title"], "author": author or w.cfg["author"],
                    "title_en": en.get("title_en", ""), "author_en": en.get("author_en", ""),
                    "effort": w.cfg["effort"], "source_lang": w.cfg["source_lang"], "source_lang_name": w.cfg["source_lang_name"],
                    "scheme": "cts" if w.marks else "chunks", "passages": list(book.values())})
    stem = os.path.splitext(w.cfg["output_name"])[0]
    os.makedirs(w.out, exist_ok=True)
    write_json(f"{w.out}/{stem}.cts.json", out, indent=1)
    w.log(f"cts.json: {sum(len(e['passages']) for e in out)} passages in {len(out)} edition(s)")

NAME_TOKEN = re.compile(r"(?<![\w'’ʿʾ-])(al-)?([A-ZÀ-ÞʿʾĀĪŪḤṢḌṬẒ](?:[\w-]|[ʿʾ](?=\w)|['’](?!s\b)(?=\w))*)")

def name_tokens(text):
    """(match, spelling) for every capitalized token of 3+ characters; a leading "al-" is
    separated, a possessive 's and a trailing hyphen are not part of the token."""
    for m in NAME_TOKEN.finditer(text):
        base = m.group(2).rstrip("-")
        if len(base) >= 3 and re.search(r"[^\W\d_]", base): yield m, base

def variant_key(spelling):
    """Spellings with the same key differ only in diacritics, ʿ/ʾ, apostrophes, hyphens or case."""
    return G.fold(spelling).replace("-", "")

def spelling_variants(text):
    """Groups of spellings with the same key: [[(spelling, count), ...], ...], largest first."""
    groups = collections.defaultdict(collections.Counter)
    for m, base in name_tokens(text): groups[variant_key(base)][base] += 1
    out = [v.most_common() for v in groups.values() if len(v) > 1]
    return sorted(out, key=lambda v: -sum(n for _, n in v))

def respell(w, text):
    """Apply the names stage's spelling map to a text: whole tokens only, article kept."""
    if not w.names: return text
    def sub(m):
        base = m.group(2); core = base.rstrip("-")
        new = w.names.get(core)
        return m.group(0) if new is None else (m.group(1) or "") + new + base[len(core):]
    return NAME_TOKEN.sub(sub, text)

# ====================================================================== evaluation
SYS_JUDGE = """You are judging two English translations (A and B) of the same classical source passage. Decide which is the better translation: first by fidelity (nothing omitted, nothing added, meaning correct), then by clarity of the English. Answer with exactly one word: A, B, or TIE."""

def sign_test(wins, losses):
    """Two-sided exact sign test (ties excluded): probability of a split at least this
    lopsided if the two texts were equally good."""
    import math
    n = wins + losses
    if not n: return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(wins, losses) + 1)) / 2 ** n)

def _sha_text(s):
    import hashlib
    return hashlib.sha256(s.encode()).hexdigest()[:16]

def final_sha(w, chunks):
    """One digest of the final texts of `chunks`, in order (empty when none has one). assemble writes it
    into out/quality.json and retest into out/retest.json, so the exporter and the queue's gate use a
    reading only while it is of the texts the book holds: a repair after the reading makes it stale."""
    texts = [final_state(w, c["id"])[0] for c in chunks if latest_final(w, c["id"])[0] is not None]
    return _sha_text("\n\x00".join(texts)) if texts else ""

def judge_pair(w, model, src, x, y):
    """Blind, order-swapped comparison: +1 if x wins in both orders, -1 if y does, else 0."""
    def ask(a, b):
        r = ollama(w, model, SYS_JUDGE.replace("classical source", w.SRC) + w.ignore_marks(),
                   f"SOURCE ({w.SRC}):\n{src}\n\nTRANSLATION A:\n{a}\n\nTRANSLATION B:\n{b}\n\nAnswer A, B, or TIE.")
        m = re.search(r"\b(A|B|TIE)\b", r.upper())
        return m.group(1) if m else "TIE"
    r1, r2 = ask(x, y), ask(y, x)
    if r1 == "A" and r2 == "B": return 1
    if r1 == "B" and r2 == "A": return -1
    return 0

def cts_passages(d):
    """ref -> English passage text from a work directory's out/<name>.cts.json (continuations "ref+" are
    already merged there); {} when the work has not been assembled."""
    out = {}
    for f in sorted(os.listdir(f"{d}/out")) if os.path.isdir(f"{d}/out") else []:
        if f.endswith(".cts.json"):
            for e in read_json(f"{d}/out/{f}"):
                for p in e["passages"]: out.setdefault(p["ref"], p["text"])
    return out

def ref_pairs(w, chunks, other):
    """Comparison units for two works chunked differently (a chunk-size trial): the cited passages of
    `chunks`, grouped in citation order into blocks of about chunk.target_words source words: a block
    closes when full, at a chapter boundary (the citation without its last component) once it holds
    half the target, and always at a book boundary (two components up), the same blocks for both
    works. Each item carries the Greek, this work's English (x) and the other's (y) for that block;
    blocks either work lacks are skipped. Ids are R<first ref>, so judgments cache under work/R…/."""
    mine, theirs = cts_passages(w.dir), cts_passages(other)
    greek = {}
    for u in read_json(f"{w.dir}/src/units.json"):
        for kind, t, *rest in u["blocks"]:
            if rest and rest[0]: greek.setdefault(rest[0], t)
    refs, seen = [], set()
    for c in chunks:
        for ref, kind in c.get("refs", []):
            r = ref.rstrip("+")
            if r not in seen and r in greek: seen.add(r); refs.append(r)
    T, out, cur = w.cfg["chunk"]["target_words"], [], []
    def close():
        if not cur: return
        x = [mine.get(r) for r in cur]; y = [theirs.get(r) for r in cur]
        if all(x) and all(y):
            out.append({"id": f"R{cur[0]}", "text": "\n\n".join(greek[r] for r in cur), "words": sum(w.lang.count(greek[r]) for r in cur),
                        "x": "\n\n".join(x), "y": "\n\n".join(y), "refs": list(cur)})
        cur.clear()
    up = lambda r, n: ".".join(r.split(".")[:-n]) if r.count(".") >= n else ""
    for r in refs:
        have = sum(w.lang.count(greek[q]) for q in cur)
        if cur and (have + w.lang.count(greek[r]) > T                                   # full
                    or (up(r, 1) != up(cur[0], 1) and have >= T / 2)                    # new chapter, unless the block is still small
                    or (up(r, 2) != up(cur[0], 2) and up(r, 2))):                       # never across a book
            close()
        cur.append(r)
    close()
    return out

def raw_review(w, cid, origin):
    """The merged review of the chunk's text of `origin` as the reviewers wrote it, before verification
    upgraded or dismissed single-reviewer issues: the record final_state's `rec` was made from."""
    if origin.startswith("repair_"): return json.loads(w.rd(cid, f"{origin}.json"))["review"]
    if origin == "polish": return json.loads(w.rd(cid, "polish.json"))["review"]
    k = origin.split("_")[-1]
    return json.loads(w.rd(cid, f"review_{k}.json")) if w.has(cid, f"review_{k}.json") else None

def retest(w, chunks):
    """The independent reading of the final text, the last stage of every reviewed run (`all`) and the
    figures the exported quality record leads with. Every reviewer reads the final text of `chunks` once
    more (work/<cid>/retest_<key>.txt, cached by the text's hash), the lines are merged as a review round
    is, its single-reviewer issues are verified by the other reviewers as the first reading's were
    (verify_singles, verify_retest.json), and the agreed issues (2+ reviewers) of this second reading are
    matched by place (same_place) against those of the record the final text carries (final_state: the
    verified record at which the repair loop stopped).

    Why a separate reading: the repair loop re-reads a passage until a reading finds nothing agreed
    left, so the record it stops at is the most favourable of several readings of a noisy measure and
    understates the rate. Measured on four finished high runs (2026-12-01, 351 chunks, 91,157 source
    words): the loop stopped at 9 open all-reviewer and 65 majority issues with 294 chunks passed; the
    independent reading of the same texts found 50 and 256, 4 and 49 of them at the places the loop had
    left open, and passed 200. Chunks the loop passed at their first review passed the second reading
    65-80% of the time, chunks it passed after eight repair rounds about a quarter of the time. The
    reading never changes the work's state; it writes out/retest.json (with final_sha, so a later repair
    makes it stale) and out/RETEST.md."""
    if not w.reviewers: w.log("retest: no reviewers at this effort level"); return None
    done = [c for c in chunks if latest_final(w, c["id"])[0] is not None]
    w.log(f"### RETEST start: {len(done)} chunks")
    firsts = {}
    for c in done:
        text, rec, rel, origin = final_state(w, c["id"])
        if rec is None: continue
        sha = _sha_text(text)
        if not w.has(c["id"], "retest_final.txt") or _sha_text(w.rd(c["id"], "retest_final.txt")) != sha:
            w.wr(c["id"], "retest_final.txt", text)
            for f in [f"retest_{key}.txt" for key in w.reviewers] + [f"verify_retest_{key}.txt" for key in w.reviewers] + ["verify_retest.json"]:
                p = w.path(c["id"], f)
                if os.path.exists(p): os.remove(p)
        firsts[c["id"]] = (c, text, rec, rel)
    todo_all = [c for c, *_ in firsts.values()]
    for key, model in w.reviewers.items():
        todo = [c for c in todo_all if not w.has(c["id"], f"retest_{key}.txt")]
        review_set(w, key, model, todo, "retest_final.txt", f"retest_{key}.txt", f"retest_{key}", "review retest")
    n_rev = len(w.reviewers); words = 0
    seconds, vtodo = {}, []                                    # the second reading, its single-reviewer issues verified as the first's were
    for cid, (c, text, rec, rel) in firsts.items():
        if not all(w.has(cid, f"retest_{key}.txt") for key in w.reviewers): continue
        seconds[cid] = merge_review_files(w, c, [w.rd(cid, f"retest_{key}.txt") for key in w.reviewers], text, rel)
        singles = single_issues(seconds[cid])
        if singles and not w.has(cid, "verify_retest.json"): vtodo.append((c, text, "retest", singles))
    verify_singles(w, vtodo)
    tot = collections.Counter()
    for cid, (c, text, rec, rel) in firsts.items():
        if cid not in seconds: continue
        second = apply_verify(w, cid, seconds[cid], "retest")
        words += c["words"]
        A = [i for i in open_issues(rec) if i["agree"] >= 2]; B = [i for i in open_issues(second) if i["agree"] >= 2]
        matched = [a for a in A if any(same_place(w, a, b) for b in B)]
        tot["chunks"] += 1; tot["agreed_first"] += len(A); tot["agreed_second"] += len(B); tot["agreed_matched"] += len(matched)
        tot["all_first"] += sum(i["agree"] == n_rev for i in A); tot["all_second"] += sum(i["agree"] == n_rev for i in B)
        tot["all_matched"] += sum(1 for a in A if a["agree"] == n_rev and any(same_place(w, a, b) and b["agree"] == n_rev for b in B))
        tot["passed_first"] += not A and not rec["mech_hard"]; tot["passed_second"] += not B and not second["mech_hard"]
    per = lambda n: round(n / words * 1000, 3) if words else None
    res = {"chunks": tot["chunks"], "source_words": words, "reviewers": n_rev, "final_sha": final_sha(w, chunks),
           "agreed": {"first": tot["agreed_first"], "second": tot["agreed_second"], "matched": tot["agreed_matched"],
                      "jaccard": round(tot["agreed_matched"] / max(1, tot["agreed_first"] + tot["agreed_second"] - tot["agreed_matched"]), 3)},
           "all_reviewers": {"first": tot["all_first"], "second": tot["all_second"], "matched": tot["all_matched"],
                             "rate_first": per(tot["all_first"]), "rate_second": per(tot["all_second"])},
           "passed": {"first": tot["passed_first"], "second": tot["passed_second"]}}
    os.makedirs(w.out, exist_ok=True)
    write_json(f"{w.out}/retest.json", res, indent=1)
    a, r = res["agreed"], res["all_reviewers"]
    lines = ["# Independent reading of the final text (review test-retest)", "", f"{res['chunks']} chunks, {words:,} source words; the final text reviewed a second time by the same {n_rev} reviewers.", "",
             f"- agreed issues (2+ reviewers): first review {a['first']}, second {a['second']}, raised in both at the same place {a['matched']} (Jaccard {a['jaccard']})",
             f"- open all-reviewer issues: first {r['first']}, second {r['second']}, in both {r['matched']}; per 1,000 source words {r['rate_first']} vs {r['rate_second']}",
             f"- chunks the review passes: first {res['passed']['first']}, second {res['passed']['second']}", "",
             "The second reading is the figure that counts: the repair loop re-reads a passage until a reading finds nothing left, so the "
             "record it stops at (the first figures) is the most favourable of several readings. An agreed issue raised in only one of two "
             "readings is not a stable defect of the text; the share raised in both is the reliability of the counts."]
    write_text(f"{w.out}/RETEST.md", "\n".join(lines) + "\n")
    w.log("RETEST " + json.dumps(res))
    return res

def evaluate(w, chunks, against=None, align="chunk"):
    """Quality numbers for `chunks`: review outcome + blind pairwise wins of the final text
    over each draft (or over another work directory's final text with --against)."""
    w.log(f"### EVAL start: {len(chunks)} chunks" + (f" against {against}" if against else ""))
    other = os.path.abspath(against) if against else None
    ow = Work(other) if other and os.path.exists(f"{other}/work.json") else None
    def other_text(cid):                               # a kit work, or any pipeline's work/<cid>/ layout
        if ow: return final_text(ow, cid) if latest_final(ow, cid)[0] is not None else None
        for name in ("polished.txt", "final_2.txt", "final_1.txt", "final_0.txt"):
            p = f"{other}/work/{cid}/{name}"
            pj = f"{other}/work/{cid}/polish.json"
            if os.path.exists(p) and os.path.getsize(p) and (name != "polished.txt" or
               (os.path.exists(pj) and read_json(pj).get("accepted"))):
                return read_text(p)
        return None
    rivals = {"other": None} if other else {k: f"draft_{k}.txt" for k in w.drafters}
    res = {"chunks": len(chunks), "pairwise": {}, "review": {}}
    done = [c for c in chunks if latest_final(w, c["id"])[0] is not None]
    if align == "ref":                                 # works chunked differently: compare citation blocks (METHOD 10)
        if not other: raise SystemExit("--align ref needs --against")
        pairs = ref_pairs(w, chunks, other)
        res["align"] = {"by": "ref", "blocks": len(pairs), "words": sum(p["words"] for p in pairs)}
        w.log(f"aligned by citation: {len(pairs)} blocks of about {w.cfg['chunk']['target_words']} words from {len(chunks)} chunks")
    else: pairs = done
    mine_text = (lambda c: c["x"]) if align == "ref" else (lambda c: final_text(w, c["id"]))
    for rival, fname in rivals.items():
        tally = collections.Counter()
        for key, model in w.judges.items():
            cache = f"judge_{'other_' + os.path.basename(os.path.abspath(against)) if other else rival}_{key}.json"
            def rival_text(c): return c["y"] if align == "ref" else other_text(c["id"]) if other else (w.rd(c["id"], fname) if w.has(c["id"], fname) else None)
            def pair_sha(c): return _sha_text(mine_text(c) + "\0" + rival_text(c))
            def stale(c):                              # judgments are cached with the texts they judged
                if not w.has(c["id"], cache): return True
                j = json.loads(w.rd(c["id"], cache))
                return j.get("sha") != pair_sha(c)
            todo = [c for c in pairs if rival_text(c) and stale(c)]
            if todo: w.log(f"== eval judge {key} ({model}) final vs {rival}: {len(todo)} pairs")
            def one(c):
                x, y = mine_text(c), rival_text(c)
                score = 0 if x.strip() == y.strip() else judge_pair(w, model, c["text"], x, y)
                w.wr(c["id"], cache, json.dumps({"score": score, "sha": pair_sha(c)}))
                return c["id"]
            if todo: pool(w, one, todo, Progress(w, f"eval_{rival}_{key}", len(todo)))
            for c in pairs:
                if w.has(c["id"], cache):
                    tally[{1: "win", 0: "tie", -1: "loss"}[json.loads(w.rd(c["id"], cache))["score"]]] += 1
            unload(model)
        res["pairwise"][rival if not other else f"vs {against}"] = dict(tally)
        # consensus per chunk: the sum of the judges' order-consistent verdicts decides, so a
        # chunk where judges disagree (one win, one loss) is a tie rather than a loss
        cons = collections.Counter()
        for c in pairs:
            sc = []
            for key in w.judges:
                f = f"judge_{'other_' + os.path.basename(os.path.abspath(against)) if other else rival}_{key}.json"
                if w.has(c["id"], f): sc.append(json.loads(w.rd(c["id"], f))["score"])
            if len(sc) == len(w.judges):
                cons["win" if sum(sc) > 0 else "loss" if sum(sc) < 0 else "tie"] += 1
        res.setdefault("consensus", {})[rival if not other else f"vs {against}"] = dict(cons)
    st = collections.Counter(); agree = collections.Counter()
    for c in done:
        rec = final_state(w, c["id"])[1]
        if rec is None: st["unreviewed"] += 1; continue
        st["passed" if rec["passed"] else "flagged"] += 1
        st["first_review_pass"] += review_passed(w, c["id"], 0)
        st["mech_hard"] += bool(rec["mech_hard"])
        for i in open_issues(rec): agree[i["agree"]] += 1
        st["dismissed_issues"] += len(rec["issues"]) - len(open_issues(rec))
    res["review"] = {**st, "open_issues_by_agreement": dict(sorted(agree.items(), reverse=True))}
    for rv, t in res.get("consensus", {}).items(): res.setdefault("sign_test_p", {})[rv] = round(sign_test(t.get("win", 0), t.get("loss", 0)), 4)
    os.makedirs(w.out, exist_ok=True)
    write_json(f"{w.out}/eval.json", res, indent=1)          # read by the exporter's quality note (export.quality_part)
    lines = ["# Evaluation", "", f"Sample: {len(done)} chunks evaluated of {len(chunks)}." +
             (f" Pairwise comparison on {len(pairs)} citation blocks of about {w.cfg['chunk']['target_words']} words "
              f"({res['align']['words']} source words), the same blocks in both works (--align ref)." if align == "ref" else ""), "",
             "## Review outcome", ""] + [f"- {k}: {v}" for k, v in res["review"].items()] + \
            ["", "## Blind pairwise judging (final text vs rival; all reviewer models, both orders)", "",
             "A win/loss counts only when a judge picks the same text in both orders.", ""]
    for rv, t in res["pairwise"].items():
        n = sum(t.values()) or 1
        lines.append(f"- vs {rv}: win {t.get('win',0)} · tie {t.get('tie',0)} · loss {t.get('loss',0)} "
                     f"(win rate {t.get('win',0)/n:.0%}, loss rate {t.get('loss',0)/n:.0%})")
    lines += ["", "## Per-chunk consensus (sum of all judges' verdicts per chunk)", "",
              "A chunk counts as a win or loss only by the balance of judges; disagreement is a tie.", ""]
    for rv, t in res.get("consensus", {}).items():
        n = sum(t.values()) or 1
        p = sign_test(t.get("win", 0), t.get("loss", 0))
        lines.append(f"- vs {rv}: win {t.get('win',0)} · tie {t.get('tie',0)} · loss {t.get('loss',0)} "
                     f"(win rate {t.get('win',0)/n:.0%}, loss rate {t.get('loss',0)/n:.0%}; "
                     f"sign test p = {p:.3f}{' — not significant' if p >= 0.05 else ''})")
    lines += ["", "p is the chance of a split at least this lopsided if both texts were equally good "
              "(two-sided exact sign test, ties excluded). Below 0.05 the difference is unlikely to be noise; "
              "otherwise the sample cannot tell the two apart — use a larger --sample."]
    write_text(f"{w.out}/EVAL.md", "\n".join(lines) + "\n")
    w.log("EVAL " + json.dumps(res))
    return res

def status(w, chunks):
    names = [f"draft_{k}.txt" for k in w.drafters] + ["final_0.txt", "review_0.json"] + \
            [n for k in range(1, w.max_rounds + 1) for n in (f"final_{k}.txt", f"review_{k}.json")] + \
            ["fluency_list.txt", "polish.json"] + [f"repair_{r}.json" for r in range(1, w.repair_rounds + 1)]
    print(f"effort {w.cfg['effort']}: drafters {list(w.drafters)}, reviewers {list(w.reviewers)}, review rounds {w.max_rounds}, "
          f"polish {'on' if w.cfg['polish'] else 'off'}, repair rounds {w.repair_rounds}, names {'on' if w.cfg['names'] else 'off'}")
    for n in names: print(f"{n:17s} {sum(w.has(c['id'], n) for c in chunks)}/{len(chunks)}")
    print(f"{'names.json':17s} {'yes (' + str(len(w.names)) + ' spellings)' if os.path.exists(f'{w.work}/names.json') else 'no'}")
    if os.path.exists(f"{w.dir}/STATUS.txt"): print(read_text(f"{w.dir}/STATUS.txt").strip())
    eta = RunEta(w, chunks, {"run", "polish", "repair"})
    print(f"planned stages left for `all`: {sum(1 for s in eta.steps if s['n'])}, about {hms(eta.remaining())} "
          f"(~{time.strftime('%H:%M', time.localtime(time.time() + eta.remaining()))}; the running stage is counted whole)")
    rows = call_summary(w)
    if rows:
        tot = sum(r["gpu_h"] for r in rows)
        print(f"\nmodel calls (work/calls.jsonl): {sum(r['calls'] for r in rows)} calls, {tot:.1f} call-hours "
              f"(summed over concurrent calls) in {wall_hours(w):.1f} h wall-clock")
        print(f"{'stage':16} {'model':22} {'calls':>6} {'gen tok/call':>12} {'tok/s':>6} {'hours':>6} {'share':>6} {'cut off':>7}")
        for r in rows[:25]:
            print(f"{r['stage'][:16]:16} {r['model'][:22]:22} {r['calls']:6d} {r['gen_per_call']:12.0f} {r['tok_s']:6.0f} {r['gpu_h']:6.2f} {r['gpu_h']/tot:6.0%} {r['stop_length']:7d}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "queue":        # the Greek batch queue (runqueue.py, GREEK_PLAN 4.11)
        import runqueue as Q; sys.exit(Q.main(sys.argv[2:]))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["chunk", "glossary", "run", "polish", "repair", "names", "title", "all", "assemble", "status", "prompts", "eval", "retest", "export", "retire"])
    ap.add_argument("--work", required=True, help="work directory containing work.json")
    ap.add_argument("--limit", type=int, default=None, help="first N chunks only")
    ap.add_argument("--sample", type=int, default=None, help="N blocks of 4 consecutive chunks spread over the work (pilots, eval)")
    ap.add_argument("--against", default=None, help="eval: compare final texts with another work directory's")
    ap.add_argument("--align", choices=["chunk", "ref"], default="chunk",
                    help="eval --against: compare chunk by chunk (same chunking) or by citation blocks (works chunked differently)")
    ap.add_argument("--into", default=None, help="export: the clone to write the TEI translation into")
    ap.add_argument("--label", default="kit-eng1", help="export: edition label of the translation")
    ap.add_argument("--dry-run", action="store_true", help="export: write only the copies under <work>/export/")
    ap.add_argument("--allow-partial", action="store_true", help="export: allow Greek passages without English")
    ap.add_argument("--stage", choices=RETIRABLE, default=None, help="retire: the stage to set the work back to; the next run redoes it and the stages after it")
    a = ap.parse_args()
    w = Work(a.work)
    if a.cmd in ("glossary", "run", "polish", "repair", "names", "title", "all", "eval", "retest"): write_manifest(w, a.cmd)
    if a.cmd == "chunk": build_chunks(w); return
    if a.cmd == "retire":
        if not a.stage: raise SystemExit("retire needs --stage " + "|".join(RETIRABLE))
        retire_stage(w, a.stage); return
    if a.cmd == "export":
        if not a.into: raise SystemExit("export needs --into <clone>")
        import export as EX
        EX.export(w.dir, a.into, a.label, a.dry_run, a.allow_partial); return
    if a.cmd == "glossary": build_glossary(w); return
    if a.cmd == "prompts":
        for n in ("SYS_DRAFT", "SYS_SYNTH", "SYS_REVIEW", "SYS_REVISE", "SYS_FLUENCY", "SYS_FLUENCY_FIX",
                  "SYS_REPAIR", "SYS_VERIFY", "SYS_SENSE", "SYS_NAMES"):
            print(f"===== {n}\n{getattr(w, n)}\n")
        print(f"===== SYS_JUDGE\n{SYS_JUDGE}\n")
        return
    chunks = w.chunks(a.limit, a.sample)
    cmds = {"all": {"run", "polish", "repair", "names", "retest"}}.get(a.cmd, {a.cmd})
    if a.cmd in ("run", "polish", "repair", "names", "retest", "all", "eval"):
        w.eta = RunEta(w, chunks, cmds, a.against)
        w.log(f"planned: {sum(1 for s in w.eta.steps if s['n'])} stages, {w.eta.text()}")
    if a.cmd in ("run", "all"): run(w, chunks)
    if a.cmd in ("polish", "all"): polish(w, chunks)
    if a.cmd in ("repair", "all"): repair(w, chunks)
    if a.cmd in ("names", "all"): stage_names(w, chunks)
    if a.cmd in ("title", "all"): stage_title(w, chunks)      # the English names for the front matter and cover: one short call per edition
    if a.cmd in ("retest", "all"): retest(w, chunks)          # the independent reading: the figures the quality record leads with
    if a.cmd in ("run", "polish", "repair", "names", "title", "retest", "all", "assemble"): assemble(w, chunks)
    if a.cmd == "status": status(w, chunks)
    if a.cmd == "eval": evaluate(w, chunks, a.against, a.align)

if __name__ == "__main__":
    main()
