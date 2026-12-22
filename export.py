#!/usr/bin/env python3
"""
TEI exporter for Greek works (GREEK_PLAN.md 0.3, 4.3, 4.10): writes the finished English of a
kit work into the local clone beside the Greek edition, as Perseus keeps its own translations,
and adds the `ti:translation` entry to the work's `__cts__.xml`.

  export.py --work DIR --into CLONE [--label kit-eng1] [--dry-run] [--allow-partial]

Input: `<work>/out/<stem>.cts.json`, written by the kit's assembly, one entry per CTS edition:
  [{"edition_urn": "urn:cts:greekLit:tlg0562.tlg001.perseus-grc2",
    "work_urn": "urn:cts:greekLit:tlg0562.tlg001",
    "passages": [{"ref": "1.1", "text": "English…", "kind": "p", "notes": ["…"]}, …]}]
plus `work.json` (title, author, source.files/commit/fetched/notes) and the last line of
`work/manifest.jsonl` (kit version and commit, Ollama version, model digests, mode).

The citation scheme (`refsDecl[@n='CTS']`) is copied from the Greek file (an XPath citing through
`tei:div[@type='edition']` becomes `@type='translation'`, the type of the translation's own division, as
the Patristic Text Archive's translation files have it; 198 of its 213 Greek files and 10 First1K files
cite that way), the written file is checked through its own copy, and the English is
nested exactly as the Greek is, so what resolves on the Greek side resolves on the English
side; a passage cited above the leaf level (a section's heading or prose in a line-cited poem)
is content of that section's div. A passage cited as a range (`1-29`: the adapter keeps a speech or stanza whole, one Greek
line per English line) is mapped back onto the lines it covers, one `l` per line when the English
has as many lines as the range, else whole under its first line with `lb` between its lines and a
TEI `corresp` naming the source passages it covers (their CTS URNs), so a reader of the file (the
viewer's PDF export) sets those lines against it instead of showing them untranslated; both
count as complete. Before anything is written the result is re-parsed and every passage is looked up
through the scheme's own XPaths; a passage without text whose Greek has words, a reference the scheme cannot find,
or (unless the work is a range trial or --allow-partial) a Greek passage with retained text (not
deleted whole by the editor) without English makes
the export refuse, so a file the viewer would silently drop fails here instead; so does an xml:id
defined twice (header material copied from several edition files keeps each id once). A text group
whose directory has no `__cts__.xml` gets one, since the viewer lists no work of a group without it.
A work run one book at a time (the queue's `split_level`; `source.range` in work.json) is one file
all the same: when the clone already holds the translation under the same label, the new book's
textpart replaces the old file's for that range and is placed in the Greek's order among its siblings
(`merge_ranged`), the header is the latest run's with a `coverage` paragraph naming the Greek's top-level
divisions the file holds and those still to come (`coverage_note`), and the merged file is validated whole against the
Greek before it is written; a book exported again replaces its earlier text, the other books stay.
The exporter never runs git; the user commits (`COMMIT_MSG.txt` drafts the message).
"""
import argparse, collections, copy, datetime, hashlib, json, os, re, sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from util import read_json
import langs, sources

NS = "http://www.tei-c.org/ns/1.0"
TEI = "{%s}" % NS
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
ET.register_namespace("", NS)            # serialised fragments carry the default namespace, not ns0:
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
LICENCES = {   # the output licence by the source files' licence family (GREEK_PLAN D3, D16)
    "by-sa": ("https://creativecommons.org/licenses/by-sa/4.0/", "Creative Commons Attribution-ShareAlike 4.0 International"),
    "by-nc-sa": ("https://creativecommons.org/licenses/by-nc-sa/4.0/", "Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International"),
}
CC_URL = re.compile(r"creativecommons\.org/(?:licenses|publicdomain)/([a-z-]+)/", re.I)
CC_WORDS = {"NonCommercial": "nc", "ShareAlike": "sa", "NoDerivatives": "nd", "NoDerivs": "nd"}

def source_licence(root):
    """The source file's own licence: `availability/licence/@target`, else that element's text, else ""."""
    lic = root.find(f".//{TEI}availability/{TEI}licence")
    return ((lic.get("target") or "".join(lic.itertext()) or "").strip() if lic is not None else "")

def licence_family(lic):
    """The Creative Commons element list of a licence named by URL ("…/licenses/by-nc-sa/3.0/de/" -> ["by", "nc",
    "sa"]) or by its words ("Attribution-NonCommercial 3.0 de" -> ["by", "nc"]); [] for no licence or one that is
    not Creative Commons."""
    m = CC_URL.search(lic or "")
    if m: return m.group(1).lower().split("-")
    if re.search(r"\bAttribution\b", lic or ""): return ["by"] + [v for k, v in CC_WORDS.items() if k in lic]
    return []

def output_licence(roots, urn=""):
    """(url, name) of the translation's licence: the kit's own CC BY-SA 4.0 (D3), which a CC BY or CC BY-SA source
    permits; CC BY-NC-SA 4.0 when a source file forbids commercial use; refused when one forbids derivative works."""
    fams = [licence_family(source_licence(r)) for r in roots]
    nd = [f for f in fams if "nd" in f]
    if nd: raise SystemExit(f"export refused: a source file of {urn} forbids derivative works (CC {'-'.join(nd[0]).upper()}); a translation is one")
    return LICENCES["by-nc-sa" if any("nc" in f for f in fams) else "by-sa"]
ROLES = {"a": "drafter A; synthesis, revision, terminology conformance, fluency, repair edits, glossary adjudication",
         "b": "drafter B; reviewer; verification and evaluation judge",
         "c": "drafter C; reviewer; verification and evaluation judge"}


# ------------------------------------------------------------------ citation scheme
def scheme(greek_root):
    """[(level name, element tag)] shallow → deep, and the cRefPattern elements, from the Greek file:
    its declared levels extended by the numbered divisions nested under its declared leaves
    (sources.cts_patterns), the scheme the adapter cited the Greek by."""
    rd = greek_root.find(f".//{TEI}refsDecl[@n='CTS']")
    if rd is None: raise SystemExit("the Greek edition has no refsDecl[@n='CTS']; cannot mirror its citation scheme")
    pats = sources.cts_patterns(greek_root)
    levels = []
    for c in pats:
        xp = c.get("replacementPattern", "")
        last = re.findall(r"tei:(\w+)\[@n=\\?'\$\d+\\?'\]", xp)[-1]   # the quotes may be escaped (`[@n=\'$1\']`, 72 files)
        levels.append((c.get("n") or f"level{len(levels) + 1}", last))
    return levels, pats


def xpath_steps(replacement):
    """`#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1'])` → ElementTree path from the root."""
    xp = re.sub(r"^#xpath\(|\)$", "", replacement.strip())
    xp = re.sub(r"\[@n=\\?'\$\d+\\?'\]", "[@n]", xp).replace("tei:", TEI)
    return "./" + xp.split(f"/{TEI}TEI/", 1)[1] if f"/{TEI}TEI/" in xp else "./" + xp.lstrip("/")


def resolve(root, pats):
    """(ref → element) for the deepest pattern, in document order, by the scheme's own XPath."""
    return resolve_level(root, pats, len(pats))


def resolve_level(root, pats, depth):
    """(ref → element) for the pattern with `depth` reference parts (1 = the top level). A reference
    is composed level by level from the scheme: the element's own @n after the reference of the nearest
    element of the level above that contains it. Numbered elements the scheme does not cite (a strophe
    div with @n between a play's edition div and its lines) are never reference parts."""
    pat = [c for c in pats if len(re.findall(r"\$\d", c.get("replacementPattern", ""))) == depth]
    if not pat: return {}
    owner = {}
    if depth > 1:
        for ref, up in resolve_level(root, pats, depth - 1).items():
            for el in up.iter(): owner[el] = ref                     # document order: the innermost container wins
    out = {}
    for el in walk(root, xpath_steps(pat[0].get("replacementPattern"))):
        n = el.get("n")
        if n is None: continue
        if depth == 1: ref = n
        elif el in owner: ref = f"{owner[el]}.{n}"
        else: continue                                               # outside every upper-level passage: not citable
        out.setdefault(ref, el)
    return out


def resolve_all(root, pats):
    """(ref → element) over every level of the scheme: a passage may be cited at an upper level when
    it is not inside a leaf (a prose prologue or cast list in a line-cited poem)."""
    out = {}
    for d in range(1, len(pats) + 1): out.update(resolve_level(root, pats, d))
    return out


def walk(root, path):
    # ElementTree's findall handles the whole path with [@n] predicates in document order
    return root.findall(path)


# ------------------------------------------------------------------ building the file
def is_label(line):
    """A speaker label as the adapter writes it: a short line ending in a colon."""
    return line.rstrip().endswith(":") and len(line.split()) <= 4


def expand_ranges(passages, greek_refs):
    """A passage cited as a range `a-b` (the adapter keeps a speech or stanza whole, one Greek line
    per English line) is mapped back onto the Greek passages it covers: when the English has as many
    lines as the range, each line goes under its own reference (true line alignment in the viewer);
    otherwise the whole text goes under the first reference and the others are recorded in `covers`,
    so the completeness check knows they are translated. A hyphen inside a real reference is left alone."""
    pos = {r: i for i, r in enumerate(greek_refs)}
    out = []
    for ps in passages:
        ref = ps["ref"]
        if ref in pos or "-" not in ref: out.append(ps); continue
        a, _, b = ref.partition("-")
        if a not in pos or b not in pos or pos[b] < pos[a]: out.append(ps); continue      # validate refuses it
        covered = greek_refs[pos[a]:pos[b] + 1]
        lines = [l.rstrip() for l in ps["text"].split("\n") if l.strip()]
        head = []
        while lines and (lines[0].startswith("## ") or (is_label(lines[0]) and not any(is_label(h) for h in head))):
            head.append(lines.pop(0))
        if ps.get("kind") == "v" and len(lines) == len(covered):         # verse only: prose paragraphs are not lines
            for i, (r, line) in enumerate(zip(covered, lines)):
                out.append({**ps, "ref": r, "text": "\n".join(head + [line]) if i == 0 else line,
                            "notes": ps.get("notes") if i == 0 else [], "covers": [r]})
        else:
            out.append({**ps, "ref": covered[0], "covers": covered})
    return out


def leaf_line_xml(tag, n, text, corresp=""):
    """A line-level leaf (`l`, `ab`, …): (heading lines as `head` elements, [the leaf]); the leaf is
    one element, its lines separated by `lb` so a whole speech under one reference keeps its lines,
    with `corresp` (the source passages it covers) when given."""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    heads = [f"<head>{escape(l[3:].strip())}</head>" for l in lines if l.startswith("## ")]
    body = [l for l in lines if not l.startswith("## ")]
    attrs = f" n={quoteattr(n)}" + (f" corresp={quoteattr(corresp)}" if corresp else "")
    return heads, [f"<{tag}{attrs}>" + "<lb/>".join(escape(l) for l in body) + f"</{tag}>"]


def corresp_of(ps, edition_urn):
    """TEI `corresp` for a passage that renders more source passages than its own reference (a
    range the model rendered in fewer lines than it has, a prose range): the CTS URN of every passage
    it covers, its own first, space-separated; empty for a passage of its own reference alone."""
    cov = ps.get("covers") or []
    return " ".join(f"{edition_urn}:{r}" for r in cov) if len(cov) > 1 and edition_urn else ""


def wrappers(pats, depth):
    """Per level, the scheme's uncited elements between the cited element of the level above (the
    edition div for the first level) and this level's cited element, as (tag, attribute string):
    the `lg` of `tei:div[@n='$1']/tei:lg/tei:l[@n='$2']` (Dionysius son of Calliphon, *Description of
    Greece*), an untyped `div` between the edition div and the first cited div. A `//` step (any
    descendant) needs no element. Read from the deepest pattern, whose path resolves the leaves.
    A `div` step without attributes is written as `type="textpart"`: the viewer's reader renders a
    division without a type as nothing, so a translation under a bare `div` had no words on the
    page (Appian's fragment books, 2026-12-21), while its resolver finds the division either way."""
    pat = next(c for c in pats if len(re.findall(r"\$\d", c.get("replacementPattern", ""))) == depth)
    steps = re.sub(r"^#xpath\(|\)$", "", pat.get("replacementPattern", "").strip()).split("/")
    i = (steps.index("tei:body") if "tei:body" in steps else -1) + 1
    while i < len(steps) and not steps[i]: i += 1       # `body//div`: the edition div as any descendant
    out, cur = [], []
    for st in steps[i + 1:]:                            # after the edition div
        if "@n" in st: out.append(cur); cur = []
        elif st:
            attrs = "".join(f" {a}={quoteattr(v)}" for a, v in re.findall(r"@([\w:]+)='([^']*)'", st))
            tag = re.match(r"(?:tei:)?(\w+)", st).group(1)
            if tag == "div" and not attrs: attrs = ' type="textpart"'
            cur.append((tag, attrs))
    return out + [[] for _ in range(depth - len(out))]


def body_xml(passages, levels, trans_urn, wraps=None, edition_urn=""):
    """Nested textparts mirroring the Greek scheme; leaf text as p/head/note or as l lines. The
    scheme's uncited elements between cited levels (`wrappers`) are written once per parent around
    the cited elements they hold, so the scheme's own XPath finds the translation."""
    out, stack = [], []            # stack: refs of the open divs, one per level above the leaf
    depth = len(levels); wraps = wraps or [[] for _ in levels]
    opened = [False] * (depth + 1) # opened[k]: level k's wrappers are open inside the current level k-1 container
    def open_wrap(k):
        if wraps[k] and not opened[k]: out.extend(f"<{t}{a}>" for t, a in wraps[k]); opened[k] = True
    def close_wrap(k):
        if opened[k]: out.extend(f"</{t}>" for t, _ in reversed(wraps[k])); opened[k] = False
    def close(to):
        while len(stack) > to: close_wrap(len(stack)); stack.pop(); out.append("</div>")
    for ps in passages:
        parts = ps["ref"].split(".")
        if len(parts) > depth: raise SystemExit(f"reference {ps['ref']!r} has {len(parts)} levels; the scheme has {depth}")
        # a reference above the leaf level (a section's own head or prose) is content of that div
        containers = len(parts) if len(parts) < depth else depth - 1
        if len(parts) < depth and levels[len(parts) - 1][1] != "div":
            raise SystemExit(f"reference {ps['ref']!r} is at level {levels[len(parts) - 1][0]!r}, which is not a div")
        # close divs that no longer match, open the missing ones
        keep = 0
        while keep < len(stack) and keep < containers and stack[keep] == parts[keep]: keep += 1
        close(keep)
        for k in range(len(stack), containers):
            base = f"{trans_urn}:{'.'.join(parts[:k])}" if k else trans_urn
            open_wrap(k)
            out.append(f'<div type="textpart" subtype={quoteattr(levels[k][0])} n={quoteattr(parts[k])} xml:base={quoteattr(base)}>')
            stack.append(parts[k])
        if len(parts) < depth:
            close_wrap(len(parts))                        # the div's own content stands outside the elements that hold the level below
            out.extend(leaf_content(ps)); continue
        name, tag = levels[-1]
        n = parts[-1]
        if tag == "div":
            open_wrap(depth - 1)
            cor = corresp_of(ps, edition_urn)
            out.append(f'<div type="textpart" subtype={quoteattr(name)} n={quoteattr(n)} xml:base={quoteattr(trans_urn + ":" + ".".join(parts[:-1]) if depth > 1 else trans_urn)}'
                       + (f" corresp={quoteattr(cor)}" if cor else "") + ">")
            out.extend(leaf_content(ps)); out.append("</div>")
        else:
            heads, line = leaf_line_xml(tag, n, ps["text"], corresp_of(ps, edition_urn))
            if not opened[depth - 1]: out.extend(heads); heads = []     # a heading before the line group, as in the Greek
            open_wrap(depth - 1)
            out.extend(heads + line + note_xml(ps))
    close(0); close_wrap(0)
    return "\n".join(out)


HEAD_WORDS = 40   # a heading line of more words is a paragraph a model set as a heading


def leaf_content(ps):
    """A passage's text as TEI content: paragraphs, verse line groups, heading lines (`## `) as `head`.
    A heading line of more than HEAD_WORDS words is not a heading but a paragraph the model marked as one
    (a model opens a continuation with "## " and the paragraph follows on the same line: the 1,290-file set
    had 59 such `head` elements over 40 words in the exports, one of 485 words; the headings of the Greek
    editions themselves run to 24 words at the 99th percentile, and a passage that is nothing but heading
    lines where the source has none is already text at assembly, kit.headings_to_text): the marker goes
    and the line is a paragraph, so the viewer and the PDF set it as text, not as a centred heading."""
    out = []
    for para in re.split(r"\n\s*\n", ps["text"].strip()):
        para = para.strip()
        if not para: continue
        while para.startswith("## "):                     # a heading line, with or without a blank line after it
            head, _, rest = para.partition("\n")
            if len(head[3:].split()) > HEAD_WORDS: para = head[3:].strip() + ("\n" + rest if rest else ""); break
            out.append(f"<head>{escape(head[3:].strip())}</head>"); para = rest.strip()
        if not para: continue
        if ps.get("kind") == "v":
            out.append("<lg>" + "".join(f"<l>{escape(l.strip())}</l>" for l in para.split("\n") if l.strip()) + "</lg>")
        else: out.append(f"<p>{escape(' '.join(para.split()))}</p>")
    out.extend(note_xml(ps))
    return out


def note_xml(ps):
    return [f'<note type="kit-uncertain">{escape(re.sub(r"^\*+|\*+$", "", " ".join(n.split())))}</note>'   # the book's italics markers are not TEI
            for n in ps.get("notes") or []]


METHOD_TEXT = {   # projectDesc and __cts__ description by effort level (kit METHOD 13)
    "low": "effort level low: one local model made a single draft of every passage, checked only by automatic tests "
           "(a passage that failed them after retries was drafted again by a second local model); "
           "the text has not been reviewed by any model or person",
    "medium": "effort level medium: three local models each draft every passage, one synthesises, all three cross-review once "
              "and the text is revised; passages the reviewers still dispute carry a note of type kit-uncertain",
    "high": "effort level high: three local models each draft every passage, one synthesises, all three cross-review, the text "
            "is revised, checked for fluency against the source, and repaired where reviewers agree; passages the reviewers "
            "still dispute carry a note of type kit-uncertain",
}

def method_text(man, effort):
    return METHOD_TEXT.get(effort or man.get("effort") or "high", METHOD_TEXT["high"])

def source_version(src):
    """The source repository's version as the header and the library line cite it: the clone's commit, else
    the release an unpacked snapshot names (sources.repo_version), else "unversioned copy"."""
    if src.get("commit"): return f"clone commit {src['commit']}"
    if src.get("release"): return f"release {src['release']}"
    return "unversioned copy"

def source_bibl(cfg, src_file, edition_urn, licence=""):
    """How the translation's header cites the source edition: a clone file with its commit and checksum
    for a CTS repository text, and the licence its own header states; for a work without a native scheme,
    the edition the exporter itself built from the adapter's text (its own header cites the web source)."""
    src = cfg.get("source", {}); lang = cfg.get("source_lang_name", "Source")
    if src.get("adapter", "cts") == "cts" or src.get("repo"):
        rec = next((f for f in src.get("files", []) if os.path.basename(f.get("path", "")) == os.path.basename(src_file)), {})
        repo = os.path.basename(os.path.normpath(src.get("repo", "")))
        return (f"{lang} text: {repo}, file {os.path.basename(src_file)}, edition {edition_urn}, {source_version(src)}, "
                f"SHA-256 {rec.get('sha256', '?')}, fetched {src.get('fetched', '?')}; source licence {licence or 'not stated in the file'}.")
    return (f"{lang} text: edition {edition_urn}, file {os.path.basename(src_file)}, built by translate_kit from the text its "
            f"{src.get('adapter', '?')} adapter read, cited by chapter (adapter unit) and section (translation chunk); its header cites the source.")


def quality_part(workdir, cfg):
    """The run's quality record for the header, from `out/quality.json` (kit.assemble) and `out/eval.json`
    (kit.evaluate), or None when the work was never assembled: the part's name (`source.range` for a book
    run on its own, else "all"), effort, source words, passages, passages the reviewers passed, open issues
    all reviewers agree on and open issues a majority (not all) raise, the reviewers' number, and the largest
    sign-test p of the final text against the drafts (None when not evaluated)."""
    qf, ef = f"{workdir}/out/quality.json", f"{workdir}/out/eval.json"
    if not os.path.exists(qf): return None
    q = read_json(qf); n = int(q.get("reviewers") or 0); agree = {int(k): v for k, v in (q.get("open_issues") or {}).items()}
    p = None
    if os.path.exists(ef):
        ev = read_json(ef); ps = ev.get("sign_test_p") or {}
        if not ps and ev.get("consensus"):                   # an evaluation written before the p values were kept: from its counts
            import kit as K
            ps = {rv: K.sign_test(t.get("win", 0), t.get("loss", 0)) for rv, t in ev["consensus"].items()}
        if ps: p = max(ps.values())
    part = {"n": (cfg.get("source") or {}).get("range") or "all", "effort": q.get("effort") or cfg.get("effort") or "high",
            "source_words": int(q.get("source_words") or 0), "passages": int(q.get("chunks") or 0), "passed": int(q.get("passed_review") or 0),
            "open_all": agree.get(n, 0) if n else 0, "open_majority": sum(v for a, v in agree.items() if n / 2 < a < n),
            "reviewers": n, "p_max": p}
    part.update(dict.fromkeys(RETEST_MEASURES))
    rf = f"{workdir}/out/retest.json"                           # kit.retest: the independent reading of the final text (METHOD 10)
    if os.path.exists(rf):
        r = read_json(rf); a, al, pa = r.get("agreed") or {}, r.get("all_reviewers") or {}, r.get("passed") or {}
        if r.get("final_sha") and r["final_sha"] == q.get("final_sha"):   # of the texts the book holds, not of an earlier state
            part.update({"retest_words": int(r.get("source_words") or 0), "retest_passages": int(r.get("chunks") or 0),
                         "retest_passed_first": int(pa.get("first") or 0), "retest_passed_second": int(pa.get("second") or 0),
                         "retest_all_first": int(al.get("first") or 0), "retest_all_second": int(al.get("second") or 0), "retest_all_matched": int(al.get("matched") or 0),
                         "retest_agreed_first": int(a.get("first") or 0), "retest_agreed_second": int(a.get("second") or 0), "retest_agreed_matched": int(a.get("matched") or 0)})
    return part

RETEST_MEASURES = ("retest_words", "retest_passages", "retest_passed_first", "retest_passed_second",
                   "retest_all_first", "retest_all_second", "retest_all_matched",
                   "retest_agreed_first", "retest_agreed_second", "retest_agreed_matched")
MEASURES = ("source_words", "passages", "passed", "open_all", "open_majority", "reviewers", "p_max") + RETEST_MEASURES

def quality_parts_of(xml):
    """The quality records a translation file's header holds (one `note type="quality-part"` per run), for a
    ranged export to carry the other books' records over into its new header."""
    root = ET.fromstring(xml) if isinstance(xml, str) else xml
    out = []
    for note in root.iter(f"{TEI}note"):
        if note.get("type") != "quality-part": continue
        rec = {"n": note.get("n") or "all", "effort": note.get("subtype") or "high"}
        for m in note.findall(f"{TEI}measure"):
            t, q = m.get("type"), m.get("quantity")
            if t in MEASURES: rec[t] = None if q in (None, "") else (float(q) if t == "p_max" else int(float(q)))
        for t in MEASURES: rec.setdefault(t, None)
        out.append(rec)
    return out

def natural(s): return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s or "") if x]

def quality_summary(parts, gate=None):
    """The whole file's figures from its parts: the counts at which the repair loop stopped (open_all,
    open_majority and their rates) and, when parts carry an independent reading (kit.retest, the retest_*
    measures), that reading's figures under `reading`: words and passages read, passages passed, open
    all-reviewer and majority issues with their rates, how many of the loop's open issues it raised again
    at the same place, and whether it covers the whole file. The relative score is the reference rate of
    open all-reviewer issues per 1,000 source words divided by the reading's rate (1.00 = the reference,
    higher is better, no upper bound), given only like for like: the reference (`gate`, the queue's gate
    record carried in work.json) must itself come from an independent reading of the reference run
    (`basis` "independent"; `ref_pending` says a reference exists but not on that basis). None without
    a reading, when the reading finds no all-reviewer issue, when no reference is known, or when nothing
    was reviewed."""
    words = sum(p["source_words"] or 0 for p in parts); n_pass = sum(p["passages"] or 0 for p in parts)
    passed = sum(p["passed"] or 0 for p in parts); o3 = sum(p["open_all"] or 0 for p in parts); o2 = sum(p["open_majority"] or 0 for p in parts)
    reviewed = any((p["reviewers"] or 0) > 0 for p in parts)
    ps = [p["p_max"] for p in parts if p["p_max"] is not None]
    rate3 = o3 / words * 1000 if words else None; rate2 = o2 / words * 1000 if words else None
    rt = {t: sum(p.get(t) or 0 for p in parts) for t in RETEST_MEASURES}
    reading = None
    if rt["retest_words"]:
        reading = dict(rt, rate_all=rt["retest_all_second"] / rt["retest_words"] * 1000,
                       rate_majority=rt["retest_agreed_second"] / rt["retest_words"] * 1000, full=rt["retest_words"] >= words)
    independent = bool(gate) and gate.get("basis") == "independent"
    ref = gate.get("open_33_per_1000_words") if independent else None
    score = (ref / reading["rate_all"]) if (reviewed and ref and reading and reading["rate_all"]) else None
    return {"source_words": words, "passages": n_pass, "passed": passed, "open_all": o3, "open_majority": o2, "reviewed": reviewed,
            "rate_all": rate3, "rate_majority": rate2, "p_max": max(ps) if ps else None, "score": score, "ref": ref,
            "ref_pending": bool(gate) and not independent, "reading": reading}

def quality_text(s, parts):
    """One paragraph a reader can weigh: the figures, the score and its definition, their reliability, and
    what they are not. The figures that count are the independent reading's (kit.retest): the repair loop
    re-reads a passage until a reading finds nothing left, so the counts at which it stops are the most
    favourable of several readings of a noisy measure and understate the rate (four finished high runs,
    2026-12-01, 351 passages, 91,157 source words: the loop stopped at 9 open all-reviewer and 65 majority
    issues with 294 passages passed; an independent reading of the same texts found 50 and 256, 4 and 49 of
    them at the places the loop had left open, and passed 200). The paragraph gives the reading's figures
    first and the loop's beside them; without a reading it gives the loop's, says what they are, and no
    score. The reliability sentence states which count the score rests on and that the majority count
    varies between readings (49 of 65 and 256 matched above)."""
    if not s["passages"]: return "No quality record: the work was exported without its assembled report."
    if not s["reviewed"]:
        return (f"Quality: not reviewed. At this effort level one model drafted each passage once and only the kit's mechanical "
                f"checks ran (length, numbers, citations); no reviewer read it. {s['source_words']:,} source words in {s['passages']:,} passages.")
    out = "Quality, as judged by the kit's own reviewers (three models cross-reviewing every passage against the source; no human read it). "
    r = s["reading"]
    if r:
        scope = (f"{r['retest_words']:,} source words in {r['retest_passages']:,} passages" if r["full"]
                 else f"{r['retest_words']:,} of the {s['source_words']:,} source words, {r['retest_passages']:,} of {s['passages']:,} passages")
        out += (f"In an independent reading of the finished text ({scope}) the reviewers passed {r['retest_passed_second']:,} passages "
                f"({r['retest_passed_second'] / max(1, r['retest_passages']):.0%}); open issues all reviewers agree on: {r['retest_all_second']:,} "
                f"({r['rate_all']:.3f} per 1,000 source words); open issues a majority raises: {r['retest_agreed_second']:,} ({r['rate_majority']:.3f} per 1,000). "
                f"The repair loop had stopped at {s['open_all']:,} and {s['open_majority']:,} open issues in {s['source_words']:,} words: repair re-reads a passage "
                f"until a reading finds nothing left, so the reading it stops at is the most favourable of several, and only an independent reading measures the rate; "
                f"of the loop's open all-reviewer issues the reading raised {r['retest_all_matched']:,} of {r['retest_all_first']:,} again at the same place, "
                f"of its majority issues {r['retest_agreed_matched']:,} of {r['retest_agreed_first']:,}. ")
    else:
        out += (f"{s['source_words']:,} source words in {s['passages']:,} passages, of which the reviewers passed {s['passed']:,} ({s['passed'] / s['passages']:.0%}) "
                f"when the repair loop stopped; open issues all reviewers agree on: {s['open_all']:,} ({s['rate_all']:.3f} per 1,000 source words); "
                f"open issues a majority raises: {s['open_majority']:,} ({s['rate_majority']:.3f} per 1,000). These are the counts at which repair stopped and "
                f"they understate the rate: repair re-reads a passage until a reading finds nothing left, so the reading it stops at is the most favourable of "
                f"several. This text has had no independent reading yet, so no relative score is given. ")
    if s["p_max"] is not None:
        p = f"< 0.001" if s["p_max"] < 0.001 else f"≤ {s['p_max']:.3f}"
        out += (f"In blind pairwise judgement the final text is preferred to every single-model draft (sign test p {p}"
                + (", not significant at 0.05" if s["p_max"] >= 0.05 else "") + "). ")
    if r and s["ref"]:
        if s["score"] is not None:
            out += (f"Relative quality score {s['score']:.2f}: the reference rate of open all-reviewer issues in an independent reading of the kit's "
                    f"reference run ({s['ref']} per 1,000 source words) divided by this reading's; 1.00 equals the reference, higher is better, below 1.00 worse. ")
        else: out += f"No open all-reviewer issue in the reading: above every finite relative quality score (reference {s['ref']} per 1,000 source words). "
    elif r and s["ref_pending"]:
        out += "No relative score yet: the reference run's own independent reading is pending. "
    out += ("The score rests on the all-reviewer count; the count a majority raises varies between two readings of the same text "
            "by the same reviewers and is an indication only. ")
    if len(parts) > 1 or (parts and parts[0]["n"] != "all"):
        out += "The figures cover the parts of the work that carry a record (listed below); a part exported before the record existed is not counted. "
    out += "These are machine judgements of fidelity and fluency, given so a reader can weigh the text; they are not a verdict."
    return out

def quality_note_xml(parts, gate=None):
    """`notesStmt` for the header: a `note type="quality"` with the paragraph (quality_text) and one
    `note type="quality-part" n=<range> subtype=<effort>` per run with its figures as `measure` elements
    (MEASURES), which a later ranged export reads back (quality_parts_of). Returns "" without any part."""
    parts = sorted(parts, key=lambda p: natural(p["n"]))
    if not parts: return ""
    s = quality_summary(parts, gate)
    items = []
    for p in parts:
        ms = "".join(f'<measure type="{t}" quantity={quoteattr("" if p.get(t) is None else str(p[t]))}/>' for t in MEASURES)
        items.append(f'<note type="quality-part" n={quoteattr(p["n"])} subtype={quoteattr(p["effort"] or "high")}>{ms}</note>')
    return ("<notesStmt>\n" + f'<note type="quality">{escape(quality_text(s, parts))}</note>\n' + "\n".join(items) + "\n</notesStmt>\n")

def quality_short(s):
    """The score in one clause for the library entry's description (what the viewer lists)."""
    if not s["passages"]: return ""
    if not s["reviewed"]: return " Not reviewed at this effort level (mechanical checks only)."
    r = s["reading"]
    if r: out = f" Open issues all reviewer models agree on in an independent reading: {r['rate_all']:.3f} per 1,000 source words; a majority: {r['rate_majority']:.3f}."
    else: out = (f" Open issues all reviewer models agree on when repair stopped: {s['rate_all']:.3f} per 1,000 source words; a majority: {s['rate_majority']:.3f};"
                 " no independent reading yet, so no relative score.")
    if r and s["ref"]: out += (f" Relative quality score {s['score']:.2f} (1.00 = the reference run; higher is better)." if s["score"] is not None
                               else " No open all-reviewer issue.")
    return out + " Details in the TEI header."

def header_xml(cfg, man, greek_root, edition_urn, trans_urn, work_title, work_author, mode, src_file, today, effort=None, levels=None, notes="", title_en="", author_en=""):
    """`greek_root`, `edition_urn` and `src_file` may be lists: a work in several edition files (the
    Anthology's five volumes) is one translation whose header cites every file. `notes` is the
    notesStmt with the quality record (quality_note_xml), placed between publicationStmt and sourceDesc.
    `title_en`/`author_en`: the work's title and the author's name in the target language (the kit's
    title stage), written as a second `title` and `author` with xml:lang="eng" beside the catalogue's,
    for a title page or cover."""
    roots = greek_root if isinstance(greek_root, list) else [greek_root]
    eds = edition_urn if isinstance(edition_urn, list) else [edition_urn]
    files = src_file if isinstance(src_file, list) else [src_file]
    models = man.get("models", {})
    roles = man.get("roles", {}).get("drafters", {})
    tags = ", ".join(models) if models else "the three models"
    kit = f"translate_kit {man.get('kit_version', '?')} ({man.get('kit_commit', '?')})"
    resp = []
    for key, tag in sorted(roles.items()):
        resp.append(f"<respStmt><persName>{escape(tag)}</persName><resp>{escape(ROLES.get(key, 'model'))}</resp>"
                    f"<note>Ollama model digest {escape(models.get(tag, '?'))}; Ollama {escape(str(man.get('ollama_version', '?')))}; "
                    f"pulled from registry.ollama.ai/library/{escape(tag.split(':')[0])}"
                    f"{'; pulled ' + escape(man['model_pulled'][tag]) if man.get('model_pulled', {}).get(tag) else ''}</note></respStmt>")
    resp.append("<respStmt><resp>Machine translation</resp><name>no human wrote or edited any part; no published translation was used as input</name></respStmt>")
    greek_bibl, seen_ids = "", set()
    for root in roots:
        sd = root.find(f".//{TEI}sourceDesc")
        if sd is None: continue
        sd = copy.deepcopy(sd)
        # an xml:id is unique per document and libxml2 (the viewer's parser) refuses a file that defines
        # one twice (the volumes of a PTA commentary each list the same witnesses under the same sigla);
        # the first element carrying an id keeps it, a later one loses the attribute and keeps its content
        for el in sd.iter():
            i = el.get(XML_ID)
            if i and i in seen_ids: del el.attrib[XML_ID]
            elif i: seen_ids.add(i)
        part = "".join(ET.tostring(c, encoding="unicode") for c in sd)
        if part not in greek_bibl: greek_bibl += part
    greek_bibl = re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", greek_bibl)
    digital = "\n".join(f"<bibl type=\"digital-source\">{escape(source_bibl(cfg, f, e, source_licence(r)))}</bibl>" for f, e, r in zip(files, eds, roots))
    lic_url, lic_name = output_licence(roots, trans_urn)
    rd = copy.deepcopy(roots[0].find(f".//{TEI}refsDecl[@n='CTS']"))
    for c in rd.findall(f"{TEI}cRefPattern"): rd.remove(c)
    for c in reversed(scheme(roots[0])[1]): rd.append(copy.deepcopy(c))   # the scheme the Greek was cited by (an extended one included), deepest first as the files have them
    if levels:                                           # the level names as `build_file` merged them over the work's files
        by_depth = sorted(rd.findall(f"{TEI}cRefPattern"), key=lambda c: len(re.findall(r"\$\d", c.get("replacementPattern", ""))))
        for c, (name, _) in zip(by_depth, levels): c.set("n", name)
    refs = re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", ET.tostring(rd, encoding="unicode"))
    refs = refs.replace("@type='edition'", "@type='translation'")   # a scheme citing through the edition div's type cites the translation through its own (the PTA's translation files do the same)
    inputs = man.get("inputs", {})
    mode_txt = ("run offline in production mode" if mode == "production"
                else "run in development mode with network available; not a release")
    title = work_title + (" (development)" if mode != "production" else "")
    en = (f"\n<title xml:lang=\"eng\">{escape(title_en)}</title>" if title_en else "") + (f"\n<author xml:lang=\"eng\">{escape(author_en)}</author>" if author_en else "")
    return f"""<teiHeader xml:lang="eng">
<fileDesc>
<titleStmt>
<title>{escape(title)}</title>
<author>{escape(work_author)}</author>{en}
<editor role="translator">{escape(kit)} with {escape(tags)}</editor>
{''.join(resp)}
</titleStmt>
<publicationStmt>
<publisher>{escape(cfg.get('publisher', 'the owner of this repository fork'))}</publisher>
<date when={quoteattr(today)}>{escape(today)}</date>
<idno type="urn">{escape(trans_urn)}</idno>
<availability><licence target={quoteattr(lic_url)}>Available under a {escape(lic_name)} License</licence></availability>
</publicationStmt>
{notes}<sourceDesc>
{greek_bibl}
{digital}
<bibl type="report">translate_kit QUALITY_REPORT.md and EVAL.md of this run; no published translation was used as input to any model in any role.</bibl>
</sourceDesc>
</fileDesc>
<encodingDesc>
{refs}
<projectDesc><p>Machine translation by {escape(kit)}: {escape(method_text(man, effort))}; see METHOD.md in the translate_kit repository.</p></projectDesc>
</encodingDesc>
<profileDesc><langUsage><language ident="eng">English</language></langUsage></profileDesc>
<revisionDesc><change when={quoteattr(today)}>{escape(kit)}; Ollama {escape(str(man.get('ollama_version', '?')))}; models {escape('; '.join(f'{t} {d}' for t, d in models.items()))}; inputs units {escape(str(inputs.get('units', '?')))}, chunks {escape(str(inputs.get('chunks', '?')))}, glossary {escape(str(inputs.get('glossary', '?')))}; {mode_txt}; exported {escape(today)}.</change></revisionDesc>
</teiHeader>"""


def build_file(cfg, man, greek_paths, entries, label, mode, today, notes=""):
    """The translation file of one work: `entries` are its cts.json entries, one per Greek edition file,
    `greek_paths` those files. A work in several edition files (the *Greek Anthology*: five Perseus
    volumes, books 1–6, 7, 9, 10–12, 13–16) is one translation edition holding every book in file
    order, so a passage of any volume resolves under the one translation URN; the files must cite by
    the same scheme (depth and XPath of every level) and no reference may appear in two of them. A
    level's *name* may differ between the files: the PTA names a level by the `div` types it holds
    ("commentary" in two volumes of a commentary, "chapter|commentary" in the third), Perseus by the
    editor's word ("paragraph" in one volume, "section" in the other); of the catalogue's four works in
    several files, two differ so. The translation names the level by the union of the names, in the
    PTA's own `a|b` notation, in its refsDecl and on its textpart divs. Each edition's passages are
    validated against its own Greek file. The files come in the work's order (`ordered_roots`)."""
    if not isinstance(greek_paths, list): greek_paths, entries = [greek_paths], [entries]
    roots = [ET.parse(p).getroot() for p in greek_paths]
    order = [roots.index(r) for r in ordered_roots(roots)]        # numbered slices of a work follow the numbers, not the file names
    roots, greek_paths, entries = [roots[i] for i in order], [greek_paths[i] for i in order], [entries[i] for i in order]
    schemes = [scheme(r) for r in roots]
    key = lambda s: [(tag, p.get("replacementPattern")) for (_, tag), p in zip(s[0], s[1])]
    if any(key(s) != key(schemes[0]) for s in schemes[1:]):
        raise SystemExit(f"export refused: the edition files of {entries[0].get('work_urn') or entries[0]['edition_urn']} cite by different schemes; one translation file cannot follow them all")
    levels = [("|".join(sorted({n for s in schemes for n in s[0][i][0].split("|")})), tag) for i, (_, tag) in enumerate(schemes[0][0])]
    pats = schemes[0][1]
    work_urn = entries[0].get("work_urn") or entries[0]["edition_urn"].rsplit(".", 1)[0]
    trans_urn = f"{work_urn}.{label}"
    seen, bodies, per_edition = {}, [], []
    for root, e, s, gp in zip(roots, entries, schemes, greek_paths):
        passages = expand_ranges(e["passages"], list(resolve(root, s[1])))
        twice = [p["ref"] for p in passages if p["ref"] in seen]
        if twice: raise SystemExit(f"export refused: reference(s) cited by two edition files of the same work, e.g. {twice[:5]} in {seen[twice[0]]} and {e['edition_urn']}")
        for p in passages: seen[p["ref"]] = e["edition_urn"]
        bodies.append(body_xml(passages, levels, trans_urn, wrappers(s[1], len(levels)), e["edition_urn"]))
        per_edition.append((root, s[1], passages, gp))
    e0 = entries[0]
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0">
{header_xml(cfg, man, roots, [e["edition_urn"] for e in entries], trans_urn, e0.get("title") or cfg.get("title", ""), e0.get("author") or cfg.get("author", ""), mode, greek_paths, today, e0.get("effort"), levels, notes, e0.get("title_en", ""), e0.get("author_en", ""))}
<text>
<body xml:base={quoteattr(trans_urn)}>
<div n={quoteattr(trans_urn)} type="translation" xml:lang="eng">
{chr(10).join(bodies)}
</div>
</body>
</text>
</TEI>
"""
    for root, ps, passages, gp in per_edition: validate(xml, root, ps, passages, cfg, gp)
    return xml, trans_urn


def ordered_roots(greek_roots):
    """The Greek files of a work in the work's order. A work held in several editions, each a slice of
    the whole, is numbered across them, and the file names say nothing about that order: of the
    catalogue's 329 source sets (survey 2026-11-20) 116 list several Greek files; 113 of those are
    bundles of distinct works whose top-level divisions overlap (each starts at 1) and keep the order
    given, and 3 are one work in slices, of which one has numeric slices whose file-name order is not
    their numeric order (books 11–17, 1–5, 18–20 in that order). Rule: when every file has a numeric
    top-level division and no top-level division appears in two files, the files are ordered by their
    smallest number; otherwise the given order stands."""
    tops = [[r for r in resolve_level(g, scheme(g)[1], 1)] for g in greek_roots]
    nums = [[int(r) for r in t if r.isdigit()] for t in tops]
    disjoint = sum(len(set(t)) for t in tops) == len(set(r for t in tops for r in t))
    if len(greek_roots) < 2 or not all(nums) or not disjoint: return list(greek_roots)
    return [g for _, g in sorted(zip([min(n) for n in nums], greek_roots), key=lambda x: x[0])]


def merge_ranged(new_xml, old_xml, greek_roots, rng):
    """A ranged export (one book of a work run on its own; `source.range` in work.json) spliced into
    the translation file already in the clone under the same label, so a work translated book by book
    grows one file. The elements exchanged are the citation level of the range (range "3": the
    textpart of book 3; "3-5": books 3 to 5; "2.4": chapter 4 of book 2): every such element of the
    range is removed from the old file and the new file's element for it inserted in the Greek's order
    among its siblings (`ordered_roots`: numbered slices of a work in several files follow the numbers). The new file's teiHeader replaces the old one (the latest run's record). The
    division containing a deeper range must already exist in the old file ("2.4" needs book 2), else
    the export is refused with the whole book as the way out. Returns the merged XML text; the caller
    validates it whole against the Greek."""
    ET.register_namespace("", NS)
    new, old = ET.fromstring(new_xml), ET.fromstring(old_xml)
    start, _, end = rng.partition("-"); end = end or start; depth = len(start.split("."))
    if len(end.split(".")) != depth: raise SystemExit(f"export refused: range {rng!r} mixes citation levels; one book or one run of books")
    order = []
    for g in ordered_roots(greek_roots): order += [r for r in resolve_level(g, scheme(g)[1], depth) if r not in order]
    if start not in order or end not in order: raise SystemExit(f"export refused: range {rng!r} is not at a cited level of the Greek")
    span = order[order.index(start):order.index(end) + 1]
    npats, opats = scheme(new)[1], scheme(old)[1]
    new_els, old_els = resolve_level(new, npats, depth), resolve_level(old, opats, depth)
    parent_of = {c: p for p in old.iter() for c in p}
    holders = resolve_level(old, opats, depth - 1) if depth > 1 else {}
    for ref in span:
        if ref in old_els: parent_of[old_els[ref]].remove(old_els[ref])
    old_els = resolve_level(old, opats, depth); parent_of = {c: p for p in old.iter() for c in p}
    for ref in span:
        if ref not in new_els: continue
        el = new_els[ref]
        if depth > 1:
            up = ref.rsplit(".", 1)[0]
            if up not in holders: raise SystemExit(f"export refused: the file in the clone has no division {up!r} to hold {ref!r}; export the whole book {up!r} first")
            siblings = [r for r in order if r.rsplit(".", 1)[0] == up]
        else: siblings = order
        before = [r for r in siblings[:siblings.index(ref)] if r in old_els]; after = [r for r in siblings[siblings.index(ref) + 1:] if r in old_els]
        if before: anchor = old_els[before[-1]]; parent = parent_of[anchor]; parent.insert(list(parent).index(anchor) + 1, el)
        elif after: anchor = old_els[after[0]]; parent = parent_of[anchor]; parent.insert(list(parent).index(anchor), el)
        elif depth > 1: parent = holders[up]; parent.append(el)
        else: raise SystemExit("export refused: the file in the clone holds no passage at the range's level to place the new one beside")
        old_els[ref] = el; parent_of[el] = parent
    oh, nh = old.find(f"{TEI}teiHeader"), new.find(f"{TEI}teiHeader")
    if oh is not None and nh is not None: old.insert(list(old).index(oh), nh); old.remove(oh)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(old, encoding="unicode")


def compact(refs):
    """Refs listed compactly in the order given: runs of consecutive integers become "11–20", the rest
    stand as they are ("1–5, 11–20, arg")."""
    out, i = [], 0
    while i < len(refs):
        j = i
        while j + 1 < len(refs) and refs[j].isdigit() and refs[j + 1].isdigit() and int(refs[j + 1]) == int(refs[j]) + 1: j += 1
        out.append(refs[i] if j == i else f"{refs[i]}–{refs[j]}"); i = j + 1
    return ", ".join(out)

def coverage_note(xml, greek_roots):
    """A ranged export says what it holds: one `<p n="coverage">` in the header's projectDesc, rewritten
    at every export of the file, naming the top-level divisions of the Greek present in the file and
    those still to come, in the work's order (`ordered_roots`; a work translated one book at a time grows one file, and
    a reader of the file or of the viewer's version list should not have to look for the gaps). Rule for the closing
    sentence: while any division is still to come the file "grows as each is finished"; once none is, the file
    "is complete", so a finished work no longer announces growth."""
    ET.register_namespace("", NS)
    root = ET.fromstring(xml); order = []
    for g in ordered_roots(greek_roots): order += [r for r in resolve_level(g, scheme(g)[1], 1) if r not in order]
    have = set(resolve_level(root, scheme(root)[1], 1)); present = [r for r in order if r in have]; missing = [r for r in order if r not in have]
    pd = root.find(f".//{TEI}projectDesc")
    if pd is None: pd = ET.SubElement(root.find(f".//{TEI}encodingDesc"), f"{TEI}projectDesc")
    for p in [p for p in pd.findall(f"{TEI}p") if p.get("n") == "coverage"]: pd.remove(p)
    p = ET.SubElement(pd, f"{TEI}p"); p.set("n", "coverage")
    p.text = (f"Translated one top-level division at a time: this file holds {len(present)} of the Greek's {len(order)} "
              f"({compact(present) or 'none'}); still to come: {compact(missing) or 'none'}. "
              + ("The file is complete." if not missing else "The file grows as each is finished."))
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


BREAKS = {f"{TEI}pb", f"{TEI}lb", f"{TEI}cb"}

def retained_text(el, keep_del=False):
    """The passage's text as the adapter reads it: an element the adapter skips (`sources.not_text`:
    apparatus such as a note, a variant reading or an editor's `surplus`; a variant `seg`; a `del`
    unless the work keeps deletions) contributes nothing, a break element only its tail. A line an
    editor deleted whole, or one that is only a `surplus` reading with the editor's note, has no
    retained text, so no English is owed for it; the viewer shows the Greek line without a
    counterpart. A prose paragraph (`sources.PROSE_BLOCKS`) nobody tagged as another language that is
    the editor's prose (`sources.editors_prose`: ten or more Latin-script words, four times its Greek)
    contributes nothing either, as the adapter drops it whole, Greek titles quoted inside included; a block
    closing with an apparatus abbreviation loses its last clause, the editor's note (`sources._cut_final_note`),
    and a collation entry that is a block of its own contributes nothing.
    The adapter and the exporter ask the same functions, so a passage the adapter dropped never
    blocks the export. The one passage the adapter reads and the exporter does not count is a unit
    whose text lies only inside notes (`sources.TEIEdition._note_body`): its English is served when
    the run has it and not demanded when the run was chunked before that rule."""
    def walk(e):
        if sources.not_text(e, keep_del) or e.tag in BREAKS: return ""
        t = (e.text or "") + "".join(walk(c) + (c.tail or "") for c in e)
        tag = e.tag.rsplit("}", 1)[-1]
        if tag in sources.PROSE_BLOCKS and sources.editors_prose(t) and not any(x.get(sources.XML_LANG) for x in e.iter()): return ""
        if tag in sources.PROSE_BLOCKS or tag == "l":                      # the editor's note closing a block, as the adapter cuts it
            flat = re.sub(r"\s+", " ", t).strip(); cut = sources._cut_final_note(flat)
            if cut != flat: t = cut
        return t
    return walk(el).strip()


def duplicate_ids(root):
    """The xml:id values defined more than once in `root`, sorted. ElementTree accepts them; libxml2,
    which the viewer's resolver parses with, raises "ID already defined" and the file is dropped."""
    ids = collections.Counter(el.get(XML_ID) for el in root.iter() if el.get(XML_ID))
    return sorted(i for i, n in ids.items() if n > 1)


def validate(xml, greek_root, pats, passages, cfg, greek_path=None):
    root = ET.fromstring(xml)                        # well-formedness
    twice = duplicate_ids(root)
    if twice: raise SystemExit(f"export refused: xml:id defined twice, e.g. {twice[:5]}; libxml2 (the viewer's parser) rejects the file")
    got = resolve_all(root, scheme(root)[1])         # by the written file's own scheme, as the viewer reads it (the Greek's may cite through @type='edition')
    want = [p["ref"] for p in passages]
    missing = [r for r in want if r not in got]
    if missing: raise SystemExit(f"export refused: {len(missing)} reference(s) not found by the citation scheme after writing, e.g. {missing[:5]}")
    greek_els = resolve(greek_root, pats); greek = list(greek_els)
    keep_del = bool(cfg.get("source", {}).get("keep_del"))
    # a passage whose retained text has no countable word (Dio Chrysostom 11.138 is a lone full stop)
    # is skipped by the chunker on the same rule and owes no English
    L = langs.get(cfg["source_lang"]) if cfg.get("source_lang") else langs.Lang()
    owed = lambda r: r not in greek_els or bool(L.count(retained_text(greek_els[r], keep_del)))
    # lacuna dots alone are no text: an English passage without a word is refused where its Greek has words
    # (a draft echoing a passage's printed dots) and allowed where the Greek passage is itself lacuna dots
    # alone (a verse line the edition prints as "……" for lost lines, aligned under its own reference)
    empty = [r for r in want if not re.search(r"\w", " ".join(got[r].itertext())) and owed(r)]
    if empty: raise SystemExit(f"export refused: {len(empty)} passage(s) without text, e.g. {empty[:5]}")
    covered = {r for p in passages for r in p.get("covers") or [p["ref"]]}
    # a passage inside a division the adapter does not read (the edition's own index, addenda or sigla
    # cited as a chapter of the work; a commentary beside the text) owes no English either, nor does one
    # in a division that is the editor's prose throughout (sources.editors_divisions, asked of the blocks
    # the adapter reads from the same file: an excursus or a Latin version cited as a chapter)
    parent = {c: p for p in greek_root.iter() for c in p}
    def unread(el):
        while el is not None:
            if sources.unread(el, parent): return True
            el = parent.get(el)
        return False
    editors = sources.editors_divisions(sources.TEIEdition(greek_path, keep_del).blocks()) if greek_path else set()
    absent = [r for r in greek if r not in covered and not unread(greek_els[r]) and not sources.under(r, editors) and L.count(retained_text(greek_els[r], keep_del))]
    ranged = bool(cfg.get("source", {}).get("range"))
    if absent and not ranged and not cfg.get("_allow_partial"):
        raise SystemExit(f"export refused: {len(absent)} Greek passage(s) with words have no English (e.g. {absent[:5]}); a partial translation never enters the viewer. "
                         "Range trials are exempt; --allow-partial overrides.")
    order = [r for r in greek if r in got]            # leaf-level passages must follow the Greek order, once each
    cited = [r for r in want if r in greek]
    if order != cited:
        twice = sorted(r for r, n in collections.Counter(cited).items() if n > 1)
        at = next((i for i, (a, b) in enumerate(zip(cited, order)) if a != b), min(len(cited), len(order)))
        raise SystemExit("export refused: the English passages are not in the Greek order" + (f"; cited more than once: {twice[:5]}" if twice else "") +
                         f"; first divergence at English passage {at + 1}: English {cited[at:at + 3]}, Greek {order[at:at + 3]}")


# ------------------------------------------------------------------ __cts__.xml and commit message
def cts_prefix(text):
    """The namespace prefix the `__cts__.xml` file uses for the CTS inventory elements ("ti:" in
    nearly every Perseus file, "cts:" in a few, "" for a default namespace), read from its work element."""
    m = re.search(r"<(\w+:)?work\b", text)
    if not m: raise SystemExit("__cts__.xml has no work element")
    return m.group(1) or ""


def cts_entry(trans_urn, work_urn, label_text, description, prefix="ti:"):
    return (f'  <{prefix}translation urn={quoteattr(trans_urn)} workUrn={quoteattr(work_urn)} xml:lang="eng">\n'
            f'    <{prefix}label xml:lang="eng">{escape(label_text)}</{prefix}label>\n'
            f'    <{prefix}description xml:lang="eng">{escape(description)}</{prefix}description>\n'
            f'  </{prefix}translation>\n')


def insert_cts(text, trans_urn, entry_xml):
    """Idempotent: an existing entry for the same URN is replaced; otherwise added before the closing
    work element, whatever namespace prefix the file uses (the entry must use the same prefix: cts_prefix)."""
    p = re.escape(cts_prefix(text))
    text = re.sub(r"[ \t]*<%stranslation\b[^>]*urn=\"%s\"[^>]*>.*?</%stranslation>\s*\n?" % (p, re.escape(trans_urn), p), "", text, flags=re.S)
    i = text.rfind(f"</{cts_prefix(text)}work>")
    if i < 0: raise SystemExit(f"__cts__.xml has no </{cts_prefix(text)}work> element")
    return text[:i].rstrip("\n") + "\n" + entry_xml + text[i:]


def description_line(cfg, man, greek_desc, mode, effort=None, quality=""):
    """The library entry's one line: method, source, provenance, the quality clause (quality_short) and the mode."""
    models = ", ".join(man.get("models", {}))
    src = cfg.get("source", {})
    if src.get("repo"): origin = f"{os.path.basename(os.path.normpath(src['repo']))} {source_version(src)} fetched {src.get('fetched', '?')}"
    else: origin = f"source read by the {src.get('adapter', '?')} adapter" + (f" ({src['site']})" if src.get("site") else "")
    d = (f"Machine translation by translate_kit {man.get('kit_version', '?')} ({models}), {method_text(man, effort)}, from {greek_desc}; "
         f"{origin}. No published translation used.")
    return d + quality + (" Development-mode trial, not a release." if mode != "production" else "")


# ------------------------------------------------------------------ a source edition for a work without a native scheme
LANG_NAMES = {"ara": "Arabic", "per": "Persian", "lat": "Latin", "grc": "Greek", "heb": "Hebrew", "eng": "English"}

def chunk_text_xml(text, heading_marker):
    """A chunk's source text as TEI content: heading lines (the adapter's marker) become `head`,
    blank-line paragraphs become `p`."""
    out = []
    for para in re.split(r"\n\s*\n", text.strip()):
        para = para.strip()
        if not para: continue
        lines = [l.strip() for l in para.split("\n") if l.strip()]
        heads = [l for l in lines if l.startswith(heading_marker)]
        body = [l for l in lines if not l.startswith(heading_marker)]
        out += [f"<head>{escape(h[len(heading_marker):].strip())}</head>" for h in heads]
        if body: out.append(f"<p>{escape(' '.join(' '.join(body).split()))}</p>")
    return out

def make_source_edition(workdir, cfg, entry, today):
    """TEI of the source text in the kit's chunk scheme (chapter = adapter unit, section = chunk), with
    the textgroup and work inventory files, for a work whose source has no CTS edition (a web text):
    the translation is then exported against it like against any Perseus edition, and the viewer shows
    the two aligned section by section. Returns {relative path under data/: xml}."""
    chunks = read_json(f"{workdir}/chunks.json")
    units_path = f"{workdir}/src/units.json"
    fetched = datetime.date.fromtimestamp(os.path.getmtime(units_path)).isoformat() if os.path.exists(units_path) else "?"
    edition_urn = entry["edition_urn"]; work_urn = entry.get("work_urn") or edition_urn.rsplit(".", 1)[0]
    tg_urn = work_urn.rsplit(".", 1)[0]
    tg, wk = work_urn.split(":")[-1].split(".")
    ed = edition_urn.rsplit(".", 1)[1]
    lang = entry.get("lang") or (re.match(r"kit-([a-z]+)\d", ed).group(1) if re.match(r"kit-([a-z]+)\d", ed) else "und")
    lang_name = cfg.get("source_lang_name") or LANG_NAMES.get(lang, lang)
    title, author = entry.get("title") or cfg.get("title", ""), entry.get("author") or cfg.get("author", "")
    src = cfg.get("source", {}); marker = cfg.get("heading_marker", "§")
    pages = list(src.get("toc", [])) + list(src.get("page", []))
    source_desc = (f"{author}. {title}. {lang_name} text read by the translate_kit {src.get('adapter', '?')} adapter"
                   + (f" from {src['adapter']} site {src['site']}" if src.get("site") else "")
                   + (f", {len(pages)} source page(s)" if pages else "") + f", fetched {fetched}."
                   + (f" {src['notes']}" if src.get("notes") else ""))
    body = []
    chapter = None
    for c in chunks:
        m = re.match(r"U(\d+)\.(\d+)$", c["id"])
        if not m: raise SystemExit(f"chunk id {c['id']!r} is not U<unit>.<chunk>; the chunk scheme needs the kit's ids")
        ch, sec = int(m.group(1)) + 1, int(m.group(2)) + 1
        if ch != chapter:
            if chapter is not None: body.append("</div>")
            body.append(f'<div type="textpart" subtype="chapter" n="{ch}" xml:base={quoteattr(edition_urn)}>'); chapter = ch
        body.append(f'<div type="textpart" subtype="section" n="{sec}" xml:base={quoteattr(f"{edition_urn}:{ch}")}>')
        body += chunk_text_xml(c["text"], marker) or ["<p/>"]
        body.append("</div>")
    if chapter is not None: body.append("</div>")
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0">
<teiHeader xml:lang="eng">
<fileDesc>
<titleStmt><title>{escape(title)}</title><author>{escape(author)}</author>
<editor role="compiler">translate_kit (source edition in the kit's chunk scheme)</editor></titleStmt>
<publicationStmt><publisher>{escape(cfg.get('publisher', 'the owner of this repository'))}</publisher><date when={quoteattr(today)}>{escape(today)}</date>
<idno type="urn">{escape(edition_urn)}</idno>
<availability><p>The source text is in the public domain; this TEI arrangement is available under a Creative Commons Attribution-ShareAlike 4.0 International License.</p></availability></publicationStmt>
<sourceDesc><bibl>{escape(source_desc)}</bibl></sourceDesc>
</fileDesc>
<encodingDesc>
<refsDecl n="CTS">
<cRefPattern n="section" matchPattern="(\\w+).(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1']/tei:div[@n='$2'])"><p>This pointer pattern extracts chapter and section.</p></cRefPattern>
<cRefPattern n="chapter" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1'])"><p>This pointer pattern extracts chapter.</p></cRefPattern>
</refsDecl>
<p>Chapters are the units the adapter read (one per source page or chapter heading); sections are the kit's translation chunks, so a translation exported against this edition aligns section by section.</p>
</encodingDesc>
<profileDesc><langUsage><language ident={quoteattr(lang)}>{escape(lang_name)}</language></langUsage></profileDesc>
</teiHeader>
<text>
<body>
<div type="edition" n={quoteattr(edition_urn)} xml:lang={quoteattr(lang)}>
{chr(10).join(body)}
</div>
</body>
</text>
</TEI>
"""
    ET.fromstring(xml)                                                     # well-formed
    tg_xml = textgroup_xml(tg_urn, author or tg)
    ed_entry = (f'  <ti:edition urn={quoteattr(edition_urn)} workUrn={quoteattr(work_urn)} xml:lang={quoteattr(lang)}>\n'
                f'    <ti:label xml:lang="eng">{escape(title)} ({escape(lang_name)} text)</ti:label>\n'
                f'    <ti:description xml:lang="eng">{escape(source_desc)} Cited by chapter (adapter unit) and section (translation chunk).</ti:description>\n'
                f'  </ti:edition>\n')
    wk_xml = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
              f'<ti:work xmlns:ti="http://chs.harvard.edu/xmlns/cts" groupUrn={quoteattr(tg_urn)} urn={quoteattr(work_urn)} xml:lang={quoteattr(lang)}>\n'
              f'  <ti:title xml:lang="eng">{escape(title)}</ti:title>\n{ed_entry}</ti:work>\n')
    return {f"{tg}/__cts__.xml": tg_xml, f"{tg}/{wk}/__cts__.xml": wk_xml, f"{tg}/{wk}/{tg}.{wk}.{ed}.xml": xml}


def textgroup_xml(tg_urn, name):
    """The inventory file of a text group (`data/<group>/__cts__.xml`): the resolver lists a group's
    works only under such a file."""
    return (f'<ti:textgroup xmlns:ti="http://chs.harvard.edu/xmlns/cts" urn={quoteattr(tg_urn)}>\n'
            f'  <ti:groupname xml:lang="eng">{escape(name)}</ti:groupname>\n</ti:textgroup>\n')


def ensure_textgroup(workdir, clone, tg, work_urn, name, cts_text, dry):
    """Write the text group's `__cts__.xml` into the clone when it has none, so the viewer lists the
    work (its resolver drops a group directory without that file, and every work in it, without a
    message). The group is named by the work's author as the kit knows it, else by the `dc:creator`
    of the work's own inventory file, else by the group id. Survey of the three corpora (2026-11-16):
    canonical-greekLit 100 groups and First1KGreek 309 groups all have the file; of the PTA's 23
    groups one has none, upstream too. Returns the path written, or None when the file exists."""
    target = os.path.join(clone, "data", tg, "__cts__.xml")
    if os.path.exists(target): return None
    m = re.search(r"<dc:creator[^>]*>(.*?)</dc:creator>", cts_text, re.S)
    name = name or (" ".join(m.group(1).split()) if m else "") or tg
    xml = textgroup_xml(work_urn.rsplit(".", 1)[0], name)
    os.makedirs(f"{workdir}/export", exist_ok=True)
    open(f"{workdir}/export/{tg}.__cts__.xml", "w", encoding="utf-8").write(xml)
    if dry: return None
    os.makedirs(os.path.dirname(target), exist_ok=True)
    open(target, "w", encoding="utf-8").write(xml)
    return target


def ensure_source_edition(workdir, cfg, clone, entry, today, dry):
    """Write the built source edition and inventory files into the clone unless they exist (an inventory
    file that exists but lacks the edition entry gets it); with --dry-run they go to the work's export
    directory only. Returns the path of the edition file to export against."""
    files = make_source_edition(workdir, cfg, entry, today)
    os.makedirs(f"{workdir}/export", exist_ok=True)
    ed_rel = next(k for k in files if not k.endswith("__cts__.xml"))
    for rel, xml in files.items():
        copy = f"{workdir}/export/{rel.replace('/', '.')}"
        target = os.path.join(clone, "data", rel)
        if os.path.exists(target) and rel.endswith("__cts__.xml") and "<ti:edition" in xml:
            text = open(target, encoding="utf-8").read()
            ed_urn = re.search(r'<ti:edition urn="([^"]+)"', xml).group(1)
            if ed_urn not in text:
                entry_xml = xml[xml.index("  <ti:edition"):xml.index("</ti:work>")]
                xml = insert_cts(text, ed_urn, entry_xml)
            else: xml = text
        elif os.path.exists(target) and rel.endswith("__cts__.xml"): xml = open(target, encoding="utf-8").read()
        open(copy, "w", encoding="utf-8").write(xml)
        if not dry and (not os.path.exists(target) or rel.endswith("__cts__.xml")):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            open(target, "w", encoding="utf-8").write(xml)
    return (os.path.join(clone, "data", ed_rel) if not dry and os.path.exists(os.path.join(clone, "data", ed_rel))
            else f"{workdir}/export/{ed_rel.replace('/', '.')}")


# ------------------------------------------------------------------ driver
def export(workdir, clone, label="kit-eng1", dry=False, allow_partial=False):
    cfg = read_json(f"{workdir}/work.json")
    if allow_partial: cfg["_allow_partial"] = True
    stem = os.path.splitext(cfg.get("output_name", "translation.md"))[0]
    entries = read_json(f"{workdir}/out/{stem}.cts.json")
    man = {}
    mp = f"{workdir}/work/manifest.jsonl"
    if os.path.exists(mp):
        for line in open(mp, encoding="utf-8"):
            if line.strip(): man = json.loads(line)
    mode = man.get("mode") or cfg.get("mode") or "development"
    today = datetime.date.today().isoformat()
    written, lines = [], []
    os.makedirs(f"{workdir}/export", exist_ok=True)
    works = collections.OrderedDict()                # one translation file per work, whatever the number of its Greek edition files
    for e in entries: works.setdefault(e.get("work_urn") or e["edition_urn"].rsplit(".", 1)[0], []).append(e)
    for work_urn, es in works.items():
        tg, wk = work_urn.split(":")[-1].split(".")[:2]
        wdir = os.path.join(clone, "data", tg, wk)
        paths = []
        for e in es:
            ed = e["edition_urn"].split(":")[-1].split(".")[2]
            greek_path = os.path.join(wdir, f"{tg}.{wk}.{ed}.xml")
            built = e.get("scheme") == "chunks"
            if built: greek_path = ensure_source_edition(workdir, cfg, clone, e, today, dry)
            if not os.path.exists(greek_path): raise SystemExit(f"source edition file not found: {greek_path}")
            paths.append(greek_path)
        rng = (cfg.get("source") or {}).get("range")
        out_path = os.path.join(wdir, f"{tg}.{wk}.{label}.xml")
        part = quality_part(workdir, cfg); parts = [part] if part else []
        if rng and os.path.exists(out_path):             # a book joining the file: the other books' records stay, its own is replaced
            parts = [p for p in quality_parts_of(open(out_path, encoding="utf-8").read()) if p["n"] != (part or {}).get("n")] + parts
        gate = (cfg.get("queue") or {}).get("gate") or None       # the queue's reference record (runqueue.record_gate)
        xml, trans_urn = build_file(cfg, man, paths, es, label, mode, today, quality_note_xml(parts, gate))
        e = es[0]
        cts_path = os.path.join(wdir, "__cts__.xml")
        if built and not os.path.exists(cts_path): cts_path = f"{workdir}/export/{tg}.{wk}.__cts__.xml"
        cts_text = open(cts_path, encoding="utf-8").read()
        pfx = re.escape(cts_prefix(cts_text))
        descs = []
        for x in es:
            m = re.search(r"<%sedition[^>]*urn=\"%s\"[^>]*>.*?<%sdescription[^>]*>(.*?)</%sdescription>" % (pfx, re.escape(x["edition_urn"]), pfx, pfx), cts_text, re.S)
            d = " ".join(m.group(1).split()) if m else x["edition_urn"]
            if d not in descs: descs.append(d)
        greek_desc = "; ".join(descs)
        mt = re.search(r"<%stitle[^>]*>(.*?)</%stitle>" % (pfx, pfx), cts_text, re.S)
        title = e.get("title_en") or e.get("title") or (mt.group(1).strip() if mt else cfg.get("title", ""))   # the English title when the kit made one
        label_text = title + f" — kit translation, {e.get('effort') or 'high'} effort" + (" (development)" if mode != "production" else "")
        entry = cts_entry(trans_urn, work_urn, label_text, description_line(cfg, man, greek_desc, mode, e.get("effort"), quality_short(quality_summary(parts, gate))), cts_prefix(cts_text))
        new_cts = insert_cts(cts_text, trans_urn, entry)
        group_file = ensure_textgroup(workdir, clone, tg, work_urn, e.get("author") or cfg.get("author", ""), cts_text, dry)
        merged = ""
        if rng:                                          # a book run on its own: joins the work's file under this label, and the file says what it holds
            every = [os.path.join(wdir, os.path.basename(f["path"])) for f in (cfg.get("source") or {}).get("files") or [] if isinstance(f, dict)
                     and os.path.basename(f["path"]).startswith(f"{tg}.{wk}.")]   # the work's every edition file: a range may lie in one of several
            order_roots = [ET.parse(p).getroot() for p in (every if all(os.path.exists(p) for p in every) and every else paths)]
            if os.path.exists(out_path):
                xml = merge_ranged(xml, open(out_path, encoding="utf-8").read(), order_roots, rng)
                mroot = ET.fromstring(xml); all_refs = [{"ref": r} for r in resolve_all(mroot, scheme(mroot)[1])]
                for root in order_roots: validate(xml, root, scheme(root)[1], all_refs, cfg)
                merged = f"; merged into the file's other {len(all_refs) - sum(len(x['passages']) for x in es)} passage(s)"
            xml = coverage_note(xml, order_roots)
        # always keep a copy in the work directory; write into the clone unless --dry-run
        copy = f"{workdir}/export/{tg}.{wk}.{label}.xml"
        open(copy, "w", encoding="utf-8").write(xml)
        open(f"{workdir}/export/{tg}.{wk}.__cts__.xml", "w", encoding="utf-8").write(new_cts)
        if not dry:
            os.makedirs(wdir, exist_ok=True)
            open(out_path, "w", encoding="utf-8").write(xml)
            open(os.path.join(wdir, "__cts__.xml"), "w", encoding="utf-8").write(new_cts)
        written += [out_path, cts_path] + ([group_file] if group_file else [])
        for x in es:
            lines.append(f"{trans_urn}" + (f" (from {x['edition_urn'].split('.')[-1]})" if len(es) > 1 else "") +
                         f": {len(x['passages'])} passages, {sum(len(p['text'].split()) for p in x['passages'])} English words" + merged)
    msg = (f"Add {label} machine translation: {cfg.get('title', stem)} ({cfg.get('author', '')})\n\n" + "\n".join(lines) +
           f"\n\nMode: {mode}. translate_kit {man.get('kit_version', '?')} {man.get('kit_commit', '?')}; models " +
           "; ".join(f"{t} {d}" for t, d in man.get("models", {}).items()) +
           f"\nGreek source: {cfg.get('source', {}).get('repo', '?')} commit {cfg.get('source', {}).get('commit', '?')}\n"
           "No published translation used as input. Files:\n" + "\n".join(f"  {p}" for p in written) + "\n")
    open(f"{workdir}/COMMIT_MSG.txt", "w", encoding="utf-8").write(msg)
    print(("[dry run] " if dry else "") + "\n".join(lines))
    print(f"commit message drafted in {workdir}/COMMIT_MSG.txt; the user commits" + (" (nothing written into the clone)" if dry else ""))
    return written


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True); ap.add_argument("--into", required=True, help="path of the clone to write into")
    ap.add_argument("--label", default="kit-eng1"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-partial", action="store_true")
    a = ap.parse_args()
    export(a.work, a.into, a.label, a.dry_run, a.allow_partial)


if __name__ == "__main__":
    main()
