#!/usr/bin/env python3
"""Probe: can a local model adjudicate between two parsers where they disagree on a head?

    python3 -I scripts/probe_adjudicate.py --gold ~/data-sources/treebank_data/v2.1/Greek/texts/*.tb.xml \
        --systems OGA=~/data-sources/oga/conllu/conllu pyaegean=~/data-sources/pyaegean_parses \
        --models gemma4:31b,muse-glimmer:latest,granite4.1:30b --n 20 --seed 1 [--guidelines] \
        [--witness <clone> | --witness-pool <clone>] [--label kit-eng1] [--dry-run]

Step 6, lever 2 of docs/TREEBANK_PLAN.md, in the cheap form the pass would use: the vote
(`probe_treebank_questions.py --vote`) shows two parsers agree on about three heads in four and that the
agreed head is right 95 % of the time, so the open tokens, where they differ, hold almost all the
recoverable error, and on 86 % of them one of the two is right. This probe samples gold sentences with
at least one open head token (both parsers' heads resolvable to tokens of the same sentence, or the
root), shows the model the sentence once and, for every open token, the two candidate heads, and asks
it to choose, one line per token, in one call per sentence. Scored against the gold head, strictly and
leniently (the head's own head accepted when the gold head is an Aux*, COORD or APOS node), beside
the two mechanical baselines "always the first system" and "always the second" on the same tokens,
scored strictly and leniently alike, and the share of tokens where neither candidate is right (the
oracle miss, which no choice can win).

`--guidelines` (lever "the guideline shape in the prompt") adds GUIDELINES to the system prompt: the
AGDT 2 scheme's head conventions, written as rules of the scheme and not as answers, from Celano's
*Guidelines for the Ancient Greek Dependency Treebank 2.0* (`AGDT2/guidelines/Greek_guidelines.md` in
PerseusDL/treebank_data, section 3) and checked against the 33 AGDT 2.1 gold files (survey 2026-11-19,
`python3 -I`): a preposition (AuxP) has a dependent in 25,765 of 25,959 cases, so the noun hangs under
it; a subordinator (AuxC) has a verb dependent in 6,742 of 8,817; a coordinator (COORD) carries two or
more `_CO` conjuncts in 22,786 of 32,482 (the rest coordinate with ellipsis or one marked member), so a
coordinated subject or object hangs on the conjunction, not on the verb (SBJ directly under a verb only
29,163 of 41,574 times); an article is ATR under a noun, adjective, participle or pronoun in 26,902 of
29,013; a relative pronoun depends on a verb in 3,193 of 4,550 (the rest sit under a preposition) and
the relative clause's verb is ATR of its antecedent 2,226 times; an infinitive is OBJ 7,930 of 12,136
times; sentence particles (AuxY) hang under the coordinator 16,085 and under a verb 19,963 of 38,190
times; negations and focus adverbs (AuxZ) under a verb 9,799 of 20,760 (the rest under the word they
scope over); vocatives and parentheticals (ExD) under the main predicate or the root 2,432 of 3,919.
A run with the flag is a separate row (`prompt` = `guidelines`, else `bare`) so both can be compared.

`--witness <clone>` (lever "the kit's translation as a witness") adds the kit's own English translation
of the passage that holds the sentence, read from the translation file the export wrote into the
clone (`data/<group>/<work>/<group>.<work>.<label>.xml`, `--label`, default `kit-eng1`, the low pass),
found by the gold sentence's `subdoc` reference (exact, a range of sibling references, or the passage
whose reference the subdoc extends). Gold files whose work has no such file, and sentences whose
subdoc no passage matches, are left out of the pool, so the sample is the witnessed sentences only
(`pool` = `witnessed`); `--witness-pool <clone>` restricts the pool the same way without adding the text,
for the bare and guideline rows on the same tokens. The witness is never a published translation (D4):
only the kit's own output qualifies, and the label names it. `prompt` then reads `bare+witness` or
`guidelines+witness`; rows are keyed by model, systems, prompt and pool.

Shapes only: which sentences and tokens are asked follows the seed over the gold files given; a
sentence with an elliptical node is not sampled. One call per sentence is the cost the pass would pay.
The gold and the systems are downloads (`python3 -I`). Results go into the probe's state
(`works/_greek/probes/treebank_questions/state.json`, section `adjudication`; a new run of a model on
the same pair of systems with the same prompt variant replaces its row, the file being the current state and not a history) and are
rendered in `RESULTS.md` with the other probes; `raw.jsonl` keeps every call.
"""
import argparse, datetime as dt, json, os, random, re, sys, time
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import probe_treebank_questions as P

TEI = "{http://www.tei-c.org/ns/1.0}"

SYSTEM = ("You are an expert in Ancient Greek grammar. You are shown one sentence as a numbered list of tokens. "
          "Two parsers disagree on the syntactic head of some tokens; for each such token you are given the two "
          "candidate heads. Choose the correct head for each token. Answer with one line per token in the form "
          "`token: head`, numbers only, no explanation.")


GUIDELINES = (
    "Conventions of the annotation scheme (Prague-style dependency, as in the Ancient Greek Dependency Treebank):\n"
    "- A preposition is the head of its phrase: the noun or pronoun it governs depends on the preposition, and the "
    "preposition depends on the word the phrase modifies.\n"
    "- A coordinating conjunction (or a coordinating comma in asyndeton) is the head of the coordination: every "
    "coordinated member depends on the conjunction, and the conjunction depends on what the whole coordination "
    "modifies. With correlatives (τε … καί, οὔτε … οὔτε, μέν … δέ) the last conjunction is the head and the earlier "
    "ones depend on it.\n"
    "- A subordinating conjunction (ὅτι, ὡς, ἵνα, ἐπεί, ὅτε, εἰ …) is the head of its clause: the clause's verb depends on "
    "the conjunction, and the conjunction depends on the governing verb.\n"
    "- The article depends on the noun, adjective, participle or pronoun it belongs to.\n"
    "- A relative pronoun depends on the verb of its own clause (or on a preposition inside that clause); the relative "
    "clause's verb depends on the antecedent.\n"
    "- A copula (εἰμί, γίγνομαι) is the head of its clause; the subject and the predicate nominal both depend on it.\n"
    "- An infinitive or a participle depends on the verb (or noun) it completes or modifies, and heads its own arguments, "
    "including an accusative subject.\n"
    "- Sentence particles (δέ, γάρ, οὖν, μέν, ἄρα …) depend on the verb of their clause, or on the coordinating conjunction "
    "when the clause is a coordinated member; negations and focusing adverbs (οὐ, μή, καί 'even') depend on the word they "
    "negate or focus.\n"
    "- A vocative or a parenthesis depends on the main predicate; sentence-final punctuation on the root.\n"
    "- An appositive depends on the noun it specifies; a genitive or attributive noun depends on the noun it qualifies.")


def indexed(path):
    """(stream tokens, heads, {(sentence index, word id): stream index}, {stream index: (si, id)})."""
    toks, heads = P.stream(path)
    gidx = {(si, w["id"]): k for k, (si, w) in enumerate(toks)}
    return toks, heads, gidx, {k: key for key, k in gidx.items()}


def resolve(j, oh, inv, rev_gold, si):
    """A system token's head as a gold word id of sentence `si`: "0" for the root, None when the head is an
    elliptical node, a token the gold does not have, or a token of another sentence."""
    h = oh[j]
    if h == -1: return "0"
    if h < 0 or h not in inv: return None
    gsi, gid = rev_gold[inv[h]]
    return gid if gsi == si else None


def open_tokens(gp, systems):
    """[(doc, sid, ws, [(token id, head A, head B, lenient set)], attrs)] for every eligible sentence of a
    gold file with at least one token the two systems attach differently (`attrs`: the sentence
    element's attributes, `document_id` and `subdoc` among them); None if a system lacks the file."""
    gt, gh, gidx, rev = indexed(gp)
    sides = []
    for label, path in systems:
        op = P.match_other(path, gp) if os.path.isdir(path) else path
        if not op: return None
        ot, oh = P.stream(op)
        m = P.align([w.get("form", "") for _, w in gt], [w.get("form", "") for _, w in ot])
        sides.append((m, ot, oh, {j: i for i, j in m.items()}))
    out = []
    for si, (doc, sid, ws, attrs) in enumerate(P.sentences_with_attrs(gp)):
        if not P.eligible(ws, 1, 10 ** 6): continue
        byid = {w["id"]: w for w in ws}; opens = []
        for w in ws:
            if P.is_punct(w) or (si, w["id"]) not in gidx: continue
            i = gidx[(si, w["id"])]; cands = []
            for m, ot, oh, inv in sides:
                if i not in m or P.is_punct(ot[m[i]][1]): cands = None; break
                cands.append(resolve(m[i], oh, inv, rev, si))
            if not cands or None in cands or cands[0] == cands[1]: continue
            h = byid.get(w.get("head")); rel = (h or {}).get("relation") or ""
            lenient = {w.get("head")} | ({h["head"]} if h and (rel.startswith("Aux") or rel.startswith("COORD") or rel.startswith("APOS")) and h.get("head") not in ("0", None) else set())
            opens.append((w["id"], cands[0], cands[1], [w.get("head")] + sorted(lenient - {w.get("head")})))
        if opens: out.append((doc, sid, ws, opens, attrs))
    return out


def translation_file(clone, document_id, label):
    """The kit's translation file in the clone for the work of a gold sentence's `document_id`
    (`urn:cts:greekLit:tlg0060.tlg001.perseus-grc3` -> `data/tlg0060/tlg001/tlg0060.tlg001.<label>.xml`),
    or None."""
    m = re.match(r"urn:cts:\w+:(\w+)\.(\w+)\.", document_id or "")
    if not m: return None
    p = os.path.join(clone, "data", m[1], m[2], f"{m[1]}.{m[2]}.{label}.xml")
    return p if os.path.exists(p) else None


def passages(path):
    """{reference: English text} for the citable passages of a kit translation file: every textpart
    div's reference is its `xml:base` reference part (after the fifth colon) extended by its `n`; the
    text is the div's own paragraphs' text (a holder div with child divs contributes nothing)."""
    out = {}
    for d in ET.parse(path).getroot().iter(f"{TEI}div"):
        if d.get("type") != "textpart": continue
        base = (d.get("{http://www.w3.org/XML/1998/namespace}base") or "").split(":")
        ref = f"{base[4]}.{d.get('n')}" if len(base) > 4 and base[4] else d.get("n")
        text = " ".join(" ".join("".join(p.itertext()).split()) for p in d.findall(f"{TEI}p"))
        if text: out[ref] = text
    return out


def witness_for(subdoc, texts):
    """The translation of the passage(s) a gold sentence's `subdoc` names: the exact reference; a range
    `a-b` of sibling references at the same level taken in the file's order; or the passage whose
    reference the subdoc extends (`1.4.2` under a translation cited by chapter finds `1.4`). None when
    nothing matches."""
    if not subdoc: return None
    if subdoc in texts: return texts[subdoc]
    if "-" in subdoc:
        a, _, b = subdoc.partition("-"); stem = a.rsplit(".", 1)[0] + "." if "." in a else ""
        b = b if "." in b or not stem else stem + b
        keys = list(texts)
        if a in keys and b in keys and keys.index(a) <= keys.index(b): return " ".join(texts[k] for k in keys[keys.index(a):keys.index(b) + 1])
        return None
    parts = subdoc.split(".")
    for k in range(len(parts) - 1, 0, -1):
        if ".".join(parts[:k]) in texts: return texts[".".join(parts[:k])]
    return None


def candidate(ws, hid):
    if hid == "0": return "[0] (none: the token is the head of the sentence)"
    w = next((w for w in ws if w["id"] == hid), None)
    return f"[{hid}] «{P.nfc(w['form'])}»" if w else f"[{hid}]"


def prompt_for(ws, opens, witness=None):
    lines = [f"- token [{tid}] «{P.nfc(next(w['form'] for w in ws if w['id'] == tid))}»: {candidate(ws, a)} or {candidate(ws, b)}"
             for tid, a, b, _ in opens]
    w = f"\n\nEnglish translation of the passage holding the sentence (machine-made, so possibly imperfect; use it for the sense):\n{witness}" if witness else ""
    return (f"Sentence:\n{P.plain(ws)}{w}\n\nTokens:\n{P.numbered(ws)}\n\nTokens with two candidate heads:\n" + "\n".join(lines)
            + "\n\nAnswer one line per token, `token: head`, e.g. `5: 3`.")


def parse_choices(text):
    """{token id: chosen head id} from lines like `5: 3`, `[5] -> [3]`, `5 → 0`."""
    out = {}
    for line in P.nfc(text).splitlines():
        m = re.search(r"\[?(\d+)\]?\s*(?::|->|→|-|=)\s*\[?(\d+)\]?", line)
        if m and m[1] not in out: out[m[1]] = m[2]
    return out


def system_prompt(guidelines=False):
    return SYSTEM + ("\n\n" + GUIDELINES if guidelines else "")


def ask(model, prompt, send=None, guidelines=False):
    P_SYSTEM = P.SYSTEM
    try:
        P.SYSTEM = system_prompt(guidelines)
        return P.ask(model, prompt, send=send)
    finally: P.SYSTEM = P_SYSTEM


def open_count(chosen):
    """The open tokens in a sample: the fourth element of each sentence tuple (the attributes dict that
    follows it is not a token list; the header line once counted its keys)."""
    return sum(len(x[3]) for x in chosen)


def lenient_strict(lenient):
    """The gold head itself: the lenient set's first element is the gold head (`open_tokens` builds it so)."""
    return lenient[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gold", nargs="+", required=True); ap.add_argument("--systems", nargs=2, required=True, metavar="LABEL=PATH")
    ap.add_argument("--models", default=""); ap.add_argument("--n", type=int, default=20); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--min-words", type=int, default=8); ap.add_argument("--max-words", type=int, default=40)
    ap.add_argument("--out", default="works/_greek/probes/treebank_questions"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--guidelines", action="store_true", help="add the scheme's head conventions (GUIDELINES) to the system prompt; a separate row")
    ap.add_argument("--witness", metavar="CLONE", help="add the kit's translation of the passage (from the clone's <work>.<label>.xml) and keep only witnessed sentences")
    ap.add_argument("--witness-pool", metavar="CLONE", help="keep only witnessed sentences, without adding the text (the comparison rows)")
    ap.add_argument("--label", default="kit-eng1", help="the kit translation label the witness is read from (default kit-eng1, the low pass)")
    a = ap.parse_args(argv)
    clone = a.witness or a.witness_pool
    variant = ("guidelines" if a.guidelines else "bare") + ("+witness" if a.witness else ""); pool_kind = "witnessed" if clone else "all"
    systems = [tuple(x.split("=", 1)) for x in a.systems]
    pool, texts = [], {}
    for gp in a.gold:
        r = open_tokens(gp, systems)
        if r is None: print(f"no file for {os.path.basename(gp)} in a system; left out"); continue
        if clone:
            kept = []
            for x in r:
                tf = translation_file(clone, x[4].get("document_id"), a.label)
                if not tf: continue
                if tf not in texts: texts[tf] = passages(tf)
                wt = witness_for(x[4].get("subdoc"), texts[tf])
                if wt: kept.append(x[:4] + ({**x[4], "witness": wt},))
            if not kept: print(f"no kit translation ({a.label}) for {os.path.basename(gp)} in the clone; left out"); continue
            r = kept
        pool += [x for x in r if a.min_words <= sum(1 for w in x[2] if not P.is_punct(w)) <= a.max_words]
    rng = random.Random(a.seed); chosen = rng.sample(pool, min(a.n, len(pool)))
    n_open = open_count(chosen)
    print(f"{len(pool)} eligible sentences with an open head in {len(a.gold)} file(s) (pool: {pool_kind}); asking {len(chosen)} (seed {a.seed}), {n_open} open tokens")
    wit = lambda attrs: attrs.get("witness") if a.witness else None
    if a.dry_run or not a.models:
        for doc, sid, ws, opens, attrs in chosen[:2]: print(f"\n{doc} sentence {sid}\n{prompt_for(ws, opens, wit(attrs))}\n  gold: {[(t, l) for t, _, _, l in opens]}")
        return 0
    label = " / ".join(l for l, _ in systems); run = dt.datetime.now().strftime("%Y-%m-%d %H:%M"); rows_out = []
    with open(os.path.join(a.out, "raw.jsonl"), "a") as raw:
        for model in [m.strip() for m in a.models.split(",") if m.strip()]:
            r = dict(model=model, systems=label, prompt=variant, pool=pool_kind, sentences=len(chosen), tokens=0, right=0, lenient=0, a_right=0, b_right=0, a_lenient=0, b_lenient=0,
                     neither=0, invalid=0, secs=0.0, calls=0, cut=0, retried=0, when=run, seed=a.seed)
            for doc, sid, ws, opens, attrs in chosen:
                prompt = prompt_for(ws, opens, wit(attrs))
                try: text, secs, cut, retried = ask(model, prompt, guidelines=a.guidelines)
                except Exception as e: text, secs, cut, retried = f"ERROR {e}", 0.0, False, False
                choices = parse_choices(text) if not text.startswith("ERROR") else {}
                r["secs"] += secs; r["calls"] += 1; r["cut"] += int(cut); r["retried"] += int(retried)
                for tid, ca, cb, lenient in opens:
                    gold = lenient_strict(lenient); c = choices.get(tid); valid = c in (ca, cb)
                    r["tokens"] += 1; r["right"] += int(valid and c == gold); r["lenient"] += int(valid and c in lenient)
                    r["a_right"] += int(ca == gold); r["b_right"] += int(cb == gold); r["a_lenient"] += int(ca in lenient); r["b_lenient"] += int(cb in lenient)
                    r["neither"] += int(gold not in (ca, cb)); r["invalid"] += int(not valid)
                raw.write(json.dumps({"run": run, "probe": "adjudicate", "model": model, "doc": doc, "sentence": sid, "systems": label, "prompt": variant, "pool": pool_kind,
                                      "opens": opens, "answer": text, "choices": choices, "cut_off": cut, "retried": retried, "secs": round(secs, 2)}, ensure_ascii=False) + "\n")
            print(f"{model} ({variant}): {r['right']}/{r['tokens']} right ({r['lenient']} lenient), {label.split(' / ')[0]} {r['a_right']} ({r['a_lenient']}), {label.split(' / ')[1]} {r['b_right']} ({r['b_lenient']}), "
                  f"neither {r['neither']}, invalid {r['invalid']}, {r['cut']} cut off, {r['retried']} retried; {r['secs'] / max(1, r['calls']):.1f} s/call")
            rows_out.append(r)
    state = P.load_state(a.out); state.setdefault("adjudication", [])
    key = lambda r: (r["model"], r["systems"], r.get("prompt", "bare"), r.get("pool", "all"))
    done = {key(r) for r in rows_out}            # current state: a new run of a model on the same pair, prompt and pool replaces its row
    state["adjudication"] = [r for r in state["adjudication"] if key(r) not in done] + rows_out
    print("written", P.save_state(a.out, state))
    return 0


if __name__ == "__main__": sys.exit(main())
