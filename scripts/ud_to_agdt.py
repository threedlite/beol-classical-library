"""Universal Dependencies trees -> Ancient Greek Dependency Treebank (AGDT 2.1) shape, for scoring a
UD-convention parser (pyaegean's `grc-joint`) against the Perseus gold.

The two schemes attach function words in opposite directions; a head figure taken without this
conversion counts every prepositional phrase, coordination, copula and subordinator as an error of
convention, not of parsing. The rules below are the structural half of the UD Perseus conversion,
run backwards; each is a shape with no word list:

1. preposition (`case`): UD hangs it under its noun; AGDT makes it the noun's head (`AuxP`) and the
   noun takes the phrase's relation.
2. coordination (`cc` + `conj`): UD hangs the conjunction and later conjuncts under the first
   conjunct; AGDT makes the (last) conjunction the head (`COORD`) of every conjunct, each marked
   `_CO`; an earlier conjunction in the same group becomes `AuxY`. A group with no conjunction is
   left as UD has it (AGDT uses a punctuation node; without one there is nothing to promote).
3. copula (`cop`): UD hangs the copula under the predicate nominal; AGDT makes the copula the
   clause head and the nominal its `PNOM`; the nominal's clause-level dependants (subject, adverbs,
   punctuation, markers) move to the copula and its own modifiers stay.
4. subordinator (`mark`): UD hangs it under the clause's verb; AGDT makes it the clause head
   (`AuxC`) and the verb takes the clause's relation.
5. every other relation is renamed by `RELATION` (UD label -> AGDT relation); `root` -> `PRED`;
   punctuation by its form (`AuxK` final, `AuxX` comma, `AuxG` other).

Known lossy cases, left for the measurement: a conjunction coordinating clauses that UD already
attaches at the clause level, a coordinated preposition phrase, nested copulas. Words are dicts with
string `id`, `head`, `relation`, `form` (the probe's shape); heads name ids, "0" is the root.
"""
import re

RELATION = {"root": "PRED", "nsubj": "SBJ", "csubj": "SBJ", "obj": "OBJ", "iobj": "OBJ", "ccomp": "OBJ", "xcomp": "OBJ",
            "obl": "ADV", "advmod": "ADV", "advcl": "ADV", "amod": "ATR", "det": "ATR", "nmod": "ATR", "nummod": "ATR",
            "acl": "ATR", "flat": "ATR", "compound": "ATR", "appos": "APOS", "vocative": "ExD", "dislocated": "ExD",
            "parataxis": "ExD", "orphan": "ExD", "discourse": "AuxY", "fixed": "AuxY", "expl": "AuxY", "cc": "AuxY",
            "aux": "AuxV", "dep": "ExD", "case": "AuxP", "mark": "AuxC", "cop": "PNOM", "conj": "ExD", "punct": "AuxG"}
NOMINAL_INTERNAL = {"det", "amod", "nmod", "nummod", "acl", "flat", "fixed", "compound", "case", "appos"}   # stay with a demoted predicate nominal (rule 3)
UD_LABEL = re.compile(r"^[a-z]+(:[a-z]+)?$")


def is_ud(words):
    """A tree whose relations are all lowercase UD labels (AGDT relations carry capitals)."""
    rels = [w.get("relation") or "" for w in words if w.get("relation")]
    return bool(rels) and all(UD_LABEL.match(r) for r in rels)


def base(rel): return (rel or "").split(":")[0]


def punct_relation(form):
    if form in (",", "·", ";", ":"): return "AuxX"
    if form in (".", "?", "!", ";"): return "AuxK"
    return "AuxG"


def convert(words):
    """New list of word dicts with AGDT heads and relations; the input is not changed."""
    ws = [dict(w) for w in words]
    byid = {w["id"]: w for w in ws}
    rel = {w["id"]: base(w.get("relation")) for w in ws}
    head = {w["id"]: w.get("head") or "0" for w in ws}
    children = lambda h: [w["id"] for w in ws if head[w["id"]] == h]
    co = set(); auxy = set()
    # rule 2: coordination, innermost first (a conjunct may itself head a coordination)
    for first in [w["id"] for w in ws]:
        conjs = [c for c in children(first) if rel[c] == "conj"]
        if not conjs: continue
        ccs = [c for c in children(first) if rel[c] == "cc"]
        ccs += [c for cj in conjs for c in children(cj) if rel[c] == "cc"]          # UD may hang the conjunction under the later conjunct
        if not ccs: continue
        ccs.sort(key=lambda i: int(i)); coord = ccs[-1]
        head[coord] = head[first]; rel[coord] = "COORD"
        for c in ccs[:-1]: head[c] = coord; auxy.add(c)
        for m in [first] + conjs: head[m] = coord; co.add(m)
        for cj in conjs: rel[cj] = rel[first]                                     # the conjuncts share the first one's relation
    # rule 3: copula
    for cop in [w["id"] for w in ws if rel[w["id"]] == "cop"]:
        nom = head[cop]
        if nom == "0" or nom not in byid: continue
        head[cop] = head[nom]; rel[cop] = rel[nom]
        if nom in co: co.discard(nom); co.add(cop)
        head[nom] = cop; rel[nom] = "PNOM"
        for c in children(nom):
            if c != cop and rel[c] not in NOMINAL_INTERNAL: head[c] = cop
    # rules 1 and 4: a function word takes its head's place
    for tag, new in (("case", "AuxP"), ("mark", "AuxC")):
        for f in [w["id"] for w in ws if rel[w["id"]] == tag]:
            n = head[f]
            if n == "0" or n not in byid: continue
            head[f] = head[n]; rel[f] = new
            if n in co: co.discard(n); co.add(f)
            head[n] = f
    for w in ws:
        i = w["id"]; r = rel[i]
        if r == "punct": out = punct_relation(w.get("form", ""))
        elif r in ("COORD", "AuxP", "AuxC", "PNOM"): out = r
        elif i in auxy: out = "AuxY"
        else: out = RELATION.get(r, r)
        if i in co: out += "_CO"
        w["head"] = head[i]; w["relation"] = out
    return ws
