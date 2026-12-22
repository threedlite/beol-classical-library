#!/usr/bin/env python3
"""Probe: can the kit's local models answer grammar questions about a Greek sentence?

    python3 -I scripts/probe_treebank_questions.py --gold ~/data-sources/treebank_data/v2.1/Greek/texts/*.tb.xml \
        --models gemma4:31b,muse-glimmer:latest,granite4.1:30b --n 20 --seed 1 \
        --out works/_greek/probes/treebank_questions [--dry-run]

Reads AGDT 2.1 treebank files (gold, CC BY-SA 3.0; a download, so run with `python3 -I`), draws a
deterministic sample of sentences whose root is one finite verb, and asks each model five questions
per sentence, one call each, with the sentence as a numbered token list:

    main_verb  which token is the finite verb of the main clause        (gold: the PRED root)
    pos        the part of speech of one noun, verb, article, preposition or numeral (gold: postag
               position 1; the classes the schemes draw alike, `POS_ASKED`)
    case       the case of one declinable token                          (gold: postag position 8)
    lemma      the dictionary form of one token                          (gold: `lemma`, homograph digits stripped)
    head       the token one token depends on                            (gold: `head`; also scored
               leniently, accepting the head's own head when the gold head is an Aux*, COORD or APOS
               node, because the AGDT puts prepositions and conjunctions above what they govern and a
               reader who does not know the scheme will name the content word)

The questions are shapes, never a passage: which sentences and tokens are asked is decided by the seed
over whatever gold files are given. Punctuation and elliptical (`artificial`) nodes are never asked;
a sentence with an elliptical node is not sampled (its "main verb" may not be a token).

Writes `<out>/raw.jsonl` (every call, appended) and `<out>/RESULTS.md` (the current state: one table
per run, model × question, accuracy, replies cut off by the token cap, and seconds per call).
`--dry-run` prints the sample and the gold answers and calls no model. Options match the kit's
(temperature 0). The token cap (`NUM_PREDICT`) is generous because a model may spend hidden tokens
before its visible answer; a reply that hits the cap with nothing visible is asked once more at
`RETRY_CAP` times the cap, and if still empty counts as cut off, not as wrong; the cut-off and retried
counts are a column of the table.

Vote mode (`--vote LABEL=PATH LABEL=PATH ...`, gold, no model; step 6 of docs/TREEBANK_PLAN.md): the
systems' annotations of each gold work are aligned to the gold tokens and, on every content token all
of them annotate, their lemma, part of speech, full postag, head and relation are put to a vote. A field
is *agreed* where a majority of the systems (both, for two) give one value, *open* otherwise. The table
gives, per field, the agreed share and how often the agreed value is right, the best single system on
the same tokens, and the oracle (some system right): the open tokens are what adjudication must decide,
and the agreed precision is what voting gives for free.

Comparison rows (`--compare LABEL=PATH ...`): another system's annotation of the same works (GLAUx
XML, or an OGA work directory) is aligned to the gold token stream per document (`align`) and
answers the same questions mechanically; it scores in the same table. A token the alignment cannot
match is an unanswered question for that system. The gold works were in those systems' training
data, so their rows are in-training upper bounds and the table says so.

A compared CoNLL-U file whose relations are Universal Dependencies labels (pyaegean's output, written
by `scripts/parse_with_pyaegean.py`) is converted to the AGDT shape on reading by `scripts/ud_to_agdt.py`
(prepositions, conjunctions, copulas and subordinators change places with their dependants; labels are
renamed), so its heads are scored on the gold's convention; `--raw-ud` skips that and measures the
convention gap itself.

`--only KEY=VALUE` keeps only the tokens whose sentence in the compared system carries that attribute
value, in both modes. GLAUx marks every sentence `analysis="manual"` (a treebank it imported) or
`analysis="auto"` (its parser's output): `--only analysis=auto` scores GLAUx's parser on the gold
sentences GLAUx did not import, which exist where GLAUx took a work from another treebank than the
Perseus one (in the v2.1 gold, the Gorman-sourced prose and the PROIEL-sourced Herodotus). A question
on a gold sentence whose tokens fall in a sentence the filter rejects is skipped, not failed, and the
count of skipped questions is printed.

Agreement mode (`--agree LABEL=PATH LABEL=PATH`, no gold, no model): two systems' annotations of one
work are aligned and compared token by token on lemma, part of speech, full postag, head and
relation. Disagreement is a lower bound on error: where two parsers differ at least one is wrong.
"""
import argparse, datetime as dt, json, os, random, re, sys, time, unicodedata, urllib.request
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ud_to_agdt                                                      # UD-convention trees (pyaegean) are converted to the AGDT shape on reading
CONVERT_UD = True                                                      # `--raw-ud` turns it off to measure the convention gap itself

HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
POS = {"n": "noun", "v": "verb", "a": "adjective", "d": "adverb", "l": "article", "g": "particle",
       "c": "conjunction", "r": "preposition", "p": "pronoun", "m": "numeral", "i": "interjection", "e": "exclamation"}
CASE = {"n": "nominative", "g": "genitive", "d": "dative", "a": "accusative", "v": "vocative"}
FINITE = "isom"                                   # indicative, subjunctive, optative, imperative (postag position 5)
QUESTIONS = ("main_verb", "pos", "case", "lemma", "head")
SYSTEM = ("You are an expert in Ancient Greek grammar. You are shown one sentence as a numbered list of "
          "tokens and asked one question about it. Answer with the requested value only, on one line, "
          "with no explanation.")


def nfc(s): return unicodedata.normalize("NFC", s or "")
def strip_accents(s): return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()
APOSTROPHES = re.compile("[\u0027\u2019\u02bc\u1fbf\u1fbd\u0313\u0315\u2018\u00b4\u0060]")   # the marks editions use for elision
def align_key(s): return APOSTROPHES.sub("", strip_accents(nfc(s)))
POS_ASKED = "nvlrm"            # noun, verb, article, preposition, numeral: classes every scheme shares; adjective/pronoun,
                               # particle/adverb and conjunction/particle are drawn differently by GLAUx, OGA and the AGDT
POS_HARMONISE = {"b": "c"}     # GLAUx's coordinating-conjunction tag, folded into the AGDT's conjunction for agreement
def gold_lemma(s): return nfc(re.sub(r"\d+$", "", s or ""))


def align(gold_forms, other_forms):
    """Map gold token index -> other token index where the two token streams carry the same word.

    Both streams are compared after NFC, accent stripping and lower-casing, by difflib's longest
    matching blocks; a token split or joined differently (elision, crasis, οὐδέ as two tokens) is
    simply unmatched on both sides, so a question about it is scored as unanswered for the other
    system rather than guessed. Punctuation takes part in the matching like any token."""
    import difflib
    a = [align_key(f) for f in gold_forms]; b = [align_key(f) for f in other_forms]
    m = {}
    for i, j, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(n): m[i + k] = j + k
    return m


def sentences(path):
    """(document_id, sentence id, words) for every sentence of an AGDT- or GLAUx-shaped treebank XML
    file or of an OGA CoNLL-U file (`sentences_conllu`); a word is a dict of the AGDT attributes."""
    for doc, sid, ws, _ in sentences_with_attrs(path): yield doc, sid, ws


def sentences_with_attrs(path):
    """As `sentences`, plus the sentence element's own attributes (GLAUx marks each sentence
    `analysis="manual"` or `"auto"`; AGDT and CoNLL-U carry nothing the probe uses)."""
    if path.endswith(".conllu"):
        for doc, sid, ws in sentences_conllu(path): yield doc, sid, ws, {}
        return
    root = ET.parse(path).getroot()
    doc = root.get("cts") or os.path.basename(path)
    for s in root.iter("sentence"):
        ws = [dict(w.attrib) for w in s.findall("word")]
        yield doc, s.get("id"), ws, dict(s.attrib)


def sentences_conllu(path):
    """OGA's CoNLL-U (`workspace/conllu` in the v0.2.0 release): ID FORM LEMMA UPOS XPOS FEATS HEAD DEPREL
    DEPS MISC, with the AGDT postag in XPOS and the AGDT relation in DEPREL; an elliptical node is a
    token whose MISC id starts with `e_` (its form is a placeholder like `[0]`). Read as AGDT words."""
    doc = os.path.basename(path).split(".tok01")[0]; sid = 0; ws = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                if ws: sid += 1; yield doc, str(sid), to_agdt(ws); ws = []
                continue
            if line.startswith("#"): continue
            c = line.split("\t")
            if len(c) < 8 or not c[0].isdigit(): continue
            w = {"id": c[0], "form": c[1], "lemma": c[2], "postag": c[4], "head": c[6], "relation": c[7]}
            misc = c[9] if len(c) > 9 else ""
            if misc.startswith("e_") or re.fullmatch(r"\[\d+\]", c[1] or ""): w["artificial"] = "elliptic"
            ws.append(w)
    if ws: sid += 1; yield doc, str(sid), to_agdt(ws)


def to_agdt(ws):
    """A UD-labelled sentence (all relations lowercase UD labels) gets AGDT heads and relations."""
    return ud_to_agdt.convert(ws) if CONVERT_UD and ud_to_agdt.is_ud(ws) else ws


def stream(path):
    """One document as a flat token list [(sentence index, word dict)], with every head resolved to a
    flat index (-1 for the root or an unresolvable head), so two systems can be aligned token by token."""
    toks, heads = [], []
    for si, (doc, sid, ws, _) in enumerate(sentences_with_attrs(path)):
        real = [w for w in ws if not is_artificial(w)]                    # elliptical nodes are not tokens: left out of the stream
        base = len(toks); byid = {w["id"]: base + k for k, w in enumerate(real)}
        art = {w["id"] for w in ws if is_artificial(w)}
        for w in real:
            h = w.get("head")
            toks.append((si, w)); heads.append(-1 if h in ("0", None) else -2 if h in art else byid.get(h, -1))
    return toks, heads                                                   # head -1: root; -2: an elliptical node


def sentence_attrs(path):
    """The sentence attributes of a file, by the stream's sentence index."""
    return [attrs for _, _, _, attrs in sentences_with_attrs(path)]


def only_spec(text):
    """`--only KEY=VALUE` -> (key, value): keep only tokens whose sentence in the second system carries
    that attribute value (GLAUx: `analysis=auto` for the sentences its parser produced)."""
    if not text: return None
    k, _, v = text.partition("=")
    if not k or not v: raise SystemExit(f"--only wants KEY=VALUE, got {text!r}")
    return k, v


def sentence_passes(attrs, only): return only is None or attrs.get(only[0]) == only[1]


def compare_streams(a_path, b_path, only=None):
    """Agreement of two annotations of one work, token by token over the aligned stream. Two
    directories compare every treebank file of the first with its match in the second, summed.
    `only` (see `only_spec`) restricts the comparison to tokens whose sentence in the second file
    carries the given attribute value; the other tokens are left out of every count but `tokens_*`."""
    if os.path.isdir(a_path) and os.path.isdir(b_path):
        files = sorted(f for f in os.listdir(a_path) if f.endswith((".xml", ".conllu")))
        tot = None
        for f in files:
            other = match_other(b_path, os.path.join(a_path, f))
            if not other: continue
            r = compare_streams(os.path.join(a_path, f), other, only)
            if tot is None: tot = r; tot["files"] = 1; continue
            tot["files"] += 1
            for k in ("tokens_a", "tokens_b", "aligned", "content_compared"): tot[k] += r[k]
            for k in tot["agreement"]:
                tot["agreement"][k]["n"] += r["agreement"][k]["n"]; tot["agreement"][k]["ok"] += r["agreement"][k]["ok"]
        return tot or {"tokens_a": 0, "tokens_b": 0, "aligned": 0, "content_compared": 0, "files": 0,
                       "agreement": {k: {"n": 0, "ok": 0} for k in ("lemma", "pos", "postag", "head", "relation")}}
    if os.path.isdir(b_path):                                             # one gold file against a system's directory: its matching file
        b_path = match_other(b_path, a_path) or b_path
        if os.path.isdir(b_path): raise SystemExit(f"no file for {os.path.basename(a_path)} in {b_path}")
    ta, ha = stream(a_path); tb, hb = stream(b_path); battrs = sentence_attrs(b_path) if only else None
    m = align([w.get("form", "") for _, w in ta], [w.get("form", "") for _, w in tb])
    inv = {j: i for i, j in m.items()}
    r = {k: {"n": 0, "ok": 0} for k in ("lemma", "pos", "postag", "head", "relation")}
    content = 0
    for i, j in m.items():
        wa, wb = ta[i][1], tb[j][1]
        if is_punct(wa) or is_punct(wb) or is_artificial(wa) or is_artificial(wb): continue
        if only and not sentence_passes(battrs[tb[j][0]], only): continue
        content += 1
        la, lb = gold_lemma(wa.get("lemma")), gold_lemma(wb.get("lemma"))
        r["lemma"]["n"] += 1; r["lemma"]["ok"] += int(la == lb or strip_accents(la) == strip_accents(lb))
        pa, pb = (wa.get("postag") or "-"), (wb.get("postag") or "-")
        r["pos"]["n"] += 1; r["pos"]["ok"] += int(POS_HARMONISE.get(pa[0], pa[0]) == POS_HARMONISE.get(pb[0], pb[0]))
        r["postag"]["n"] += 1; r["postag"]["ok"] += int(pa == pb)
        r["relation"]["n"] += 1; r["relation"]["ok"] += int((wa.get("relation") or "").split("_")[0] == (wb.get("relation") or "").split("_")[0])
        if ha[i] < 0 or hb[j] < 0: same = ha[i] == hb[j]                  # both root, or both under an elliptical node
        else: same = inv.get(hb[j]) == ha[i]
        r["head"]["n"] += 1; r["head"]["ok"] += int(same)
    return {"tokens_a": len(ta), "tokens_b": len(tb), "aligned": len(m), "content_compared": content, "agreement": r}


FIELDS = ("lemma", "pos", "postag", "head", "relation")


def field_values(w, head, inv):
    """A token's five comparable values in the gold's space: lemma (accents stripped), harmonised part
    of speech, full postag, head as a gold stream index (-1 root, -2 under an elliptical node, None when
    the head is a token the gold does not have) and relation without its `_CO`/`_AP` suffix."""
    pt = w.get("postag") or "-"
    h = head if head < 0 else inv.get(head)
    return {"lemma": strip_accents(gold_lemma(w.get("lemma"))), "pos": POS_HARMONISE.get(pt[0], pt[0]), "postag": pt,
            "head": h, "relation": (w.get("relation") or "").split("_")[0]}


def majority(values):
    """The value a majority of the voters give, or None (two voters: unanimity)."""
    c = {}
    for v in values: c[v] = c.get(v, 0) + 1
    v, n = max(c.items(), key=lambda kv: kv[1])
    return v if n * 2 > len(values) else None


def empty_vote(labels):
    return {"labels": list(labels), "tokens": 0, "files": 0,
            "fields": {f: {"n": 0, "agreed": 0, "agreed_ok": 0, "oracle": 0, "single": {l: 0 for l in labels}} for f in FIELDS}}


def vote_streams(gold_paths, systems):
    """Vote over `systems` ([(label, path)]) on the gold files given (a directory stands for its treebank
    files), summed over the files every system has a match for (see the module docstring, vote mode)."""
    labels = [l for l, _ in systems]; tot = empty_vote(labels)
    files = [os.path.join(g, f) if os.path.isdir(g) else g for g in gold_paths
             for f in (sorted(x for x in os.listdir(g) if x.endswith((".xml", ".conllu"))) if os.path.isdir(g) else [None])]
    for gp in files:
        r = vote_file(gp, systems)
        if r is None: continue
        tot["tokens"] += r["tokens"]; tot["files"] += 1
        for fld in FIELDS:
            for k in ("n", "agreed", "agreed_ok", "oracle"): tot["fields"][fld][k] += r["fields"][fld][k]
            for l in labels: tot["fields"][fld]["single"][l] += r["fields"][fld]["single"][l]
    if not tot["files"]: raise SystemExit("no gold file that every system has a match for")
    return tot


def vote_file(gold_path, systems):
    labels = [l for l, _ in systems]
    gt, gh = stream(gold_path); gforms = [w.get("form", "") for _, w in gt]
    aligned = []
    for label, path in systems:
        op = match_other(path, gold_path) if os.path.isdir(path) else path
        if not op: return None
        ot, oh = stream(op)
        m = align(gforms, [w.get("form", "") for _, w in ot]); inv = {j: i for i, j in m.items()}
        aligned.append((m, ot, oh, inv))
    r = empty_vote(labels)
    for i, (si, gw) in enumerate(gt):
        if is_punct(gw) or is_artificial(gw): continue
        if any(i not in m or is_punct(ot[m[i]][1]) or is_artificial(ot[m[i]][1]) for m, ot, oh, inv in aligned): continue
        r["tokens"] += 1
        g = field_values(gw, gh[i], {k: k for k in range(len(gt))})
        votes = [field_values(ot[m[i]][1], oh[m[i]], inv) for m, ot, oh, inv in aligned]
        for f in FIELDS:
            fr = r["fields"][f]; fr["n"] += 1
            vals = [v[f] for v in votes]
            for l, v in zip(labels, vals): fr["single"][l] += int(v == g[f])
            fr["oracle"] += int(any(v == g[f] for v in vals))
            mj = majority(vals)
            if mj is not None: fr["agreed"] += 1; fr["agreed_ok"] += int(mj == g[f])
    return r


def compare_answer(name, tid, ws, other):
    """The other system's answer to a probe question, read off its aligned annotation. `other` is
    (gold index -> other flat index, other flat tokens, other flat heads, gold flat index of each word id)."""
    m, toks, heads, gidx = other
    if name == "main_verb":
        ids = [w["id"] for w in ws if not is_punct(w)]
        roots = [w["id"] for w in ws if w["id"] in gidx and gidx[w["id"]] in m and heads[m[gidx[w["id"]]]] == -1
                 and not is_punct(toks[m[gidx[w["id"]]]][1]) and (toks[m[gidx[w["id"]]]][1].get("relation") or "").startswith("PRED")]
        return roots[0] if len(roots) == 1 else ""
    if tid not in gidx or gidx[tid] not in m: return ""
    ow = toks[m[gidx[tid]]][1]; pt = ow.get("postag") or ""
    if name == "pos": return POS.get(pt[:1], "")
    if name == "case": return CASE.get(pt[7:8], "")
    if name == "lemma": return gold_lemma(ow.get("lemma"))
    if name == "head":
        h = heads[m[gidx[tid]]]
        if h < 0: return "0" if h == -1 else ""
        inv = {j: i for i, j in m.items()}
        gi = inv.get(h)
        if gi is None: return ""
        back = {v: k for k, v in gidx.items()}
        return back.get(gi, "")
    return ""


def covered(other, sid, ws, only):
    """Whether the other system's sentence holding this gold sentence's tokens passes `only`: judged on
    the aligned tokens' sentences in the other system (all of them must pass, so a sentence the other
    system split across a manual and an automatic sentence is left out too)."""
    m, toks, heads, gidx, attrs = other
    seen = {toks[m[gidx[(sid, w["id"])]]][0] for w in ws if (sid, w["id"]) in gidx and gidx[(sid, w["id"])] in m}
    return bool(seen) and all(sentence_passes(attrs[si], only) for si in seen)


def is_punct(w): return (w.get("postag") or "").startswith("u")
def is_artificial(w): return bool(w.get("artificial")) or (w.get("insertion_id") is not None)


def eligible(ws, lo, hi):
    """One finite-verb PRED root, no elliptical node, lo..hi content tokens, every head resolvable."""
    if any(is_artificial(w) for w in ws): return False
    content = [w for w in ws if not is_punct(w)]
    if not lo <= len(content) <= hi: return False
    ids = {w["id"] for w in ws}
    if any(w.get("head") not in ids | {"0"} for w in ws): return False
    roots = [w for w in content if w.get("head") == "0"]
    if len(roots) != 1 or roots[0].get("relation") != "PRED": return False
    pt = roots[0].get("postag") or ""
    return len(pt) == 9 and pt[0] == "v" and pt[4] in FINITE


def pick(rng, ws, pred):
    c = [w for w in ws if not is_punct(w) and pred(w)]
    return rng.choice(c) if c else None


def questions(rng, ws):
    """The five questions for one sentence, each (name, token id asked or None, gold, extra)."""
    byid = {w["id"]: w for w in ws}
    root = next(w for w in ws if w.get("head") == "0" and not is_punct(w))
    qs = [("main_verb", None, root["id"], {})]
    w = pick(rng, ws, lambda w: (w.get("postag") or "-")[0] in POS_ASKED)
    if w: qs.append(("pos", w["id"], POS[w["postag"][0]], {}))
    w = pick(rng, ws, lambda w: len(w.get("postag") or "") == 9 and w["postag"][7] in CASE and w["postag"][0] in "nalpm")
    if w: qs.append(("case", w["id"], CASE[w["postag"][7]], {}))
    w = pick(rng, ws, lambda w: bool(gold_lemma(w.get("lemma"))))
    if w: qs.append(("lemma", w["id"], gold_lemma(w["lemma"]), {}))
    w = pick(rng, ws, lambda w: w.get("head") not in ("0", None) and not is_punct(byid[w["head"]]))
    if w:
        h = byid[w["head"]]; rel = h.get("relation") or ""
        lenient = {w["head"]} | ({h["head"]} if (rel.startswith("Aux") or rel.startswith("COORD") or rel.startswith("APOS")) and h.get("head") not in ("0", None) else set())
        qs.append(("head", w["id"], w["head"], {"lenient": sorted(lenient)}))
    return qs


def numbered(ws): return "\n".join(f"[{w['id']}] {nfc(w.get('form', ''))}" for w in ws)
def plain(ws): return nfc(" ".join(w.get("form", "") for w in ws))


def prompt_for(name, ws, tid):
    tok = next((w for w in ws if w["id"] == tid), None)
    ref = f"token [{tid}] «{nfc(tok['form'])}»" if tok else ""
    ask = {"main_verb": "Which token is the finite verb of the main clause? Answer with its number in brackets, e.g. [7].",
           "pos": f"What is the part of speech of {ref}? Answer with one of: {', '.join(sorted(set(POS.values())))}.",
           "case": f"What is the case of {ref}? Answer with one of: {', '.join(CASE.values())}.",
           "lemma": f"What is the dictionary form (lemma) of {ref}? Answer with the lemma alone, in Greek letters.",
           "head": f"On which token does {ref} depend syntactically (its head)? Answer with the head's number in brackets, e.g. [3]."}[name]
    return f"Sentence:\n{plain(ws)}\n\nTokens:\n{numbered(ws)}\n\nQuestion: {ask}"


def parse_answer(name, text, ws):
    """The model's answer reduced to the gold's form: a token id, a choice word, or a Greek lemma."""
    t = nfc(text).strip()
    if name in ("main_verb", "head"):
        m = re.search(r"\[(\d+)\]", t) or re.search(r"\b(\d+)\b", t)
        if m: return m[1]
        forms = {strip_accents(w.get("form", "")): w["id"] for w in ws}       # a bare form instead of a number
        for tok in re.findall(r"[Ͱ-Ͽἀ-῿]+", t):
            if strip_accents(tok) in forms: return forms[strip_accents(tok)]
        return ""
    if name == "pos":
        low = t.lower(); hits = [v for v in set(POS.values()) if v in low]
        return hits[0] if len(hits) == 1 else (min(hits, key=low.find) if hits else "")
    if name == "case":
        low = t.lower(); hits = [v for v in CASE.values() if v in low]
        return min(hits, key=low.find) if hits else ""
    m = re.search(r"[Ͱ-Ͽἀ-῿]+", t)
    return gold_lemma(m[0]) if m else ""


def correct(name, parsed, gold, extra):
    if name == "lemma": return parsed == gold or (bool(parsed) and strip_accents(parsed) == strip_accents(gold))
    return parsed == gold


NUM_PREDICT = 512   # a model may spend hidden tokens before its visible answer: muse-glimmer's reply to a
                    # one-number question was 77 generated tokens of which one was visible (2026-11-18), so a
                    # 48-token cap returned 100 empty answers; the cap only has to bound a runaway reply


def reply(d):
    """The visible text of an Ollama reply and whether the reply was cut off by the token cap: a reply
    that hit the cap (`done_reason` `length`) with nothing visible is a cut-off, not an answer, and the
    table counts it apart so a model's score is not confused with its verbosity."""
    text = (d.get("response") or "").strip()
    return text, d.get("done_reason") == "length" and not text


RETRY_CAP = 4       # a cut-off reply is asked once more with this many times the cap (the hidden part of a
                    # reply varies with the question; the retry separates "verbose" from "never answers")


def post(body, timeout=600):
    req = urllib.request.Request(f"{HOST}/api/generate", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r: d = json.load(r)
    if d.get("error"): raise RuntimeError(d["error"])
    return d


def ask(model, prompt, timeout=600, send=None):
    """(visible text, seconds, cut off, retried): one call at the cap; a reply cut off empty is asked once
    more at `RETRY_CAP` times the cap, and counts as cut off only if that reply is empty too."""
    send = send or post
    t0 = time.time(); retried = False
    for cap in (NUM_PREDICT, NUM_PREDICT * RETRY_CAP):
        body = json.dumps({"model": model, "system": SYSTEM, "prompt": prompt, "stream": False, "think": False,
                           "keep_alive": "2m", "options": {"temperature": 0, "num_predict": cap, "num_ctx": 4096}}).encode()
        text, cut = reply(send(body, timeout))
        if not cut: break
        if cap == NUM_PREDICT: retried = True
    return text, time.time() - t0, cut, retried


def sample(paths, n, seed, lo, hi):
    pool = [(doc, sid, ws) for p in paths for doc, sid, ws in sentences(p) if eligible(ws, lo, hi)]
    rng = random.Random(seed)
    chosen = rng.sample(pool, min(n, len(pool)))
    return pool, [(doc, sid, ws, questions(rng, ws)) for doc, sid, ws in chosen]


def match_other(path, gold_path):
    """The other system's file for a gold file: a directory is searched for an entry carrying the gold
    URN's author.work (`tlg0059.tlg001`) or GLAUx's `0059-001`; a single file is taken as given."""
    if os.path.isfile(path): return path
    m = re.search(r"tlg(\d{4})\.tlg(\d{3})", os.path.basename(gold_path)) or re.search(r"^(\d{4})-(\d{3})", os.path.basename(gold_path))
    if not m: return None
    keys = (f"tlg{m[1]}.tlg{m[2]}", f"{m[1]}-{m[2]}")
    for root, dirs, files in os.walk(path):
        for name in sorted(dirs + files):
            if any(k in name for k in keys): return os.path.join(root, name)
    return None


def load_state(out):
    path = os.path.join(out, "state.json")
    st = json.load(open(path)) if os.path.exists(path) else {"runs": [], "agreement": []}
    st.setdefault("votes", [])
    return st


def save_state(out, state):
    os.makedirs(out, exist_ok=True)
    json.dump(state, open(os.path.join(out, "state.json"), "w"), ensure_ascii=False, indent=1)
    return render_results(out, state)


def render_results(out, state):
    """RESULTS.md is rendered whole from state.json every time: the probe runs in order, then the
    agreement rows, each under its own heading, so the file is always the current state."""
    L = ["# Probe: grammar questions to the local models, scored against the Perseus treebank", "",
         "Written by `scripts/probe_treebank_questions.py` (docstring: what is asked and how it is scored). "
         "`head` is strict (the AGDT head) and lenient (the head's own head accepted when the gold head is an "
         "Aux*, COORD or APOS node). A row marked *in training* is a system whose parser trained on the gold "
         "works; its figure is an upper bound.", ""]
    for run in state["runs"]:
        L += [f"## Run {run['run']}", "", run["meta"], "",
              "| model | " + " | ".join(QUESTIONS) + " | head lenient | cut off | s/call |", "|---|" + "---|" * (len(QUESTIONS) + 3)]
        for model, r in run["table"].items():
            cells = [f"{r[q]['ok']}/{r[q]['n']} ({100 * r[q]['ok'] / r[q]['n']:.0f}%)" if r[q]["n"] else "" for q in QUESTIONS]
            hl = r["head"]; cells.append(f"{hl['lenient_ok']}/{hl['n']} ({100 * hl['lenient_ok'] / hl['n']:.0f}%)" if hl["n"] else "")
            cells.append((str(r.get("cut", 0)) + (f" ({r['retried']} retried)" if r.get("retried") else "")) if r.get("calls") else "")
            cells.append(f"{r['secs'] / max(1, r['calls']):.1f}")
            L.append(f"| {model} | " + " | ".join(cells) + " |")
        L.append("")
    if state["agreement"]:
        L += ["## Agreement between two systems (no gold; disagreement is a lower bound on error)", "",
              "Read against the convention floor: the row comparing the Perseus gold with GLAUx's own copy of the same "
              "manual trees measures scheme and tokenisation convention, not error. `pos` folds GLAUx's `b` into `c`; "
              "`relation` ignores the `_CO`/`_AP` suffix; elliptical nodes are left out; a token only one side has is "
              "not compared.", "",
              "| systems | what | tokens | aligned | lemma | pos | postag | head | relation | measured |", "|---|---|---|---|---|---|---|---|---|---|"]
        for a in state["agreement"]:
            ag = a["agreement"]
            L.append(f"| {a['label']} | {a['what']} | {a['tokens_a']} / {a['tokens_b']} | {a['aligned']} | " + " | ".join(
                f"{ag[k]['ok']}/{ag[k]['n']} ({100 * ag[k]['ok'] / max(1, ag[k]['n']):.1f}%)" for k in ("lemma", "pos", "postag", "head", "relation")) + f" | {a['when']} |")
        L.append("")
    if state.get("votes"):
        L += ["## Voting between systems on gold (step 6, lever 1)", "",
              "On the content tokens every listed system annotates: *agreed* is the share where a majority (both, for two) "
              "give one value and *right* how often that value is the gold's; *best single* is the best system alone on "
              "the same tokens; *oracle* the share where some system is right. The rest, 100 − agreed, is what adjudication "
              "must decide. Systems marked *in training* saw the gold.", "",
              "| systems | what | tokens | field | agreed | right when agreed | best single | oracle | measured |",
              "|---|---|---|---|---|---|---|---|---|"]
        for v in state["votes"]:
            for f in FIELDS:
                fr = v["fields"][f]; n = max(1, fr["n"])
                best = max(fr["single"].items(), key=lambda kv: kv[1])
                L.append(f"| {v['label']} | {v['what']} | {v['tokens']} | {f} | {100 * fr['agreed'] / n:.1f}% | "
                         f"{100 * fr['agreed_ok'] / max(1, fr['agreed']):.1f}% | {best[0]} {100 * best[1] / n:.1f}% | "
                         f"{100 * fr['oracle'] / n:.1f}% | {v['when']} |")
        L.append("")
    if state.get("adjudication"):
        L += ["## Adjudication between two parsers' heads (step 6, lever 2; `scripts/probe_adjudicate.py`)", "",
              "Sampled gold sentences with at least one token the two systems attach differently; one call per sentence "
              "shows every such token with its two candidate heads and asks for a choice. *right* is the gold head, "
              "*lenient* accepts the head's own head when the gold head is an Aux*, COORD or APOS node; *first*/*second* "
              "are the mechanical baselines of always taking that system, strict and lenient alike; *neither* the tokens no choice can win; "
              "*invalid* an answer that names neither candidate; *prompt* is `bare` (sentence and candidates only) or `guidelines` "
              "(the scheme's head conventions added to the system prompt), `+witness` when the kit's own translation of the passage is shown; "
              "*pool* is `all` gold sentences or the `witnessed` ones (those whose work has a kit translation in the clone).", "",
              "| model | systems | prompt | pool | sentences | open tokens | right | lenient | first right | first lenient | second right | second lenient | neither | invalid | cut off | s/call | measured |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in state["adjudication"]:
            n = max(1, r["tokens"]); pc = lambda k: f"{r[k]}/{r['tokens']} ({100 * r[k] / n:.0f}%)" if k in r else "–"
            L.append(f"| {r['model']} | {r['systems']} | {r.get('prompt', 'bare')} | {r.get('pool', 'all')} | {r['sentences']} | {r['tokens']} | {pc('right')} | {pc('lenient')} | {pc('a_right')} | {pc('a_lenient')} | "
                     f"{pc('b_right')} | {pc('b_lenient')} | {pc('neither')} | {r['invalid']} | {r['cut']}" + (f" ({r['retried']} retried)" if r.get("retried") else "")
                     + f" | {r['secs'] / max(1, r['calls']):.1f} | {r['when']} |")
        L.append("")
    path = os.path.join(out, "RESULTS.md")
    with open(path, "w") as f: f.write("\n".join(L))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gold", nargs="+", required=True); ap.add_argument("--models", default="")
    ap.add_argument("--n", type=int, default=20); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--min-words", type=int, default=8); ap.add_argument("--max-words", type=int, default=40)
    ap.add_argument("--out", default="works/_greek/probes/treebank_questions"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--compare", nargs="*", default=[], metavar="LABEL=PATH", help="another system's annotation of the gold works, scored on the same questions")
    ap.add_argument("--agree", nargs=2, metavar="LABEL=PATH", help="agreement between two systems' annotations of one work; no gold, no model")
    ap.add_argument("--vote", nargs="+", metavar="LABEL=PATH", help="vote between systems' annotations of the gold works; gold, no model")
    ap.add_argument("--in-training", default="", help="comma-separated vote labels whose parser trained on the gold")
    ap.add_argument("--only", default="", metavar="KEY=VALUE", help="keep only tokens whose sentence in the compared system has this attribute, e.g. analysis=auto for GLAUx")
    ap.add_argument("--raw-ud", action="store_true", help="do not convert UD-convention trees to the AGDT shape before comparing")
    a = ap.parse_args(argv); only = only_spec(a.only)
    global CONVERT_UD; CONVERT_UD = not a.raw_ud
    if a.agree:
        (la, pa), (lb, pb) = (x.split("=", 1) for x in a.agree)
        r = compare_streams(pa, pb, only); ag = r["agreement"]
        what = f"{r['files']} works" if r.get("files") else f"{os.path.basename(pa.rstrip('/')).split('.tok01')[0]} / {os.path.basename(pb.rstrip('/'))}"
        if only: what += f", {lb} {a.only} sentences only"
        print(f"{la} vs {lb} | {what} | " + ", ".join(f"{k} {ag[k]['ok']}/{ag[k]['n']} ({100 * ag[k]['ok'] / max(1, ag[k]['n']):.1f}%)" for k in ag))
        if not a.dry_run:
            state = load_state(a.out)
            state["agreement"] = [x for x in state["agreement"] if not (x["label"] == f"{la} vs {lb}" and x["what"] == what)]   # a rerun replaces its row
            state["agreement"].append({"label": f"{la} vs {lb}", "what": what, "tokens_a": r["tokens_a"], "tokens_b": r["tokens_b"],
                                       "aligned": r["aligned"], "agreement": ag, "when": dt.datetime.now().strftime("%Y-%m-%d %H:%M")})
            print("written", save_state(a.out, state))
        return 0
    if a.vote:
        systems = [tuple(x.split("=", 1)) for x in a.vote]
        trained = {t.strip() for t in a.in_training.split(",") if t.strip()}
        shown = [l + (" (in training)" if l in trained else "") for l, _ in systems]
        tot = vote_streams(a.gold, systems)
        what = f"{tot['files']} works" if tot["files"] > 1 else os.path.basename(a.gold[0].rstrip("/"))
        label = " + ".join(shown)
        for f in FIELDS:
            fr = tot["fields"][f]; n = max(1, fr["n"])
            print(f"{f:9} agreed {100 * fr['agreed'] / n:.1f}%, right when agreed {100 * fr['agreed_ok'] / max(1, fr['agreed']):.1f}%, "
                  f"single " + ", ".join(f"{l} {100 * v / n:.1f}%" for l, v in fr["single"].items()) + f", oracle {100 * fr['oracle'] / n:.1f}%")
        if not a.dry_run:
            state = load_state(a.out)
            state["votes"] = [x for x in state["votes"] if not (x["label"] == label and x["what"] == what)]
            state["votes"].append({"label": label, "what": what, "tokens": tot["tokens"], "fields": tot["fields"],
                                   "when": dt.datetime.now().strftime("%Y-%m-%d %H:%M")})
            print("written", save_state(a.out, state))
        return 0
    pool, chosen = sample(a.gold, a.n, a.seed, a.min_words, a.max_words)
    print(f"{len(pool)} eligible sentences in {len(a.gold)} file(s); asking {len(chosen)} (seed {a.seed}), "
          f"{sum(len(q) for *_, q in chosen)} questions per model")
    if a.dry_run or not (a.models or a.compare):
        for doc, sid, ws, qs in chosen[:3]:
            print(f"\n{doc} sentence {sid}: {plain(ws)}")
            for name, tid, gold, extra in qs: print(f"  {name:9} token {tid or '-':>3} -> {gold} {extra or ''}")
        return 0
    os.makedirs(a.out, exist_ok=True)
    run = dt.datetime.now().strftime("%Y-%m-%d %H:%M"); table = {}
    others = {}                                   # label -> {gold doc -> (map, toks, heads, gidx)}
    for spec in a.compare:
        label, path = spec.split("=", 1); others[label] = {}
        docs = {doc for doc, _, _, _ in chosen}
        for gp in a.gold:
            gdoc = next(sentences(gp))[0]
            if gdoc not in docs: continue
            op = match_other(path, gp)
            if not op: print(f"{label}: no file for {gdoc}; its questions count as unanswered"); continue
            gt, _ = stream(gp); ot, oh = stream(op); oattrs = sentence_attrs(op)
            m = align([w.get("form", "") for _, w in gt], [w.get("form", "") for _, w in ot])
            gidx = {}
            for si, (doc, sid, ws) in enumerate(sentences(gp)):
                for w in ws:
                    if not is_artificial(w): gidx[(sid, w["id"])] = len(gidx)      # the stream's numbering: real tokens only
            others[label][gdoc] = (m, ot, oh, gidx, oattrs)
    for label, bydoc in others.items():
        r = {q: {"n": 0, "ok": 0, "lenient_ok": 0} for q in QUESTIONS}; r.update(secs=0.0, calls=0, skipped=0)
        table[label + (f" ({a.only}, in training)" if only else " (in training)")] = r
        for doc, sid, ws, qs in chosen:
            o = bydoc.get(doc)
            if o and only and not covered(o, sid, ws, only): r["skipped"] += len(qs); continue   # the other system did not annotate this sentence the asked way
            for name, tid, gold, extra in qs:
                if o:
                    m, ot, oh, gidx, _ = o
                    g2 = {w["id"]: gidx[(sid, w["id"])] for w in ws if (sid, w["id"]) in gidx}
                    parsed = compare_answer(name, tid, ws, (m, ot, oh, g2))
                else: parsed = ""
                ok = correct(name, parsed, gold, extra); len_ok = ok or (name == "head" and parsed in extra.get("lenient", []))
                r[name]["n"] += 1; r[name]["ok"] += int(ok); r[name]["lenient_ok"] += int(len_ok); r["calls"] += 1
        print(f"{label}: " + ", ".join(f"{q} {r[q]['ok']}/{r[q]['n']}" for q in QUESTIONS) + (f"; {r['skipped']} questions skipped by --only" if only else ""))
    with open(os.path.join(a.out, "raw.jsonl"), "a") as raw:
        for model in [m.strip() for m in a.models.split(",") if m.strip()]:
            if not model: continue
            r = {q: {"n": 0, "ok": 0, "lenient_ok": 0} for q in QUESTIONS}; r.update(secs=0.0, calls=0, cut=0, retried=0); table[model] = r
            for doc, sid, ws, qs in chosen:
                for name, tid, gold, extra in qs:
                    try: text, secs, cut, retried = ask(model, prompt_for(name, ws, tid))
                    except Exception as e: text, secs, cut, retried = f"ERROR {e}", 0.0, False, False
                    parsed = parse_answer(name, text, ws) if not text.startswith("ERROR") else ""
                    ok = correct(name, parsed, gold, extra); len_ok = ok or (name == "head" and parsed in extra.get("lenient", []))
                    r[name]["n"] += 1; r[name]["ok"] += int(ok); r[name]["lenient_ok"] += int(len_ok); r["secs"] += secs; r["calls"] += 1; r["cut"] += int(cut); r["retried"] += int(retried)
                    raw.write(json.dumps({"run": run, "model": model, "doc": doc, "sentence": sid, "q": name, "token": tid,
                                          "gold": gold, "extra": extra, "answer": text, "parsed": parsed, "ok": ok,
                                          "lenient_ok": len_ok, "cut_off": cut, "retried": retried, "secs": round(secs, 2)}, ensure_ascii=False) + "\n")
            print(f"{model}: " + ", ".join(f"{q} {r[q]['ok']}/{r[q]['n']}" for q in QUESTIONS) + f"; {r['cut']} cut off, {r['retried']} retried; {r['secs'] / max(1, r['calls']):.1f} s/call")
    meta = (f"gold: {len(a.gold)} file(s), {len(pool)} eligible sentences, {len(chosen)} asked, seed {a.seed}, "
            f"{a.min_words}–{a.max_words} content tokens; one call per question, temperature 0.")
    state = load_state(a.out); state["runs"].append({"run": run, "meta": meta, "table": table})
    print("written", save_state(a.out, state))
    return 0


if __name__ == "__main__": sys.exit(main())
