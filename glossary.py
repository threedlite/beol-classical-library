"""Model-built glossary: the kit decides a work's terminology itself.

  1. discovery  every drafting model reads samples spread across the whole work and lists
                technical terms, offices/institutions, recurring formulas and proper names
                (exactly as written in the source)
  2. selection  a candidate is kept if it recurs in the source and enough models proposed
                it; words found in most chunks (function words) are dropped
  3. rendering  every model proposes one rendering per term from real contexts in the
                work; a rendering at least two models agree on wins, otherwise the synthesis
                model adjudicates among the proposals
  4. critic     every model checks every decided entry against its passages (meaning, kind,
                transliteration convention of the language); a majority objection sends it
                back to adjudication with the critics' comments
  5. collisions distinct terms that ended up with the same rendering are re-decided together:
                distinct renderings, or confirmed synonyms
  6. dual use   names that are also ordinary words (الحسن al-Ḥasan / "the good") are judged
                passage by passage; any ordinary use makes the entry advisory
  7. spelling   names are respelled in the language's transliteration convention; a respelling
                is accepted only if it is the same name (same letters ignoring diacritics)
  8. feedback   after the first review round, entries the reviewers repeatedly object to
                are re-adjudicated with the objections (kit.glossary_feedback)
  9. modes      hard (a miss goes to the reviser) unless the models judge the term to have
                several senses, or it is a single common word; formulas also get a
                two-way occurrence count

Output: <work>/glossary.tsv (what the engine reads) and glossary_build.json (every
proposal and vote, for provenance). Nobody writes renderings by hand.
"""
import collections, json, os, random, re, unicodedata

import langs
from util import read_json, write_json, write_text

TYPES = ("concept", "office", "formula", "name")
STOP_TGT = {"the", "a", "an", "of", "and", "or", "in", "on", "to", "for", "by", "with", "his", "her",
            "their", "him", "them", "be", "is", "are", "that", "this", "from", "as", "at", "its"}


def fold(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[ʿʾ'’‘`]", "", s)

def core(rendering):
    """Rendering without parenthetical additions, folded."""
    return re.sub(r"\s+", " ", re.sub(r"\([^)]*\)|\[[^\]]*\]", "", fold(rendering))).strip(" .,;:")

def stems(rendering):
    """Content-word stems that must all appear in a target text for the term to count as rendered."""
    ws = [w for w in re.findall(r"[a-z]+", core(rendering)) if w not in STOP_TGT and len(w) >= 3]
    return [w[:max(4, len(w) - 2)] if len(w) > 5 else w for w in ws]

def agree_key(rendering):
    return " ".join(sorted(stems(rendering)))

_PLACEHOLDER = re.compile(r"^\W*(?:ambiguous|unclear|unknown|uncertain|n/?a|none|null|varies|various|context[- ]dependent|-+|\?+)\W*$", re.I)
_INSTRUCTION = re.compile(r"\b(?:render|rendered|rendering|translate|translated|occurrence|occurrences|otherwise|elsewhere|"
                          r"depending|context|when used|if used|in the sense)\b", re.I)
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2043"), "-")
MAX_RENDERING_WORDS = 7

def tidy_rendering(r):
    """Normalise a rendering string: NFC, typographic hyphens (U+2010–U+2013, which models
    copy from their training data) to ASCII hyphen, whitespace collapsed, outer punctuation
    dropped. The result is what the glossary stores and what conformance writes into text."""
    if not isinstance(r, str): return ""
    r = unicodedata.normalize("NFC", r).translate(_DASHES)
    return re.sub(r"\s+", " ", r).strip(" \t.,;:")

def real_rendering(r):
    """A proposal is usable only if it is an actual rendering of the term: not a placeholder
    such as "ambiguous", not an instruction a model wrote into the rendering field ("emir /
    prince; render أمير المؤمنين as Commander of the Faithful", "discourse for the first
    occurrence; hadith for the second"), not longer than a term can be, and in the target
    script only (a rendering that quotes the source term is a note, not a rendering)."""
    if not isinstance(r, str): return False
    r = tidy_rendering(r)
    if not re.search(r"[^\W\d_]", r) or _PLACEHOLDER.match(r): return False
    if ";" in r or _INSTRUCTION.search(r): return False
    if len(r.split()) > MAX_RENDERING_WORDS: return False
    if any(ch.isalpha() and not unicodedata.name(ch, "").startswith(("LATIN", "MODIFIER LETTER")) for ch in r): return False
    return True

def same_name(a, b):
    """True if two spellings are the same name: identical letters after folding diacritics,
    apostrophes/ʿ/ʾ, hyphens, spaces, case and a leading article (al-, el-, the)."""
    k = lambda x: re.sub(r"^(?:al|el|the)(?=[a-z])|[^a-z]", "",
                         re.sub(r"^(?:al|el)-|^the ", "", fold(x).strip()))
    return bool(k(a)) and k(a) == k(b)

def parse_json_list(raw):
    m = re.search(r"\[.*\]", raw or "", re.S)
    if not m: return []
    try:
        v = json.loads(m.group(0))
        return v if isinstance(v, list) else []
    except Exception:
        return []


class Builder:
    def __init__(self, w, ollama, unload):
        self.w, self.ollama, self.unload, self.L = w, ollama, unload, w.lang
        self.chunks = w.chunks()
        self.seqs = [self.L.seq(c["text"]) for c in self.chunks]
        self.state_f = f"{w.dir}/glossary_build.json"
        self.state = read_json(self.state_f) if os.path.exists(self.state_f) else {}

    def save(self):
        write_json(self.state_f, self.state, indent=1)

    # ------------------------------------------------------------- 1. discovery
    def batches(self, n_batches=24, words=700):
        random.seed(7)
        n = len(self.chunks)
        starts = sorted({int(i * n / n_batches) for i in range(n_batches)})
        out = []
        for s in starts:
            texts, wc, i = [], 0, s
            while i < n and wc < words:
                texts.append(self.chunks[i]["text"]); wc += self.chunks[i]["words"]; i += 1
            out.append("\n\n".join(texts))
        return out

    def discover(self):
        w = self.w
        SYS = (f"You are preparing the terminology list for a new translation of {w.name} from {w.SRC} into {w.TGT}. "
               f"From the passage, list: (1) technical terms and key concepts of the author's thought; "
               f"(2) titles, offices and institutions; (3) fixed formulas and set phrases (religious formulas, "
               f"invocations, blessings, recurring expressions); (4) proper names of persons, peoples, dynasties, "
               f"places and books. Copy each item exactly as written in the passage, in {w.SRC} script. "
               f"Do not list ordinary words. Output ONLY a JSON array: "
               f'[{{"term": "...", "type": "concept|office|formula|name"}}]')
        props = self.state.setdefault("proposals", {})
        bs = self.batches()
        for key, model in w.drafters.items():
            done = props.setdefault(key, {})
            todo = [i for i in range(len(bs)) if str(i) not in done]
            if not todo: continue
            w.log(f"== glossary discovery by {key} ({model}): {len(todo)} samples")
            for i in todo:
                items = parse_json_list(self.ollama(w, model, SYS, f"[{w.SRC} passage]:\n{bs[i]}"))
                done[str(i)] = [x for x in items if isinstance(x, dict) and isinstance(x.get("term"), str)]
                self.save()
            self.unload(model)

    # ------------------------------------------------------------- 2. selection
    def select(self, max_terms=90, max_names=110):
        w, L = self.w, self.L
        n_chunks = len(self.chunks)
        cand = {}
        for key, per_batch in self.state["proposals"].items():
            for items in per_batch.values():
                for x in items:
                    term = x["term"].strip()
                    tk = tuple(L.term_key(term))
                    if not tk or len(tk) > 6: continue
                    c = cand.setdefault(tk, {"forms": collections.Counter(), "types": collections.Counter(), "models": set()})
                    c["forms"][term] += 1
                    c["types"][x.get("type") if x.get("type") in TYPES else "concept"] += 1
                    c["models"].add(key)
        rows = []
        for tk, c in cand.items():
            occ = [langs.count_term(s, list(tk)) for s in self.seqs]
            freq, df = sum(occ), sum(1 for o in occ if o)
            if freq < 3 or df / n_chunks > 0.5: continue          # rare, or a function word
            nm = len(c["models"])
            if nm < 2 and freq < 15: continue
            typ = c["types"].most_common(1)[0][0]
            rows.append({"key": list(tk), "term": c["forms"].most_common(1)[0][0], "type": typ,
                         "models": nm, "freq": freq, "df": df,
                         "score": nm * 10 + min(freq, 200) ** 0.5})
        names = sorted([r for r in rows if r["type"] == "name"], key=lambda r: -r["score"])[:max_names]
        terms = sorted([r for r in rows if r["type"] != "name"], key=lambda r: -r["score"])[:max_terms]
        self.state["selected"] = terms + names
        self.save()
        w.log(f"glossary selection: {len(cand)} candidates -> {len(terms)} terms/formulas + {len(names)} names")

    # ------------------------------------------------------------- 3. rendering vote
    def contexts(self, key, k=3, width=18, name=False):
        if name:                                       # names: exact-form matching, as in the engine
            if not hasattr(self, "name_seqs"):
                self.name_seqs = [self.L.name_seq(c["text"]) for c in self.chunks]
            hits = [i for i, s in enumerate(self.name_seqs) if langs.count_term(s, key)]
        else:
            hits = [i for i, s in enumerate(self.seqs) if langs.count_term(s, key)]
        pick = [hits[int(j * len(hits) / k)] for j in range(min(k, len(hits)))]
        out = []
        for i in pick:
            toks = self.chunks[i]["text"].split()
            nk = [self.L.name_seq(t)[0] if name and self.L.name_seq(t) else self.L.keys(t) for t in toks]
            for p in range(len(toks)):
                if key[0] in nk[p]:
                    out.append(" ".join(toks[max(0, p - width): p + width])); break
        return out

    def render(self, batch=8):
        w = self.w
        SYS = (f"You are choosing the terminology for a new {w.TGT} translation of {w.name} from {w.SRC}. "
               f"For each {w.SRC} term, read the passages where it occurs and give the single {w.TGT} rendering a careful "
               f"scholarly translator should use consistently throughout the book: for a concept or office, a precise "
               f"{w.TGT} term (for a central concept of the author you may add the transliteration in parentheses); "
               f"for a formula, its complete fixed {w.TGT} rendering; for a name, the standard scholarly {w.TGT} form "
               f"or transliteration ({self.L.translit}). Decide from the meaning of the text; do not reproduce choices of any published "
               f"translation. Set ambiguous to true only if the term is used in these passages in clearly different "
               f"senses that need different renderings. Set is_term to false if, in these passages, the item is an "
               f"ordinary word or particle used in its everyday sense rather than a technical term, office, fixed "
               f"formula or proper name. Output ONLY a JSON array: "
               f'[{{"id": 1, "rendering": "...", "ambiguous": false, "is_term": true}}]')
        sel = self.state["selected"]
        votes = self.state.setdefault("votes", {})
        for key, model in w.drafters.items():
            mv = votes.setdefault(key, {})
            todo = [i for i in range(len(sel)) if str(i) not in mv]
            if not todo: continue
            w.log(f"== glossary rendering by {key} ({model}): {len(todo)} terms")
            for b in range(0, len(todo), batch):
                ids = todo[b:b + batch]
                blocks = []
                for n, i in enumerate(ids, 1):
                    r = sel[i]
                    ctx = "\n".join(f"   - …{c}…" for c in self.contexts(r["key"]))
                    blocks.append(f"{n}. term: {r['term']}  (type: {r['type']})\n{ctx}")
                res = parse_json_list(self.ollama(w, model, SYS, "\n\n".join(blocks)))
                got = {}
                for x in res:
                    if isinstance(x, dict) and isinstance(x.get("rendering"), str):
                        try: got[int(x.get("id"))] = x
                        except Exception: pass
                for n, i in enumerate(ids, 1):
                    x = got.get(n, {})
                    mv[str(i)] = {"rendering": (x.get("rendering") or "").strip(), "ambiguous": bool(x.get("ambiguous")),
                                  "is_term": x.get("is_term", True) is not False}
                self.save()
            self.unload(model)

    def decide(self):
        w = self.w
        sel, votes = self.state["selected"], self.state["votes"]
        dec = self.state.setdefault("decisions", {})
        SYS = (f"You are deciding one terminology choice for a new {w.TGT} translation of {w.name}. You receive a "
               f"{w.SRC} term, passages where it occurs, and renderings proposed by independent translators. Choose the "
               f"rendering that best fits the meaning in these passages, or write a better one if none fits. "
               f"For names: {self.L.translit} "
               f'Output ONLY JSON: {{"rendering": "..."}}')
        need = []
        for i, r in enumerate(sel):
            if str(i) in dec: continue
            props = [votes[k][str(i)] for k in w.drafters if real_rendering(votes.get(k, {}).get(str(i), {}).get("rendering"))]
            if not props: dec[str(i)] = {"rendering": "", "how": "no proposals"}; continue
            if sum(not p.get("is_term", True) for p in props) * 2 > len(props):
                dec[str(i)] = {"rendering": "", "how": "dropped: majority judged it an ordinary word"}; continue
            groups = collections.defaultdict(list)
            for p in props: groups[agree_key(p["rendering"])].append(p)
            best = max(groups.values(), key=len)
            amb = sum(p["ambiguous"] for p in props) * 2 > len(props)
            if len(best) >= 2 and agree_key(best[0]["rendering"]):
                forms = collections.Counter(p["rendering"] for p in best)
                if r["type"] == "name":   # same name: prefer the most fully transliterated spelling
                    form = max(forms, key=lambda f: (sum(not ch.isascii() for ch in f), forms[f]))
                else:
                    form = forms.most_common(1)[0][0]
                dec[str(i)] = {"rendering": form, "how": f"vote {len(best)}/{len(props)}", "ambiguous": amb}
            else:
                need.append((i, props, amb))
        if need:
            w.log(f"== glossary adjudication ({w.synth}): {len(need)} terms without a majority")
            for i, props, amb in need:
                r = sel[i]
                ctx = "\n".join(f"- …{c}…" for c in self.contexts(r["key"]))
                pr = (f"Term: {r['term']} (type: {r['type']})\nPassages:\n{ctx}\nProposed renderings:\n"
                      + "\n".join(f"- {p['rendering']}" for p in props))
                m = re.search(r"\{.*\}", self.ollama(w, w.synth, SYS, pr), re.S)
                try: rend = json.loads(m.group(0)).get("rendering", "").strip() if m else ""
                except Exception: rend = ""
                dec[str(i)] = {"rendering": rend or props[0]["rendering"], "how": "adjudicated", "ambiguous": amb}
                self.save()
            self.unload(w.synth)
        self.save()

    # ------------------------------------------------------------- 4. critic
    def adjudicate(self, r, options, notes=""):
        w = self.w
        SYS = (f"You are deciding one terminology choice for a new {w.TGT} translation of {w.name}. You receive a "
               f"{w.SRC} term, passages where it occurs, and candidate renderings with reviewers' comments. Give the "
               f"single rendering that best fits the meaning in these passages; it may be one of the candidates or a "
               f"better one. For names: {self.L.translit} Output ONLY JSON: {{\"rendering\": \"...\"}}")
        ctx = "\n".join(f"- …{c}…" for c in self.contexts(r["key"]))
        pr = (f"Term: {r['term']} (type: {r['type']})\nPassages:\n{ctx}\nCandidates:\n"
              + "\n".join(f"- {o}" for o in options if o) + (f"\nReviewers' comments:\n{notes}" if notes else ""))
        m = re.search(r"\{.*\}", self.ollama(w, w.synth, SYS, pr), re.S)
        try: rend = tidy_rendering(json.loads(m.group(0)).get("rendering", "")) if m else ""
        except Exception: rend = ""
        return rend if real_rendering(rend) else ""

    def critic(self, batch=10):
        """Every model checks every decided entry; a majority objection re-adjudicates it."""
        w, sel, dec = self.w, self.state["selected"], self.state["decisions"]
        SYS = (f"You are reviewing terminology chosen for a new {w.TGT} translation of {w.name} from {w.SRC}. For each "
               f"entry, read the passages and judge whether the rendering is correct for this term in these passages: "
               f"right meaning (not a different, broader or narrower term), right kind (a name rendered as a name, an "
               f"ordinary word not treated as a name), and for names this convention: {self.L.translit} "
               f"Output ONLY a JSON array: "
               f'[{{"id": 1, "ok": true, "better": "", "why": ""}}]  (fill better and why only when ok is false)')
        crit = self.state.setdefault("critic", {})
        ids = [i for i in range(len(sel)) if real_rendering(dec.get(str(i), {}).get("rendering"))]
        for key, model in w.drafters.items():
            mc = crit.setdefault(key, {})
            todo = [i for i in ids if str(i) not in mc]
            if not todo: continue
            w.log(f"== glossary critic by {key} ({model}): {len(todo)} entries")
            for b in range(0, len(todo), batch):
                part = todo[b:b + batch]
                blocks = []
                for n, i in enumerate(part, 1):
                    r = sel[i]
                    ctx = "\n".join(f"   - …{c}…" for c in self.contexts(r["key"], k=2))
                    blocks.append(f"{n}. term: {r['term']} (type: {r['type']}) -> rendering: {dec[str(i)]['rendering']}\n{ctx}")
                got = {}
                for x in parse_json_list(self.ollama(w, model, SYS, "\n\n".join(blocks))):
                    try: got[int(x.get("id"))] = x
                    except Exception: pass
                for n, i in enumerate(part, 1):
                    x = got.get(n, {})
                    mc[str(i)] = {"ok": x.get("ok", True) is not False,
                                  "better": (x.get("better") or "").strip(), "why": (x.get("why") or "").strip()}
                self.save()
            self.unload(model)
        redo = []
        for i in ids:
            vs = [crit[k][str(i)] for k in w.drafters if str(i) in crit.get(k, {})]
            if vs and sum(not v["ok"] for v in vs) * 2 > len(vs) and not dec[str(i)].get("criticized"):
                redo.append((i, vs))
        if redo:
            w.log(f"== glossary re-adjudication after critic ({w.synth}): {len(redo)} entries")
            for i, vs in redo:
                old = dec[str(i)]["rendering"]
                notes = "\n".join(f"- {v['why']}" + (f" (suggests: {v['better']})" if v["better"] else "")
                                  for v in vs if not v["ok"])
                new = self.adjudicate(sel[i], [old] + [v["better"] for v in vs if v["better"]], notes)
                dec[str(i)].update({"rendering": new or old, "criticized": True,
                                    "how": dec[str(i)]["how"] + f"; critic {sum(not v['ok'] for v in vs)}/{len(vs)} -> re-adjudicated"})
                self.save()
            self.unload(w.synth)

    def collisions(self):
        """Distinct terms that ended up with the same rendering: make them distinct, or confirm
        they are synonyms in this work."""
        w, sel, dec = self.w, self.state["selected"], self.state["decisions"]
        done = self.state.setdefault("collisions_done", [])
        groups = collections.defaultdict(list)
        for i, r in enumerate(sel):
            d = dec.get(str(i), {})
            if r["type"] != "name" and real_rendering(d.get("rendering")):
                groups[agree_key(d["rendering"])].append(i)
        clashes = [g for k, g in groups.items() if k and len(g) > 1 and
                   len({tuple(sel[i]["key"]) for i in g}) > 1 and sorted(g) not in done]
        if not clashes: return
        SYS = (f"You are checking terminology for a new {w.TGT} translation of {w.name}. Several different {w.SRC} terms "
               f"received the same {w.TGT} rendering. Read the passages. If the author uses them as distinct concepts, "
               f"give each a distinct, precise rendering; if they are true synonyms in this work, keep the shared "
               f"rendering for each. Output ONLY a JSON array: [{{\"id\": 1, \"rendering\": \"...\"}}]")
        w.log(f"== glossary collisions ({w.synth}): {len(clashes)} groups")
        for g in clashes:
            blocks = []
            for n, i in enumerate(g, 1):
                ctx = "\n".join(f"   - …{c}…" for c in self.contexts(sel[i]["key"], k=2))
                blocks.append(f"{n}. term: {sel[i]['term']} -> current rendering: {dec[str(i)]['rendering']}\n{ctx}")
            res = {}
            for x in parse_json_list(self.ollama(w, w.synth, SYS, "\n\n".join(blocks))):
                try: res[int(x.get("id"))] = x.get("rendering", "")
                except Exception: pass
            for n, i in enumerate(g, 1):
                new = res.get(n, "")
                if real_rendering(new) and new != dec[str(i)]["rendering"]:
                    dec[str(i)].update({"rendering": new.strip(), "how": dec[str(i)]["how"] + "; collision resolved"})
            done.append(sorted(g)); self.save()
        self.unload(w.synth)

    def dual_use(self, batch=5, k=6):
        """Names that are also ordinary words in this work (الحسن: al-Ḥasan / "the good";
        المهدي: al-Mahdī / "the guided one"): the models judge, passage by passage, whether
        the item is the name. Any ordinary use by majority makes the entry advisory (soft),
        so the engine never forces the name onto the common word."""
        w, sel, dec = self.w, self.state["selected"], self.state["decisions"]
        SYS = (f"You are checking proper names for a new {w.TGT} translation of {w.name} from {w.SRC}. For each item you "
               f"get several passages where its written form occurs. For each passage decide whether the form is used "
               f"there as the proper name (true) or as an ordinary word, e.g. an adjective, noun or verb (false). "
               f'Output ONLY a JSON array: [{{"id": 1, "uses": [true, false, ...]}}] with one value per passage, in order.')
        du = self.state.setdefault("dual_use", {})
        ids = [i for i, r in enumerate(sel) if r["type"] == "name" and real_rendering(dec.get(str(i), {}).get("rendering"))]
        ctxs = {i: self.contexts(self.L.name_key(sel[i]["term"]), k=k, name=True) for i in ids}
        for key, model in w.drafters.items():
            md = du.setdefault(key, {})
            todo = [i for i in ids if str(i) not in md and ctxs[i]]
            if not todo: continue
            w.log(f"== glossary dual-use check by {key} ({model}): {len(todo)} names")
            for b in range(0, len(todo), batch):
                part = todo[b:b + batch]
                blocks = []
                for n, i in enumerate(part, 1):
                    ps = "\n".join(f"   {j}. …{c}…" for j, c in enumerate(ctxs[i], 1))
                    blocks.append(f"{n}. item: {sel[i]['term']} (proposed name: {dec[str(i)]['rendering']})\n{ps}")
                got = {}
                for x in parse_json_list(self.ollama(w, model, SYS, "\n\n".join(blocks))):
                    try: got[int(x.get("id"))] = x.get("uses")
                    except Exception: pass
                for n, i in enumerate(part, 1):
                    u = got.get(n)
                    md[str(i)] = [v is not False for v in u][:len(ctxs[i])] if isinstance(u, list) else None
                self.save()
            self.unload(model)
        for i in ids:
            votes = [du[k].get(str(i)) for k in w.drafters if du.get(k, {}).get(str(i))]
            if not votes: continue
            n = min(len(v) for v in votes)
            ordinary = [j for j in range(n) if sum(not v[j] for v in votes) * 2 > len(votes)]
            dec[str(i)]["dual_use"] = bool(ordinary)
        self.save()
        w.log(f"glossary dual-use: {sum(dec[str(i)].get('dual_use', False) for i in ids)} of {len(ids)} names are also ordinary words (advisory)")

    def conventions(self, batch=20):
        """Spell every name in the language profile's transliteration convention. A rewrite is
        accepted only if it is the same name (identical letters once diacritics, apostrophes,
        hyphens, case and a leading article are ignored), so this pass changes orthography only."""
        w, sel, dec = self.w, self.state["selected"], self.state["decisions"]
        done = self.state.setdefault("conventions", {})
        ids = [i for i, r in enumerate(sel) if r["type"] == "name" and str(i) not in done
               and real_rendering(dec.get(str(i), {}).get("rendering"))]
        if not ids: return
        SYS = (f"Rewrite each name below in this spelling convention, without changing which name it is: "
               f"{self.L.translit} Keep the same words; only adjust the spelling. "
               f'Output ONLY a JSON array: [{{"id": 1, "spelling": "..."}}]')
        w.log(f"== glossary spelling convention ({w.synth}): {len(ids)} names")
        changed = 0
        for b in range(0, len(ids), batch):
            part = ids[b:b + batch]
            listing = "\n".join(f"{n}. {sel[i]['term']} -> {dec[str(i)]['rendering']}" for n, i in enumerate(part, 1))
            got = {}
            for x in parse_json_list(self.ollama(w, w.synth, SYS, listing)):
                try: got[int(x.get("id"))] = (x.get("spelling") or "").strip()
                except Exception: pass
            for n, i in enumerate(part, 1):
                old, new = dec[str(i)]["rendering"], got.get(n, "")
                ok = real_rendering(new) and same_name(old, new) and new != old
                if ok:
                    dec[str(i)].update({"rendering": new, "how": dec[str(i)]["how"] + "; spelling convention"})
                    changed += 1
                done[str(i)] = {"old": old, "proposed": new, "accepted": ok}
            self.save()
        self.unload(w.synth)
        w.log(f"glossary spelling convention: {changed} names respelled")

    # ------------------------------------------------------------- 5. write
    def write(self):
        sel, dec = self.state["selected"], self.state["decisions"]
        n_chunks = len(self.chunks)
        lines = ["# Built by the models (glossary.py); provenance in glossary_build.json. Do not hand-edit.",
                 "source\tkey\ttarget\taccept\tmode\ttype"]
        for i, r in enumerate(sel):
            d = dec.get(str(i), {})
            rend = tidy_rendering(d.get("rendering", ""))
            if not rend or not stems(rend) or not real_rendering(rend): continue
            common_word = len(r["key"]) == 1 and r["df"] / n_chunks > 0.25
            # dual use only for single-word names: a multi-word name (بني العبّاس) is not an
            # ordinary phrase, and model judgments on those were over-cautious
            dual = d.get("dual_use") and len(r["key"]) == 1
            mode = "soft" if (d.get("ambiguous") or common_word or dual) else "hard"
            # only multi-word fixed phrases are count-checked; a one-word "formula" (e.g. a
            # particle with several uses) would force one rendering everywhere
            if r["type"] == "formula":
                mode = "count" if (mode == "hard" and len(r["key"]) >= 2) else "soft"
            lines.append("\t".join([r["term"], " ".join(r["key"]), rend.replace("\t", " "),
                                    ";".join(stems(rend)), mode, r["type"]]))
        write_text(f"{self.w.dir}/glossary.tsv", "\n".join(lines) + "\n")
        self.w.log(f"glossary written: {len(lines) - 2} entries")

    # ------------------------------------------------------------- 6. feedback from reviews
    def feedback(self, objections):
        """objections: {term: [issue lines]} gathered from the round-0 reviews. Each entry is
        re-adjudicated with the objections as comments, and in every case becomes advisory
        (soft): the reviewers have shown that the models do not agree on one rendering for
        this term, so no rendering of it is forced from here on. If the adjudicator gives a
        different rendering, that is what the prompts now recommend; if it keeps the old one,
        the old one is recommended. An entry is re-decided at most once."""
        w, sel, dec = self.w, self.state["selected"], self.state["decisions"]
        fb = self.state.setdefault("feedback", {})
        by_term = {r["term"]: i for i, r in enumerate(sel)}
        changed = 0
        for term, lines in objections.items():
            i = by_term.get(term)
            if i is None or str(i) in fb: continue
            old = dec[str(i)]["rendering"]
            new = self.adjudicate(sel[i], [old],
                                  f"Independent reviewers of the translation objected to \"{old}\" in several passages:\n"
                                  + "\n".join(f"- {l[:300]}" for l in lines[:6])
                                  + "\nIf their reasons hold in the passages above, you must give a different rendering "
                                    "that fits the term's use across the work; keep the current one only if the "
                                    "objections are mistaken.")
            if new and agree_key(new) != agree_key(old):
                dec[str(i)].update({"rendering": new, "ambiguous": True,
                                    "how": dec[str(i)]["how"] + f"; review feedback -> {new} (advisory)"})
            else:
                dec[str(i)].update({"ambiguous": True, "how": dec[str(i)]["how"] + "; review feedback -> advisory"})
            fb[str(i)] = {"objections": len(lines), "old": old, "new": dec[str(i)]["rendering"], "mode": "soft"}
            changed += 1; self.save()
        if changed:
            self.unload(w.synth); self.write()
        return changed

    def build(self):
        self.discover(); self.select(); self.render(); self.decide()
        self.critic(); self.collisions(); self.dual_use(); self.conventions(); self.write()
