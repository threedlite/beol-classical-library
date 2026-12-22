#!/usr/bin/env python3
"""
Catalogue of Greek works without an English translation in the local Perseus and First1K
clones (GREEK_PLAN.md section 2). Reads the clones on disk, never the network, never writes
into them. Word counts follow the fetch adapter's text rule (sources.author_text): what the
editor deleted or the apparatus says is not the author's text, so the queue's input check and
the catalogue count the same words.

  catalog.py [--perseus PATH] [--first1k PATH] [--pta PATH] [--out works/_greek/candidates.tsv]

Rules (in order): start set = works whose __cts__.xml says grc, with a *-grc* file and no
*-eng* file; a First1K work whose ID has English in Perseus is not a gap; a work in both
repos is kept once (the longer text); several Greek files of one work are volumes (text
overlap under 5%: all used) or alternative editions (50% or more: the longest used, the others
listed in `alternatives` for the queue to fall back on when the longest fails its input checks) or, between
the two, volumes when their top-level references are disjoint (all used) and otherwise
flagged `review`; the kit's own exports (`*.kit-*.xml`) are not an existing English
translation; the same work ID under two textgroups with the same title is a duplicate;
`--with-english` (the OGA coverage pass, the user's decision 2026-12-14) keeps the works the
English rules would drop as rows of their own wave (8, after every gap wave) with `free_english`
saying where the English is, so a queue that has finished the gap works goes on to every other
Greek work of its set at low and the set is complete and aligned to the treebank sentences; the
other rules (a Greek file, the longer text of two repos, duplicates, Latin share, licence) hold
for them too, and the existing English is never read: it is noted, not an input;
over 5% Latin-script words quarantines a work; editions after 1929 get a rights flag; and
each row carries the structure counts the adapter and the genre tag depend on. Tier, wave
and batch follow sections 3.1–3.3 (a batch never mixes repos); `free_english`, `status`,
`reason`, `effort` and `hours` are left for the user and the queue and are carried over by URN
when the TSV is re-run, e.g. after the user pulls either clone.

The Patristic Text Archive (`--pta`, repo `pta`, GREEK_PLAN.md section 10; not read unless given) is
scanned by the same rules with these additions: only its Greek editions are rows (the Syriac, Armenian,
Latin and Slavonic versions wait for decision D18); its manuscript transcriptions (`pta-Ms*`) carry no
`-grc` and are never files of a row; a `*Bibex*` file is a second edition of the same work and goes
through rule 3 like any pair; a work whose `TLG:` identifier names a work of the other two clones is
not translated twice (English there: not a gap; Greek there: quarantined "translated there", decided
afresh each build); a work with a PTA English translation is a `deferred` row (`free_english`), not a
gap; each row carries the source file's `licence`, and a licence that forbids commercial use or derivatives quarantines
the row for the user's review (the exporter would write CC BY-NC-SA 4.0 for a non-commercial source and refuses a
no-derivatives one; whether such output belongs in the product is the user's call). PTA Greek is tier 1, wave 7, after the First1K waves.
"""
import argparse, collections, csv, hashlib, os, re, sys, unicodedata
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import langs, sources

TEI = "{http://www.tei-c.org/ns/1.0}"
TI = "{http://chs.harvard.edu/xmlns/cts}"
HOME = os.path.expanduser("~")
COUNTED = ["l", "sp", "note", "lb", "del", "add", "gap", "foreign", "quote", "seg", "app", "p", "head", "milestone"]
LATIN = re.compile(r"[A-Za-z]{2,}")
KIT_EDITION = re.compile(r"\.kit-[^.]*\.xml$")      # tlg0562.tlg001.kit-eng1.xml, …kit-eng1-high.xml
ENTRY_TITLE = re.compile(r"scholia|lexic|lexikon|suda|harpocrat|etymolog|catena|glossa|onomast|epitome lexic", re.I)
COMMENT_TITLE = re.compile(r"^in |commentar|exegesis|paraphras|enarratio|explanatio|expositio|ὑπόμνημα", re.I)
FRAGMENT_TITLE = re.compile(r"fragment|testimon|reliquiae", re.I)

# Named authors of GREEK_PLAN.md 3.1/3.3: textgroup -> (tier, wave). Everything else is
# placed by repo and genre (see place()).
PLACED = {
    "tlg0562": (2, 1), "tlg0532": (2, 1), "tlg0554": (2, 1), "tlg2003": (1, 1),
    "tlg0284": (1, 2), "tlg0638": (1, 2), "tlg0545": (1, 2), "tlg0081": (1, 2), "tlg0019": (1, 2),
    "tlg4029": (2, 3), "tlg0385": (2, 3), "tlg0060": (2, 3), "tlg0555": (2, 3), "tlg2040": (2, 3),
    "tlg2018": (2, 3), "tlg0074": (2, 3), "tlg0612": (2, 3), "tlg0363": (2, 3), "tlg2934": (2, 3),
    "tlg2046": (3, 4), "tlg0001": (3, 4), "tlg7000": (3, 4), "tlg0533": (3, 4), "tlg0035": (3, 4),
    "tlg0036": (3, 4), "tlg0024": (3, 4), "tlg2045": (3, 4),
    "tlg2200": (1, 5), "tlg2001": (1, 5), "tlg0057": (1, 5), "tlg3135": (1, 5), "tlg2021": (1, 5),
    "tlg4090": (1, 5), "tlg2042": (1, 5), "tlg0093": (1, 5), "tlg0627": (1, 5), "tlg2000": (1, 5),
    "tlg4013": (4, 6), "tlg0732": (4, 6), "tlg4015": (4, 6), "tlg4031": (4, 6), "tlg4016": (4, 6), "tlg4018": (4, 6),
    "tlg5026": (5, 6), "tlg5023": (5, 6), "tlg9010": (5, 6), "tlg1389": (5, 6), "tlg4102": (5, 6),
}
DEFERRED = {"tlg0527", "tlg0087", "tlg0552"}        # Septuaginta, Aelius Herodianus, Archimedes
BATCH_CAP, BATCH_MAX = 400_000, 500_000


def norm_words(text):
    t = unicodedata.normalize("NFD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).replace("ς", "σ")
    return langs._GWORD.findall(t)


def shingles(words, k=4):
    return {" ".join(words[i:i + k]) for i in range(max(0, len(words) - k + 1))}


def overlap(a, b):
    """Share of the smaller file's 4-word shingles that occur in the larger (section 2, rule 3)."""
    sa, sb = shingles(a), shingles(b)
    if len(sa) > len(sb): sa, sb = sb, sa
    return len(sa & sb) / max(1, len(sa))


def read_file(path):
    """Parse one Greek edition file: text words, element counts and structure flags."""
    root = ET.parse(path).getroot()
    body = root.find(f"{TEI}text/{TEI}body")
    if body is None: body = root
    counts = collections.Counter()
    for el in body.iter():
        tag = el.tag.split("}")[-1]
        if tag in COUNTED: counts[tag] += 1
    textparts = sum(1 for d in body.iter(f"{TEI}div") if d.get("type") == "textpart")
    tops = top_references(body)
    text = sources.author_text(path)                 # the words the fetch delivers, no more
    greek = norm_words(text)                         # normalised, for the overlap shingles
    latin = LATIN.findall(text)
    pats = sources.cts_patterns(root)                  # the declared levels, extended by numbered divisions nested under the declared leaves
    levels = [re.sub(r"\s+", "", (c.get("n") or c.get("matchPattern") or "")) for c in pats]
    depth = len(pats)
    sd = root.find(f".//{TEI}sourceDesc")
    edition = re.sub(r"\s+", " ", " ".join(sd.itertext())).strip()[:200] if sd is not None else ""
    years = [int(y) for y in re.findall(r"\b(1[5-9]\d\d|20[0-2]\d)\b", edition)]
    h = hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]
    lic = root.find(f".//{TEI}availability/{TEI}licence")
    licence = ((lic.get("target") or lic.text or "").strip() if lic is not None else "")
    return {"path": path, "licence": licence, "words": greek, "n": len(sources.GREEK_WORD.findall(text)), "latin": len(latin), "counts": counts,
            "textparts": textparts, "tops": tops, "depth": depth, "levels": levels, "edition": edition,
            "year": max(years) if years else None, "sha": h}


def scan(repo, name):
    """All works of one clone with their metadata; the gap filter is applied later."""
    out = {}
    data = os.path.join(repo, "data")
    if not os.path.isdir(data): return out
    for tg in sorted(os.listdir(data)):
        tgd = os.path.join(data, tg)
        if not os.path.isdir(tgd): continue
        author = ""
        try:
            g = ET.parse(os.path.join(tgd, "__cts__.xml")).getroot()
            author = (g.findtext(f"{TI}groupname") or "").strip()
        except (OSError, ET.ParseError): pass
        for wk in sorted(os.listdir(tgd)):
            wd = os.path.join(tgd, wk)
            cts = os.path.join(wd, "__cts__.xml")
            if not os.path.isdir(wd) or not os.path.exists(cts): continue
            try: w = ET.parse(cts).getroot()
            except ET.ParseError: continue
            # a group without its __cts__.xml (one PTA directory): the work's own creator names the author
            wauthor = author or " ".join((w.findtext(f".//{{http://purl.org/dc/elements/1.1/}}creator") or "").split())
            files = sorted(f for f in os.listdir(wd) if f.endswith(".xml") and f != "__cts__.xml")
            grc = [f for f in files if "-grc" in f]
            # the kit's own exports (edition label `kit-…`) are not an existing English translation:
            # a work stays in the catalogue after the queue has translated it
            eng = [f for f in files if "-eng" in f and not KIT_EDITION.search(f)]
            ids = [i.text.split(":", 1)[1].strip() for i in w.iter("{http://purl.org/dc/elements/1.1/}identifier") if (i.text or "").startswith("TLG:")]
            withheld = any(f.endswith(".tracking.json") and "-eng" in f for f in os.listdir(wd))
            out[f"{tg}.{wk}"] = {
                "repo": name, "tg": tg, "work": f"{tg}.{wk}", "author": wauthor,
                "title": (w.findtext(f"{TI}title") or "").strip(),
                "lang": w.get("{http://www.w3.org/XML/1998/namespace}lang") or "",
                "edition_langs": {e.get("{http://www.w3.org/XML/1998/namespace}lang") for e in w.iter(f"{TI}edition")},
                "urn": w.get("urn") or f"urn:cts:greekLit:{tg}.{wk}",
                "grc": [os.path.join(wd, f) for f in grc], "eng": eng, "withheld": withheld, "dir": wd, "tlg": ids}
    return out


def top_references(body):
    """The `@n` values of the top-level cited divisions: the div children of the edition div (type
    "edition", or n a CTS URN), else of the body. Two files of one work whose sets are disjoint cite
    different parts of it."""
    eds = [d for d in body.iter(f"{TEI}div") if d.get("type") == "edition" or (d.get("n") or "").startswith("urn:cts:")]
    parent = eds[0] if eds else body
    return {d.get("n") for d in parent if d.tag == f"{TEI}div" and d.get("n")}


def choose_files(w):
    """Rule 3: volumes, alternatives or review; returns (used files, note, files not used). The files not
    used (the shorter alternatives, longest first) go to the row's `alternatives` column: the queue runs a
    work with the next of them when the file chosen fails its input checks (an edition whose editor's
    Latin commentary sits in the text, Crusius' Babrius, beside a clean older edition). Text overlap decides first
    (under 5% volumes, 50% or more alternatives); in the band between, files whose top-level
    references are disjoint are volumes too: the tomes of a commentary on a numbered book share its
    quotations and formulae but not its divisions. The reference test comes after the alternatives
    test because two editions of one text may name its divisions differently (a 91% pair labelled
    priora/posteriora against 1/2). Three clones, 79 works with two or more Greek files of 500 words:
    66 alternatives (59 sharing references, 7 without top-level references, 1 with renamed ones),
    2 volumes under 5% with disjoint references, 1 under 5% with shared ones (two texts under one
    numbering), 8 review pairs sharing references, 1 review triple with disjoint ones (a psalm
    commentary in three tomes, 4–5%)."""
    infos = [read_file(p) for p in w["grc"]]
    infos.sort(key=lambda i: -i["n"])
    used, note = _choose(infos)
    return used, note, [i for i in infos if i not in used]


def _choose(infos):
    if len(infos) == 1: return infos, ""
    if any(i["n"] < 500 for i in infos): return infos[:1], "review: a file under 500 words"
    scores = [overlap(infos[0]["words"], i["words"]) for i in infos[1:]]
    hi, lo = max(scores), min(scores)
    if hi < 0.05: return infos, f"volumes ({len(infos)} files, overlap {hi:.0%})"
    if lo >= 0.5: return infos[:1], f"alternatives (longest used; overlap {lo:.0%}–{hi:.0%})"
    tops = [i["tops"] for i in infos]
    if all(tops) and all(not (a & b) for k, a in enumerate(tops) for b in tops[k + 1:]):
        return infos, f"volumes by reference ({len(infos)} files, disjoint top-level references, overlap {lo:.0%}–{hi:.0%})"
    return infos[:1], f"review: overlap {lo:.0%}–{hi:.0%} (longest used)"


def genre(w, info):
    c = info["counts"]; t = w["title"]
    if ENTRY_TITLE.search(t): return "entries"
    if COMMENT_TITLE.search(t): return "commentary"
    if FRAGMENT_TITLE.search(t): return "fragments"
    if c["sp"] >= 20: return "drama"
    if c["l"] > 2 * max(1, c["p"]): return "verse"
    return "prose"


def place(w, g):
    if w["tg"] in DEFERRED or g == "fragments": return ("", "deferred")
    if w["repo"] == "pta": return (1, 7)                 # late-antique sermon, exegesis and letters without free English: tier 1, after the First1K waves
    if w["tg"] in PLACED: return PLACED[w["tg"]]
    if g == "entries": return (5, 6)
    if g == "commentary": return (4, 6)
    if g == "verse": return (3, 4)
    if g == "drama": return (1, 2)
    return (2, 3) if w["repo"] == "perseus" else (1, 5)


DROPPED = collections.Counter()      # why a work directory is not a row (for the reconciliation with section 1)


COVERAGE_WAVE = 8          # `--with-english`: works with an English translation in the set, after every gap wave


def build(perseus, first1k, pta=None, with_english=False):
    P, F = scan(perseus, "perseus"), scan(first1k, "first1k")
    T = scan(pta, "pta") if pta else {}
    DROPPED.clear()
    rows = []
    for repo, works in (("perseus", P), ("first1k", F), ("pta", T)):
        for wid, w in sorted(works.items()):
            if "grc" not in (w["lang"],) and "grc" not in w["edition_langs"]: DROPPED[f"{repo}: not Greek"] += 1; continue
            if not w["grc"]: DROPPED[f"{repo}: no Greek file"] += 1; continue
            english = ""                                     # where the set holds an English translation of the work
            if w["eng"] and repo != "pta":
                if not with_english: DROPPED[f"{repo}: has English"] += 1; continue
                english = f"English in {repo}"
            if repo == "first1k" and wid in P and P[wid]["eng"]:
                if not with_english: DROPPED["first1k: English in Perseus (rule 2)"] += 1; continue
                english = english or "English in perseus"
            if repo == "pta":                                # the same work in Perseus or First1K, by its TLG identifier
                other = [(r, t) for t in w["tlg"] for r, S in (("perseus", P), ("first1k", F)) if t in S]
                if any(S[t]["eng"] for (r, t) in other for S in [P if r == "perseus" else F]):
                    if not with_english: DROPPED["pta: English in perseus or first1k (rule 2)"] += 1; continue
                    english = "English in perseus or first1k"
                w["also"] = other[0] if other else None
            w["english"] = english
            files, note, alts = choose_files(w)
            info = {"n": sum(i["n"] for i in files), "latin": sum(i["latin"] for i in files),
                    "alternatives": [(os.path.basename(i["path"]), i["n"], i["sha"]) for i in alts],
                    "counts": sum((i["counts"] for i in files), collections.Counter()),
                    "textparts": sum(i["textparts"] for i in files), "depth": max(i["depth"] for i in files),
                    "levels": files[0]["levels"], "edition": files[0]["edition"], "year": files[0]["year"], "licence": files[0]["licence"],
                    "files": [(os.path.basename(i["path"]), i["n"], i["sha"]) for i in files],
                    "hash": hashlib.sha256(" ".join(" ".join(i["words"][:5000]) for i in files).encode()).hexdigest()[:16]}
            if not info["n"]: DROPPED[f"{repo}: no Greek words"] += 1; continue
            rows.append((w, info, note))
    # rule 4: both repos have Greek -> keep the longer text; a gap copy (no English beside it) before a
    # coverage copy (--with-english), so a work already a gap row keeps its text and batch
    byid = collections.defaultdict(list)
    for r in rows: byid[r[0]["work"]].append(r)
    kept = []
    for wid, rs in byid.items():
        rs.sort(key=lambda r: (bool(r[0].get("english")), -r[1]["n"]))
        if len(rs) > 1:
            DROPPED[f"{rs[1][0]['repo']}: Greek in both repos, shorter text (rule 4)"] += 1
            rs[0] = (rs[0][0], rs[0][1], (rs[0][2] + "; " if rs[0][2] else "") + f"also in {rs[1][0]['repo']} ({rs[1][1]['n']} words; longer text used)")
        kept.append(rs[0])
    # rule 5: same work number and title under two textgroups, with high text overlap -> once
    seen = {}
    for r in sorted(kept, key=lambda r: -r[1]["n"]):
        key = (r[0]["work"].split(".")[1], norm_title(r[0]["title"]))
        if key in seen and r[1]["hash"] == seen[key][1]["hash"]:
            r[0]["dup_of"] = seen[key][0]["urn"]
        else: seen.setdefault(key, r)
    out = []
    for w, info, note in kept:
        if w.get("dup_of"): DROPPED[f"{w['repo']}: duplicate of another textgroup's work (rule 5)"] += 1; continue
        g = genre(w, info)
        tier, wave = place(w, g)
        status, reason = "", ""
        if info["latin"] > 0.05 * max(1, info["n"]):
            status, reason = "quarantine", f"{info['latin'] / max(1, info['n']):.0%} Latin-script words"
        elif w.get("also"):
            status, reason = "quarantine", f"Greek in {w['also'][0]} ({w['also'][1]}): translated there"
        elif re.search(r"-n[cd]\b", info["licence"], re.I):       # a CC licence element NC or ND in the licence URL
            status, reason = "quarantine", f"licence review: {info['licence']}"
        rights = "review" if (info["year"] or 0) > 1929 else ""
        free = w.get("english") or ("PTA English translation" if w["eng"] else "")
        if free and wave != "deferred":                       # an English translation in the set: a coverage row (--with-english) or deferred
            if with_english: wave = COVERAGE_WAVE
            else: tier, wave = "", "deferred"
        dep = w["title"][3:] if re.match(r"^in ", w["title"], re.I) else ""
        out.append({
            "urn": w["urn"], "repo": w["repo"], "textgroup": w["tg"], "author": w["author"], "title": w["title"],
            "language": "grc", "genre": g, "greek_words": info["n"], "latin_words": info["latin"],
            "files": ";".join(f"{f}:{n}:{h}" for f, n, h in info["files"]),
            "alternatives": ";".join(f"{f}:{n}:{h}" for f, n, h in info["alternatives"]),
            "edition": info["edition"], "edition_year": info["year"] or "", "rights": rights, "licence": info["licence"],
            "withheld_english": "yes" if w["withheld"] else "", "depends_on": dep, "overlap": note,
            "textparts": info["textparts"], "cite_depth": info["depth"], "levels": "/".join(info["levels"]),
            **{f"n_{k}": info["counts"][k] for k in COUNTED},
            "tier": tier, "wave": wave, "batch": "", "rank": "", "free_english": free, "status": status, "reason": reason})
    assign_batches(out)
    return out


def norm_title(t): return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", t.lower()))


def assign_batches(rows):
    """3.2: one batch per textgroup and repo under the cap, else batches of up to the cap in
    catalogue order; a single work over BATCH_MAX is its own batch. A batch never mixes repos: a
    work has one source clone (one commit, one checksum record, one export target), so a textgroup
    with Greek in both Perseus and First1K becomes `<tg>-perseus` and `<tg>-first1k`; a textgroup's
    coverage works (wave 8) are `<tg>-english`. 3.3: rank within a wave by size."""
    groups = collections.defaultdict(list)
    for r in rows:
        if r["wave"] != "deferred" and not r["status"]: groups[(r["textgroup"], r["repo"], r["wave"] == COVERAGE_WAVE)].append(r)
    repos_of = collections.defaultdict(set)                  # per textgroup, gap and coverage groups counted apart: a
    for tg, repo, cov in groups: repos_of[(tg, cov)].add(repo)   # coverage batch joining later never renames a gap batch
    batches = {}
    for (tg, repo, cov), rs in groups.items():
        # a textgroup's coverage works (wave 8, English in the set) are a batch of their own, `-english`
        name = (tg if len(repos_of[(tg, cov)]) == 1 else f"{tg}-{repo}") + ("-english" if cov else "")
        total = sum(r["greek_words"] for r in rs)
        if total <= BATCH_CAP:
            for r in rs: r["batch"] = name
            batches[name] = (rs[0]["wave"], total); continue
        n, acc = 1, 0
        for r in rs:
            if r["greek_words"] > BATCH_MAX or (acc and acc + r["greek_words"] > BATCH_CAP):
                n += 1 if acc else 0; acc = 0
            r["batch"] = f"{name}_{n:02d}"; acc += r["greek_words"]
            if r["greek_words"] > BATCH_MAX: n += 1; acc = 0
        for r in rs:
            b = batches.setdefault(r["batch"], [r["wave"], 0]); b[1] += r["greek_words"]
    for wave in sorted({str(v[0]) for v in batches.values()}):
        order = sorted((b for b, v in batches.items() if str(v[0]) == wave), key=lambda b: batches[b][1])
        rank = {b: i + 1 for i, b in enumerate(order)}
        for r in rows:
            if r["batch"] in rank: r["rank"] = rank[r["batch"]]


STATE_COLUMNS = ("status", "reason", "effort", "hours", "free_english")
BUILD_REASON = re.compile(r"^(\d+% Latin-script words|Greek in \w+ \(.*\): translated there|licence review: .*)$")      # a quarantine this build decides afresh each run

def carry_state(rows, path):
    """Re-running the catalogue keeps the queue's and the user's state: `status`, `reason`,
    `effort`, `hours` and `free_english` are copied by URN from the file being replaced (a row the
    build itself quarantines keeps the build's status). A quarantine the build itself made earlier
    (BUILD_REASON) is not carried: the build decides it afresh from the current count, so a work
    released by a better count is queued again. The batch value is recomputed from the content,
    so it is stable while the content and the rules are."""
    old = {}
    csv.field_size_limit(1 << 26)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE): old[r["urn"]] = r
    for r in rows:
        for c in STATE_COLUMNS: r.setdefault(c, "")
        o = old.get(r["urn"])
        if not o: continue
        own = bool(r["status"]) or bool(BUILD_REASON.match(o.get("reason", "") or ""))   # decided before status is copied
        for c in STATE_COLUMNS:
            if c in ("status", "reason") and own: continue
            if c == "free_english" and r[c]: continue           # the build's own finding (a PTA English translation) stands
            r[c] = o.get(c, "") or ""
    return rows

def write_tsv(rows, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cols = list(rows[0].keys())
    with open(path, "w", encoding="utf-8") as f:
        f.write("\t".join(cols) + "\n")
        for r in rows: f.write("\t".join(str(r[c]).replace("\t", " ").replace("\n", " ") for c in cols) + "\n")


def summary(rows):
    by = collections.defaultdict(lambda: [0, 0])
    for r in rows: by[r["repo"]][0] += 1; by[r["repo"]][1] += r["greek_words"]
    lines = [f"{repo}: {n} gap works, {w:,} Greek words" for repo, (n, w) in sorted(by.items())]
    g = collections.Counter(r["genre"] for r in rows); lines.append("genres: " + ", ".join(f"{k} {v}" for k, v in g.most_common()))
    q = [r for r in rows if r["status"] == "quarantine"]; lines.append(f"quarantined: {len(q)} " + ", ".join(r['urn'].split(':')[-1] for r in q))
    rv = [r for r in rows if r["overlap"].startswith("review")]; lines.append(f"review (edition choice): {len(rv)} " + ", ".join(r['urn'].split(':')[-1] for r in rv))
    rt = sum(1 for r in rows if r["rights"]); lines.append(f"editions after 1929 (rights review): {rt}")
    lines.append(f"withheld English (Perseus placeholder): {sum(1 for r in rows if r['withheld_english'])}")
    lines.append("not rows: " + "; ".join(f"{k} {v}" for k, v in sorted(DROPPED.items())))
    waves = collections.defaultdict(lambda: [set(), 0])
    for r in rows:
        if r["batch"]: waves[str(r["wave"])][0].add(r["batch"]); waves[str(r["wave"])][1] += r["greek_words"]
    for wv in sorted(waves): lines.append(f"wave {wv}: {len(waves[wv][0])} batches, {waves[wv][1]:,} words")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--perseus", default=f"{HOME}/data-sources/canonical-greekLit")
    ap.add_argument("--first1k", default=f"{HOME}/data-sources/First1KGreek")
    ap.add_argument("--pta", default=None, help="the Patristic Text Archive clone (~/data-sources/pta_data); not read unless given")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "works/_greek/candidates.tsv"))
    ap.add_argument("--with-english", action="store_true", help="coverage pass: works with an English translation in the set become rows of wave 8 (batches `<tg>-english`) instead of being left out")
    a = ap.parse_args()
    rows = build(a.perseus, a.first1k, a.pta, with_english=a.with_english)
    carry_state(rows, a.out)
    write_tsv(rows, a.out)
    print(f"{len(rows)} rows -> {a.out}\n" + summary(rows))


if __name__ == "__main__":
    main()
