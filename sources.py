#!/usr/bin/env python3
"""
Source adapters: turn a text into <work>/src/units.json, the kit's input format:

  [{"id": "U000", "source": "<where it came from>", "title": "<heading or null>",
    "blocks": [["h", "heading text"], ["p", "paragraph text"], ...]}, ...]

A block of a cited edition carries its citation as a third element and, when the encoder
tagged words in it as another language (xml:lang: an editor's Latin ascription above an
epigram, a quoted Latin word), their count as a fourth: deliberate foreign words are not a
leaking apparatus, so the queue's Latin-share check leaves them out.

Only the author's text belongs in units.json. Editorial apparatus (modern footnotes,
introductions, notes) must be removed here: it may be under copyright even when the
work itself is in the public domain.

  sources.py fetch --work DIR
      Rebuild src/units.json from the "source" block of DIR/work.json (the reproducible
      way: the config records exactly where the text came from). Example block:
        "source": {"adapter": "wikisource", "site": "ar", "toc": [...], "page": [...],
                   "chapter_regex": "..."}
        "source": {"adapter": "text", "files": ["src/book1.txt"], "heading_regex": "..."}
      Relative file paths are resolved against DIR.

  sources.py text --work DIR FILE [FILE ...] [--heading-regex RE]
      Plain UTF-8 files, one unit per file, paragraphs separated by blank lines.
      Lines starting with '#' (Markdown) or matching --heading-regex become headings.

  sources.py wikisource --work DIR --site ar [--toc PAGE ...] [--page PAGE ...]
      [--chapter-regex RE]
      --toc pages: every [[link]] in the page's list items is fetched in order (per-chapter
      subpages). Append "+intro" to a TOC page name to also keep the page's own text
      (e.g. a section heading and introductory line above the list).
      --page pages: fetched as full text. Processed in the order given; --toc first.
      Editorial footnotes (<ref>, reference lists), headers and navigation are removed;
      redirects and identical units are de-duplicated; where a unit's chapter heading
      reappears among the first headings of the next unit, the earlier (abridged) copy
      is cut. Raw API responses are cached in src/raw/ (each page fetched once).

  sources.py cts --work DIR --repo CLONE --urn URN [--urn ...] [--range R] [--keep-del] [--update]
      EpiDoc TEI editions from a local clone of PerseusDL/canonical-greekLit or
      OpenGreekAndLatin/First1KGreek (never the network). A URN names an edition
      (data/<tg>/<work>/<tg>.<work>.<ed>.xml), a work (all its Greek editions) or a
      textgroup (all its works). The text is the div whose n is the CTS URN, whatever
      its type (edition; commentary in a few First1K files); a translation, apparatus
      or commentary div beside it is not. Passages are cited by the file's own CTS refsDecl
      patterns, so what the adapter cites the viewer can resolve; blocks carry the
      citation as a third element: ["p", text, "3.12.4"]. Modern apparatus (notes,
      variants, bibliography, page and line breaks) is removed; editorial deletions
      are omitted unless --keep-del; lacunae become "[…]"; words split across printed
      line ends (a `lb`, a `pb`, or a line end of the file) are joined. --range "1" or "1.1-1.17" keeps only that slice (trials).
      work.json records the clone commit and the SHA-256 of every file read; a later
      fetch refuses to run on a changed file unless --update is given.
"""
import argparse, hashlib, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from util import read_json, read_text, write_json

UA = "translate_kit/1.0 (personal research; public-domain texts only)"


def save(work, units):
    final, hashes = [], set()
    for u in units:
        h = hashlib.sha256("\n".join(b[1] for b in u["blocks"]).encode()).hexdigest()
        if h in hashes or not u["blocks"]:
            sys.stderr.write(f"  duplicate/empty unit skipped: {u['source']}\n"); continue
        hashes.add(h); final.append(u)
    for i, u in enumerate(final): u["id"] = f"U{i:03d}"
    os.makedirs(f"{work}/src", exist_ok=True)
    write_json(f"{work}/src/units.json", final, indent=1)
    words = sum(len(b[1].split()) for u in final for b in u["blocks"])
    print(f"{len(final)} units, ~{words} words -> {work}/src/units.json")
    for u in final:
        w = sum(len(b[1].split()) for b in u["blocks"]); hs = sum(b[0] == "h" for b in u["blocks"])
        print(f"  {u['id']} {w:7d}w {hs:4d}h  {u['source'][-70:]}")


# ---------------------------------------------------------------- plain text
def from_text(work, files, heading_regex=None):
    hre = re.compile(heading_regex) if heading_regex else None
    units = []
    for f in files:
        txt = read_text(f).replace("\r\n", "\n")
        blocks = []
        for para in re.split(r"\n\s*\n", txt):
            para = para.strip()
            if not para: continue
            first, _, rest = para.partition("\n")
            if first.startswith("#") or (hre and hre.match(first.strip())):
                blocks.append(["h", first.lstrip("#").strip()])
                if rest.strip(): blocks.append(["p", re.sub(r"\s+", " ", rest).strip()])
            else:
                blocks.append(["p", re.sub(r"\s+", " ", para)])
        units.append({"source": os.path.basename(f), "title": None, "blocks": blocks})
    save(work, units)


# ---------------------------------------------------------------- wikisource
_STRIP = [".ws-noexport", ".noprint", ".wst-header", ".ws-header", ".metadata", ".ws-author",
          ".ws-title", ".notes", "style", "script", ".mw-editsection", "sup.reference",
          "sup", ".reference", ".references", "ol.references", ".mw-references-wrap",
          ".mw-cite-backlink", "table", ".navbox", ".catlinks", ".mw-empty-elt"]
_NOTE_LABELS = {"حواش", "حواشي", "الحواشي", "المراجع", "هوامش", "الهوامش", "Notes", "Références", "References"}


class Wiki:
    def __init__(self, work, site):
        self.api = f"https://{site}.wikisource.org/w/api.php"
        self.raw = f"{work}/src/raw"; os.makedirs(self.raw, exist_ok=True)

    def call(self, params, tries=10):
        url = f"{self.api}?{urllib.parse.urlencode({**params, 'format': 'json', 'maxlag': 5})}"
        for a in range(tries):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=120) as r:
                    d = json.load(r)
                time.sleep(4)                                     # polite spacing
                return d
            except urllib.error.HTTPError as e:                  # honour Retry-After on 429/503
                wait = int(e.headers.get("Retry-After") or 0) or min(30 * 2 ** a, 600)
                sys.stderr.write(f"  retry {a+1}: {e}; waiting {wait}s\n"); time.sleep(wait)
            except Exception as e:
                sys.stderr.write(f"  retry {a+1}: {e}\n"); time.sleep(min(30 * 2 ** a, 600))
        raise RuntimeError(url)

    def cached(self, kind, title, params):
        f = f"{self.raw}/{kind}_{hashlib.sha1(title.encode()).hexdigest()[:12]}.json"
        if not os.path.exists(f):
            d = self.call(params); d["_title"] = title
            write_json(f, d)
        return read_json(f)

    def wikitext(self, title):
        d = self.cached("wt", title, {"action": "query", "prop": "revisions", "rvprop": "content",
                                      "rvslots": "main", "redirects": 1, "titles": title})
        p = next(iter(d["query"]["pages"].values()))
        return p["revisions"][0]["slots"]["main"]["*"]

    def html(self, title):
        d = self.cached("html", title, {"action": "parse", "prop": "text", "redirects": 1, "page": title})
        return d["parse"]["text"]["*"], d["parse"]["title"]


def clean_blocks(html, chapter_re):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one(".mw-parser-output") or soup
    for sel in _STRIP:
        for el in root.select(sel): el.decompose()
    out = []
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "dd", "li", "blockquote", "center"]):
        if el.name == "p" and el.find_parent(["li", "dd", "blockquote", "center"]): continue
        raw = el.get_text(" ").strip()
        t = re.sub(r"\s+", " ", raw).strip()
        if not t or t in _NOTE_LABELS: continue
        if el.name in ("h1", "h2", "h3", "h4"):
            out.append(["h", t]); continue
        first, _, rest = raw.partition("\n")             # chapter title on a paragraph's first line
        if rest.strip() and chapter_re and chapter_re.match(first.strip()) and len(first.split()) <= 40:
            out.append(["h", re.sub(r"\s+", " ", first).strip()])
            t = re.sub(r"\s+", " ", rest).strip()
        out.append(["p", t])
    return out


def from_wikisource(work, site, tocs, pages, chapter_regex):
    wk, chre = Wiki(work, site), (re.compile(chapter_regex) if chapter_regex else None)
    units, seen = [], set()
    for toc in tocs:
        intro = toc.endswith("+intro")
        toc = toc[:-len("+intro")] if intro else toc
        if intro:                                   # the TOC page's own text (minus its list)
            html, canon = wk.html(toc)
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            for el in soup.select("ul, ol"): el.decompose()
            blocks = clean_blocks(str(soup), chre)
            if blocks:
                units.append({"source": canon, "title": None, "blocks": blocks})
        # only links in list items: header templates also carry prev/next/parent links
        wt = wk.wikitext(toc)
        listed = "\n".join(l for l in wt.splitlines() if l.lstrip().startswith(("*", "#")))
        for link in [m.split("|")[0].strip() for m in re.findall(r"\[\[([^\]]+)\]\]", listed)
                     if ":" not in m.split("|")[0]]:
            html, canon = wk.html(link)
            if canon in seen:
                sys.stderr.write(f"  redirect duplicate skipped: {link} -> {canon}\n"); continue
            seen.add(canon)
            units.append({"source": canon, "title": canon.split("/")[-1], "blocks": clean_blocks(html, chre)})
    for page in pages:
        html, canon = wk.html(page)
        if canon in seen: continue
        seen.add(canon)
        units.append({"source": canon, "title": None, "blocks": clean_blocks(html, chre)})
    # overlap: earlier unit ends with an abridged copy of what the next unit opens with
    hkey = lambda t: re.sub(r"\W|_|و(?=ال)", "", t.replace("أ", "ا").replace("إ", "ا"))
    for a, b in zip(units, units[1:]):
        nxt = {hkey(t) for k, t, *_ in b["blocks"][:3] if k == "h"}
        for i, (k, t, *_) in enumerate(a["blocks"]):
            if k == "h" and hkey(t) in nxt:
                n = sum(len(x[1].split()) for x in a["blocks"][i:])
                sys.stderr.write(f"  overlap: cut {n} words from end of {a['source']} (fuller copy follows)\n")
                a["blocks"] = a["blocks"][:i]; break
    save(work, units)


# ---------------------------------------------------------------- CTS TEI (Perseus, First1K)
import copy, subprocess, xml.etree.ElementTree as ET

TEI = "http://www.tei-c.org/ns/1.0"
CTS = "http://chs.harvard.edu/xmlns/cts"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
_HOMOGLYPHS = str.maketrans("ABEZHIKMNOPTYX", "ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ")   # Latin capitals with a Greek look-alike
GREEK_WORD = re.compile(r"[Ͱ-Ͽἀ-῿]+")
LATIN_WORD = re.compile(r"[A-Za-z]{2,}")            # the same pattern as the queue's input check
GREEK_LETTERS2 = re.compile(r"[Ͱ-Ͽἀ-῿]{2,}")
APP_ABBREV = re.compile(r"(?<![A-Za-z])(?:cod|codd|om|add|del|coni|corr|secl|suppl|fort|leg|lac|cett|rell|edd|vulg)\.", re.I)   # the abbreviation half of APPARATUS below
PAREN = re.compile(r"\s*[(\[{|]([^()\[\]{}|]{1,40})[)\]}{|]")   # parentheses, square brackets, curly braces, or an OCR's "|" for any
def _editor_ref(m, greek=False):
    """An editor's reference printed in the text in parentheses, brackets or braces: "(p. 45)", "(Il. 2, 3)",
    "(β 318 — 20)", "(Gen. 1, 2)", "(fr. 3)", "(2)", "[p. 169 Fr.]", "[ p. 1 71 |", "{Α 2}", "{α 1 seq.}"
    (Uhlig's Apollonius, 400 braces); 34,600 in 324 Perseus and First1K files. No ancient author writes
    Arabic digits: a parenthesis with a digit and no Greek word of two letters is the editor's and goes. In
    a Greek edition one with a Latin word of two letters and no Greek word is the editor's too ("(ibid.)",
    "(fr. Ahrens)", "(IV)", "(sub finem)"; 2,380 in 223 files). "[…]", an editor's deletion in brackets
    and a Greek letter in braces ("{α}") stay. A parenthesis holding an apparatus abbreviation is the
    editor's variant reading or note whatever else is in it ("(… cod.)", "(leg. …)", "(… add. Gu.)",
    "[… del. Reiske]"; 119 in 27 files of the two clones, 44 "cod.", 37 "add.", 16 "leg.") and goes."""
    c = m.group(1)
    if APP_ABBREV.search(c): return ""
    if GREEK_LETTERS2.search(c): return m.group(0)
    return "" if re.search(r"\d", c) or (greek and re.search(r"[A-Za-z]{2}", c)) else m.group(0)
_GL = r"[Ͱ-Ͽἀ-῿]"
_PAGE_REF = r"(?<![A-Za-z])(?:p[.,]\s*\d{1,4}(?:\s*[a-e](?![A-Za-z])(?:\s*\d{1,2}(?!\d))?|,\s*\d{1,3}(?!\d))?|(?<![\d.,])\d{3,4}\s*[ab](?![A-Za-z])\s*\d{1,2}(?!\d))(?:\s*sqq?\.)?"
PAGE_REF = re.compile(rf"{_PAGE_REF}(?:\s+[A-Z][a-z]{{0,6}}\.(?![A-Za-z]))?")
"""An editor's page reference printed in a Greek edition's text: the Bekker page, column and line of the
Aristotle passage a commentary's lemma opens with ("p. 338a20 Περὶ …", "p. 15 a 13", also bare
"273b 5."; Stüve's Olympiodorus has 790; 6,459 with "p." in 38 files and 3,447 bare in 34, nearly all
commentaries on Aristotle), a Stephanus page and letter ("p. 264 d", 269 in 9 files), a page alone or a
page and line ("p. 18", "p. 206, 6"; 3,844 in 138 files), with a following "sq."/"sqq.". No ancient
author writes "p." or Arabic digits; the Latin letter after the digits is the column, not a word. An editor's
name abbreviated after the page ("p. 315 Sch.", "p. 246 Gaisf.", "p. 49,12 Pors."; 779 in 43 files of the Perseus and
First1K clones, every one the editor of the edition cited: Bruns., Wendl., Pott., Kemke., Sudh., Diels., Gaisf.) goes
with the page."""
MARK_GLUED = re.compile(rf"(?<![\d.,:/A-Za-z])[1-9]\d?(?={_GL})")           # "2ἘΠΙ", "φιλονε3ικοῦσιν": a footnote mark printed against a word, or an OCR's digit inside one
MARK_FREE = re.compile(rf"({_GL}[,.;·:]?)\s+[1-9]\d?\s+(?={_GL})")         # "πανούργως 1 συγκεκροτημένης", "ἂν 10 δὴ": a footnote mark, line or verse number between two words (the file's line breaks still in)
MARK_FIRST = re.compile(rf"^[1-9]\d?\s+(?={_GL})")
_ATTR_ABBR = r"(?i:add|om|del|corr|suppl|secl|coni|fort|leg|lac|cett|rell|edd|vulg|cod|codd|ins|rec|recc|sec|pr|m|man|marg|mg|ext|int|sup|inf|lin)\."
_ATTR_WORD = r"(?i:a|ad|in|ex|ab|et|margo|manus)(?![A-Za-z])"
_LATIN_SIGLUM = r"[A-Z][a-z]?(?:[+=]|\.)?(?![A-Za-z])"          # a manuscript or hand: "V.", "Gu.", "A+", "L"
_ATTR_TOK = rf"(?:{_ATTR_ABBR}|{_ATTR_WORD}|{_LATIN_SIGLUM})"
ATTRIBUTION = re.compile(rf"(?<={_GL})([,.;·:!?’”\]]?)\s+{_ATTR_TOK}(?:\s+{_ATTR_TOK})+(?=\s+(?:{_GL}|\d)|\s*$)")
_TAIL_TOK = rf"(?:[A-Za-z]{{2,5}}\.|m\.|{_LATIN_SIGLUM}|\d+[.,]?|(?i:a|ad|in|ex|ab|et|margo|manus|sic|ibid|cf)(?![A-Za-z]))"   # a lone small letter with a period is a lettered callout before the sentence's period, not a tail
LATIN_TAIL = re.compile(rf"(?<={_GL})([,.;·:!?’”\]]*)(?=[^Ͱ-Ͽἀ-῿]*[A-Za-z])(?![^Ͱ-Ͽἀ-῿]*[()])\s*{_TAIL_TOK}(?:[\s,.;:]*{_TAIL_TOK})*[\s,.;:]*$")   # a tail with a parenthesis is the parenthesis rule's: "(F. 379. C. I. S. 110.)" goes whole there
SINGLE_SIGLUM = re.compile(rf"(?<={_GL})([.;·:!?’”\]])\s+[C-DF-HJ-LQ-SU-W][a-z]?\.(?=\s+(?:{_GL}|\d)|\s*$)")   # "ἄφρων. V. νόστος]": a capital no Greek letter looks like
MS_NUMBERS = re.compile(rf"(?<={_GL})([.;·:!?’”\]])\s+(?:(?:\d{{1,3}}\.\s*){{2,}}(?:[A-Z][a-z]?\.\s*)?|\d{{1,3}}\.\s+[C-DF-HJ-LQ-SU-W][a-z]?\.\s*)(?={_GL}(?!(?:\S*\s+){{0,2}}\S*\])|$)")   # "κρίσιν. 6. 9. 17. 21. 56. 59. ψῆφος", "ἐμοί. 34. Gr. σπάνις"
def _attributions(s):
    """The editor's attribution of a scholion or reading to a manuscript or hand, printed between the words or
    closing the block, in a Greek block (one with more Greek than Latin-script words; an editor's Latin paragraph
    is left to `_editors_paragraphs`). Between the words: two or more tokens, each an apparatus or hand
    abbreviation ("add.", "om.", "rec.", "sec.", "pr.", "m.", "marg."), a short Latin word of such a phrase ("a",
    "ad", "in"), or a Latin siglum ("L", "Q.", "A+"), after a Greek word and before a Greek word, a number or the
    end: "πόρρω φέρουσα add. rec. 352. ἔμπεδοι]", "a m. sec.", "ad pr. add. rec.", "om. Lp", "Q. V." (Dindorf's
    Homeric scholia, Schwartz's Euripides scholia, Schrader's Porphyry; 283 such runs in the three clones, every
    one the editor's; 465 runs of other Latin tokens stay, "Ps. Pol.", "ed. Bas.", "i. e.", "cf. ad", the zeros
    "o o" of Ptolemy's tables). Closing the block, after its last Greek letter: only sigla, abbreviations of up to
    five letters, numbers and such short words, with a Latin letter among them: ". V.", ". Q.V.", ". Gu.", ". Fl.
    33.", "rec.", ". manus rec.", a dangling "etc." or "cf." whose reference element the adapter dropped (7,249
    block tails with a Latin letter in 222 files; 3,324 in the Odyssey scholia, 1,082 in the Euripides scholia;
    a tail with a longer Latin word, "hinzu Wilamowitz.", stays). A single siglum with a period after a Greek
    word's closing punctuation and before a Greek word, a number or the end is the same attribution between two
    scholia ("ἄφρων. V. νόστος]", "σκότος τῆς νυκτός. Fl. 25. ἔρχομαι"): 3,557 in 15 files, 2,976 of them in the
    Euripides scholia and 470 in the Odyssey scholia, every one a manuscript; only a capital no Greek letter
    looks like counts, as a lone look-alike is a mis-encoded Greek capital. An edition that numbers its manuscripts
    attributes a gloss to them by a list of numbers after its closing punctuation, two or more with periods and
    nothing between, a siglum optionally closing the list, or one number closed by a siglum ("κρίσιν. 6. 9. 17.
    21. 56. 59. ψῆφος", "ἐμοί. 34. Gr. σπάνις": 496 lists in 5 files, 491 of them in Dindorf's Euripides scholia,
    and 47 single numbers with a siglum, all there); the list goes, unless the Greek word after it is a lemma
    with its bracket within three words ("ἄξιος. 2. 173. σφῶϊ]": the second number is the verse of the next
    scholion). A tail or run inside a parenthesis is
    left to the parenthesis rule, which drops the editor's reference whole. The Greek word counts fall only by
    the sigla the homoglyph rule used to read as Greek capitals ("ταρφειαί. A." in Lentz's Herodian, 625)."""
    if len(LATIN_WORD.findall(s)) >= len(GREEK_WORD.findall(s)): return s
    s = LATIN_TAIL.sub(lambda m: m.group(1), s)          # the tail first: ". Gu. Fl. 59." whole, not its sigla and then a bare "59."
    s = ATTRIBUTION.sub(lambda m: m.group(1), s)
    s = SINGLE_SIGLUM.sub(lambda m: m.group(1), s)
    return MS_NUMBERS.sub(lambda m: m.group(1) + " ", s)
_REF_WORD = r"(?i:ad|ap|apud|in|et|cf|cfr|vgl|dazu|ibid|ibidem|idem|eadem|s|v|sq|sqq|fr|frg|frag|fragm|p|pp|col|vol|lib|cap|or|schol|scholion|scholia|scholium|argumentum|argum|hypothesis|vita|init|fin|ed|edd|ex|de|ab|contra|zu|bei|test|testim|comm|lex)(?![A-Za-z])"
_REF_STRONG_WORD = r"(?i:cf|cfr|vgl|dazu|ibid|ibidem|sq|sqq|schol|scholion|scholia|scholium|argumentum|apud|frag|fragm)(?![A-Za-z])"
_REF_ABBR = r"[A-Za-z]{1,7}(?:\.[A-Za-z]{1,2})?\."                  # "Sch.", "Harpocr.", "s.v.", "E.M."
_ROMAN = r"(?<![A-Za-z])[IVXLC]{1,7}(?![A-Za-z])"
_REF_NUM = r"\d{1,4}(?:[a-e](?![A-Za-z])|,\s*\d{1,3}(?!\d))?(?:\s*[-–—]\s*\d{1,4})?"
_REF_NAME = r"[A-Z][a-z]{1,12}(?![A-Za-z])"                           # an author or editor written out: "Eustathius", "Bekker", "Parmenides"
_REF_TOK = rf"(?:{_REF_ABBR}|{_REF_WORD}|{_ROMAN}|{_REF_NUM}|{_REF_NAME})"
_REF_SEP = r"[\s,;:—–-]*"
REF_RUN = re.compile(rf"(?<={_GL})([.;·:!?’”\]])\s*[—–-]?\s*((?:{_REF_TOK}{_REF_SEP}){{2,}})(?={_GL})")   # "Δημοσθένης. cf. schol. or. I 69 ἀξιοῦσι", "πρεσβύτατος· Parmenides Fr. 132 οὕτω"
REF_LEAD = re.compile(rf"^\s*((?:{_REF_TOK}{_REF_SEP})+)(?=\[?{_GL})")                                   # "Lex. Rhet. s.v. γαμηλία:", "Scholia in Hom. Iliad. ὁ ποιητὴς", "II. μετὰ δὲ", "LXVIII. [τὰ δὲ" (a supplement's bracket stays)
REF_STRONG = re.compile(rf"(?<![A-Za-z])(?:[A-Za-z]{{2,7}}(?:\.[A-Za-z]{{1,2}})?\.|{_REF_STRONG_WORD}|[IVXLC]{{2,7}}(?![A-Za-z]))")       # a run is a reference by an abbreviation of two letters or more, a reference word or a Roman numeral; sigla and numbers alone are the attribution rule's
REF_LEAD_STRONG = re.compile(rf"(?<![A-Za-z])(?:[A-Za-z]{{1,7}}(?:\.[A-Za-z]{{1,2}})?\.|{_REF_STRONG_WORD}|[IVXLC]{{1,7}}(?![A-Za-z]))")  # a lead is one by any abbreviation with a period, a reference word or a Roman numeral ("V.", a chapter)
def _references(s):
    """The editor's reference to a source or a parallel printed between the sentences of a Greek block: after a
    Greek word's closing punctuation, two or more reference tokens before the next Greek word, with an abbreviation
    of two letters or more, a reference word ("cf.", "ibid.", "schol.", "apud") or a Roman numeral among them
    ("Δημοσθένης. cf. schol. or. I 69 ἀξιοῦσι", "πρεσβύτατος· Parmenides Fr. 132 οὕτω", "ἐνδείξεις. — Schol. Luc. IV
    p. 170 Jac. οἱ ἕνδεκα", "ἵσταται. ibidem p. 311 M. ὥσπερ"). A token is an abbreviation with a period, a reference
    word ("ad", "in", "s.", "v.", "fr.", "or."), a Roman numeral, a number (with a column letter, a line or a range)
    or a capitalised name written out ("Eustathius", "Bekker"); commas, colons and dashes may lie between. Such runs
    stand where an editor collects testimonia or quotes a parallel (Usener's Dionysius, Kenyon's Aristotle fragments,
    Lentz's Herodian, Kock's comic fragments in Perseus's Plutarch): 1,090 after a Greek sentence in 90 files of the
    Perseus and First1K clones, every one the editor's; no ancient author writes Latin letters with periods between
    his sentences. The run goes. Sigla and numbers alone ("Fl. 21.", "2. 173.") are the attribution rule's, which
    runs first and keeps a lemma's verse; a run of other Latin words ("ut ait Homerus", "sic enim") stays; a Latin
    block (more Latin-script words than Greek) is left to the paragraph rules."""
    if len(LATIN_WORD.findall(s)) >= len(GREEK_WORD.findall(s)): return s
    return REF_RUN.sub(lambda m: m.group(1) + " " if REF_STRONG.search(m.group(2)) else m.group(0), s)
FOLIO_MARK = re.compile(rf"(?<={_GL})\s+[a-z]\s?\d{{1,2}}\s?[rv](?![A-Za-z])")   # "ἁρμονία e 1v καὶ", "δημιουργὸς a 3 v πᶶσαν": the manuscript's folio in the margin, set between the words
MARK_PAREN = re.compile(rf"(?:(?<={_GL})|(?<={_GL}[,.;·:’]))\s*[1-9]\d?\)|^\s*[1-9]\d?\)\s*(?={_GL})")   # "… λόγων 3) ἔφη", "… ἦλθεν.1) ὅτι", "… ἔφη 2).", a block's "4) Τότε": a footnote mark set with a closing parenthesis
def _paren_marks(s):
    """A footnote mark set as a number of one or two digits with a closing parenthesis, after a Greek word
    or its punctuation or opening the block ("… λόγων 3) ἔφη", "… ἦλθεν.1) ὅτι", "… ἔφη 2).", "4) Τότε …"):
    the 19th-century printer's footnote reference, the footnotes themselves (dropped with the notes) opening
    with the same numbers. 588 in 56 Greek files of the three clones, 503 after a Greek word or its
    punctuation; the 1871 Zonaras *Argumenta* has 284 and 117 such notes, Harvey's Irenaeus the bare form
    (MARK_GLUED, MARK_FREE). The mark goes; a number closing a parenthesis opened earlier in the block
    ("(ὁρᾶτε 2)") is that parenthesis's and stays for the PAREN rule."""
    def sub(m):
        if _inside_paren(s[:m.start()]): return m.group(0)
        return " " if re.match(_GL, s[m.end():m.end() + 1]) else ""
    return MARK_PAREN.sub(sub, s)
def _inside_paren(before):
    """Whether a parenthesis opened in `before` is still open there (a closer with nothing open, an earlier
    footnote mark's, does not count)."""
    depth = 0
    for ch in before:
        if ch == "(": depth += 1
        elif ch == ")" and depth: depth -= 1
    return depth > 0
HALF_SIGN = re.compile(r"(?<![A-Za-z])(?:S(?:\"|″|\'\'|′′|[΄ʹ′])|L[΄ʹ′])(?![A-Za-z])")
"""The half sign set as a Latin letter with a prime: the pharmacologists' semis, "S" with a double prime
after a measure ("λίτρας S\".", "γο α΄ (S'')", "ξε. S΄"; 476 in 5 First1K files, Kühn's Galen and the
pseudo-Galenic receipts), and the astronomers' half, "L" with a keraia among unit fractions ("… L΄ δ΄ ξδ΄";
64 in one file, Rome's Theon). It is the fraction, not a manuscript siglum: a siglum with a prime is
another letter ("A΄", "B΄", "H΄", one to five each, all inside the apparatus) and a bare "S." or "S "
beside Greek words is a siglum as often as a half (679 and 526 in 50 and 19 files) and stays."""
_PRIMES = "΄ʹ′´’ʼ'"
_NUMERAL_LETTER = r"[α-ωϛϟϡᾱῑῡϚ]"                   # a Greek numeral is written in small letters (κϚ, νγ, ᾱ), a point label in capitals
ANGLE = re.compile(rf"∠[{_PRIMES}]?")
def _angle_sign(s):
    """The angle sign ∠ (U+2220, also left as the text "U+2220") stands in 42 First1K files, 9,003 times, for two
    glyphs the encoder had no character for. With a prime it is the half sign of the astronomers and surveyors
    ("μοίρας κϚ ∠΄ γ΄", "στάδια υ∠΄"; 1,555), and so is a bare ∠ after a Greek numeral ("γίγνεται η∠.",
    "ἑξηκοστὰ νγ ∠,", "ξ ∠ δ΄"; 102): the fraction ½, the prime consumed. Everywhere else it is the capital
    delta: a point of the figure ("ὁ ΑΒΓ∠Ε", "περὶ κέντρον τὸ ∠", "ἡ ∠ Ζ εὐθεῖα"; Heiberg's Ptolemy, Euclid,
    Hero, Autolycus, Theon), a numeral written in capitals ("οἱ Β Γ ∠ Ε"), the first letter of a word
    ("∠ημοσθένης", "∠ιὰ"); 7,346. A capital token after a lone ∠ keeps it a delta ("τὰ Α ∠ Γ"); a capitalised
    word does not ("μίλια φν γ ∠ Γίνεται")."""
    def repl(m):
        a = s[m.start()-1] if m.start() else " "
        if len(m.group(0)) == 2 or re.match(_NUMERAL_LETTER, a): return "½"
        if a == " " and re.search(rf"(?:^|\s){_NUMERAL_LETTER}{{1,4}}[΄ʹ′´]?\s$", s[max(0, m.start()-8):m.start()]) \
                and not re.match(r"\s?[Α-ΩϚ](?![^\W\d_])", s[m.end():m.end()+3]): return "½"
        return "Δ"
    return ANGLE.sub(repl, s)
FORMAT_CHARS = re.compile(r"[\u200b-\u200f\u2028-\u202e\u2060-\u2064\ufeff\u00ad]")
"""Format characters the encoder left in the text: a byte-order mark between two words (2,063 U+FEFF in 92
First1K files, Kühn's Galen above all), a zero-width space (35), a word joiner (2), a soft hyphen (4).
None is text; a soft hyphen at a line end has already joined its word."""
_DIGAMMA = re.compile(rf"(?<![A-Za-z])F(?=([Ͱ-Ͽἀ-῿ʹ΄′]))|(?<={_GL})F(?![A-Za-z])")   # a keraia after it ("Fʹ", the numeral six) is Greek context too
def _digamma(m):
    """A Latin F against Greek letters is the digamma, which nineteenth-century type set as F: Apollonius'
    Aeolic quotations ("Fέθεν", "τὸ Fῦ"), the numeral six in Swete's psalm numbers ("ΡΙF΄"); 35 in 12 files.
    Small before a small letter, capital otherwise. A lone F between Greek words (a manuscript siglum) stays."""
    return "ϝ" if (m.group(1) or "").islower() else "Ϝ"
NUMBERED = re.compile(r"^(\d+)\.\s*")
ADDRESS = re.compile(r"^\*?\s*(\d+(?:\s*[,—–-]\s*\d+)*)\.")
def _corresp_numbers(corresp):
    """The numbers a division keyed to another text comments on: the last component of each reference in
    its `corresp` ("urn:cts:greekLit:tlg0012.tlg001:1.174", "…:1.4-1.5" → {4, 5}); {} when the component is
    not a number. A block of such a division opening with one of them ("174. πάῤ ἔμοιγε] …", "4, 5. ὅτι …")
    carries the address of the commented line, which the reader needs beside the English, so it keeps its
    number against the paragraph-number and numbered-list rules, and the numbering inside the block is
    not an editor's sentence count (_finish). 28 editions of the three clones key their textparts with
    `corresp`; in three the sections open with the commented number: Dindorf's Iliad scholia (24,091 single
    numbers and 329 groups of 24,460 sections, of which the rules below had stripped 7,100), Schwartz's
    Euripides scholia (1,246 and 14), the paraphrases of Dionysius Periegetes (105 groups); the other 25
    (Origen's fragments, catenae) open with no number."""
    out = set()
    for ref in re.split(r"\s+", corresp.strip()):
        parts = ref.rsplit(":", 1)[-1].split("-")
        try: a, b = int(parts[0].rsplit(".", 1)[-1]), int(parts[-1].rsplit(".", 1)[-1])
        except ValueError: continue
        out |= set(range(min(a, b), max(a, b) + 1))
    return out
def _unnumber_runs(blocks, keep=()):
    """An editor's numbered list: three or more consecutive blocks opening with consecutive Arabic
    numbers ("1. Περὶ …", "2. Περὶ …", "3. Περὶ …": the
    table of contents of Polyaenus' Excerpta, cited "toc"; 3,569 such runs over 18,174 blocks in 179
    files). No ancient author writes Arabic digits: the numbers go, the lines stay. A single numbered
    block, or two, keep their number (a reference the reader may need), and so does a block in `keep`
    (by id: one opening with the address of the passage its division comments on, _corresp_numbers)."""
    nums = [int(m.group(1)) if id(b) not in keep and (m := NUMBERED.match(b[1])) else None for b in blocks]
    i = 0
    while i < len(blocks):
        j = i
        while j + 1 < len(blocks) and nums[j] is not None and nums[j + 1] == nums[j] + 1: j += 1
        if j - i + 1 >= 3:
            for k in range(i, j + 1): blocks[k][1] = NUMBERED.sub("", blocks[k][1], count=1)
        i = j + 1
    return blocks
INLINE_NUM = re.compile(r"(^|[.;·:!?»\"’)\]])\s*(\d{1,3})\.\s+(?=([Ͱ-Ͽἀ-῿]))")
_SIGLA_RUN = r"(?:\s*[A-ZΑ-Ωφ⸤⸢][A-ZΑ-Ωα-ωφ\d¹²³⁴⸤⸥⸢⸣]*)+"   # "S", "φS", "ΓVΟΩΔ", "Γ2V", "⸤B⸥C⸢V⸣MΝUΩΔ", "ΓVφΟΩδ"
SIGLA_TAIL = re.compile(rf"\s*~{_SIGLA_RUN}(?:,\s*cf\.{_SIGLA_RUN})?\s*\.?(?=\s|$)|\s*~\s*$|\s*~(?=\s+[A-Z][a-z])")
"""A scholion's manuscript attribution: a tilde and the sigla of the manuscripts that carry it, capitals of
either script (a small Greek letter after a capital) with digits, superscripts and the half brackets of a
supplement, with or without a second group after "cf.", at the end of the block ("δυνάστης] βασιλεύς. ~ S",
"~ ⸤B⸥C⸢V⸣MΝUΩΔ", "~ Γ2, cf. φS") or between the scholia a block holds ("… ἁπλοῦς. ~ SK Addit K: …"), a
bare tilde closing a block, or one before the editor's Latin word. A tilde before a Greek word stays: it
is the transposition sign of an apparatus, in 95 other files inside `note` elements. Rabe's scholia on Lucian end
2,193 blocks this way and hold 365 more inside blocks; no other Greek edition of the three clones has a
tilde followed by sigla (1,669 blocks elsewhere hold a tilde: an abbreviation mark, "α~.", or a
mathematical sign, which stay). The letters would otherwise reach the homoglyph rule and the queue's
siglum check as Greek capitals and manuscript sigla."""
def _unnumber_inline(s):
    """An editor's continuous numbering inside one block: three or more consecutive Arabic numbers, each
    with a period at the block's start or after a sentence end and before a Greek capital ("1. Οἱ …
    θνήσκουσιν. 2. Αἱ … κάκισται. 3. Τὸ …": Littré's numbering of the Coan
    Prenotions, 622 numbers in 35 chapter paragraphs cited by chapter; 651 in 4 files). The numbers go,
    the sentences stay. A run of two, a number before a small letter (a table's rows) or a number out of
    sequence stays; the block-level counterpart is _unnumber_runs."""
    ms = [m for m in INLINE_NUM.finditer(s) if m.group(3).isupper()]
    nums = [int(m.group(2)) for m in ms]; drop = set(); i = 0
    while i < len(ms):
        j = i
        while j + 1 < len(ms) and nums[j + 1] == nums[j] + 1: j += 1
        if j - i + 1 >= 3: drop.update(range(i, j + 1))
        i = j + 1
    for k in sorted(drop, reverse=True):
        m = ms[k]; s = s[:m.start()] + m.group(1) + " " + s[m.end():]
    return s
FOOTNOTE_P = re.compile(r"^\d{1,3}\s*(?:ff?\.?|sqq?\.)?\s+(?!(?:ff?|sqq?)(?![A-Za-z]))(?=[A-Za-z]{2})")
PROSE_BLOCKS = {"p", "ab", "label", "item", "docAuthor"}      # the elements the adapter reads as a prose paragraph (_block)
CALLOUT = re.compile(rf"(?<={_GL})\s+([a-z])(?=\s|[,.;·:!?’”](?:\s|$)|$)")   # a small Latin letter standing alone after a Greek word
def _letter_callouts(blocks):
    """Footnote callouts set as small Latin letters between the words ("παρὰ b ταύτην", "ἀπόλησθε z, ἄπαιδα"):
    the keys of an edition's lettered footnotes, a to z and again. A lone small Latin letter after a Greek word
    is also a grammarian's letter ("τὸ o εἰς τὸ α", a lunate sigma read as "c") or an OCR's misreading, so the
    letters go only in an edition whose lone letters run through the alphabet: at least one run, in document
    order, of three different consecutive letters, each at most two after the one before (a letter may repeat).
    Of 164 Greek files with such letters 25 have a run, and in every one the letters are footnote keys: Cramer's
    catenae (21 files, 3,400 letters), Nizze's Theodosius, Pusey's Cyril on the minor prophets, Boll's
    Tetrabiblos; the 139 without a run keep theirs (the Almagest, the scholia on Euclid, the grammarians)."""
    seq = [m.group(1) for b in blocks for m in CALLOUT.finditer(b[1])]
    run = []
    for c in seq:
        if run and (c == run[-1] or 1 <= ord(c) - ord(run[-1]) <= 2): run.append(c)
        else: run = [c]
        if len(set(run)) >= 3: break
    else: return blocks
    for b in blocks: b[1] = CALLOUT.sub("", b[1])
    return blocks
def editors_prose(s):
    """An untagged paragraph of a Greek edition that is the editor's prose: ten or more Latin-script words,
    four times its Greek words or more (shape (3) of _editors_paragraphs). The adapter drops such a paragraph
    and the exporter counts no word of it, so a passage holding only one owes no English."""
    la = len(LATIN_WORD.findall(s))
    return la >= 10 and la >= 4 * len(GREEK_WORD.findall(s))
def _editors_paragraphs(blocks):
    """A footnote, testimonium, apparatus entry or source line the encoder left in a paragraph of the text.
    Two shapes, in a Greek edition, both untagged (a paragraph the encoder tagged as another language stays):
    (1) a paragraph opening with the editor's line number and a Latin-script word, with five or more
    Latin-script words ("4 ff vgl. … ep. 51, 4, 3ff; S. 401, 7ff …", a German or Latin note with references
    and a Greek quotation inside: Holl's Epiphanius, nine paragraphs holding 1,900 Latin-script words; Hense's
    Musonius, Consbruch's Hephaestion, Dindorf's consular dates in the Chronicon Paschale; 105 in 14 files):
    when Latin-script words go on after the Greek begins (three or more, and a fifth of the Greek words or
    more) the paragraph is the editor's throughout, its Greek quotations included, and goes; so does one whose
    Greek is a stray variant reading of under five words. (2) A paragraph whose text before its first Greek
    letter holds a Latin-script word and a digit is headed by the editor's source line: the manuscript, folio,
    chapter and verse of a fragment ("Cod. f. 229 a. XXXII. 6. …", Migne's Origen), the author and page it is
    taken from ("Steph. B. 209, 18: …", Lentz's Herodian, 982 in two files), a scholion's line reference
    ("8 sqq. …") or a recension mark ("90 RV: …"); 4,037 such paragraphs in 152 files of the three clones,
    3,514 of them with five Greek words after the line. No ancient author opens a paragraph with Latin
    letters and an Arabic number. The line goes and the fragment stays when it has five Greek words; a
    shorter one is left as it is. (3) A paragraph of ten or more Latin-script words, four times its Greek
    words or more, is the editor's prose in whatever language, with Greek titles or words quoted inside: a
    note on a text's authenticity or transmission, a preface, an excursus, an index of authors with page
    numbers, a version of what survives only in Latin (493 such paragraphs in 34 files of the three clones,
    47,731 Latin-script words with 2,402 Greek words quoted inside; 437 of them in 17 works the queue's
    Latin check quarantines whole, Dindorf's Chronicon Paschale with its Latin version first; the rest
    Hultsch's excursus on Proclus' Republic commentary, Schrader's notes on Porphyry, Cramer's catena
    indices, Lentz's Herodian, Foerster's note on a Libanius declamation). The paragraph goes whole. A
    paragraph with fewer Latin-script words (103 with five to nine) or with Greek words more than a quarter
    of its Latin (62) stays: a Greek text quoting Latin, an editor's bracketed note beside a fragment. (4) A
    paragraph whose text before its first Greek letter is reference tokens only (`REF_LEAD`: abbreviations with
    periods, reference words, Roman numerals, numbers, names written out), with an abbreviation, a reference
    word or a Roman numeral among them, is headed by the editor's source line or number without a digit: the
    chapter numbers Kenyon prints before each paragraph of the *Constitution of the Athenians* ("II.", "XXXVIII."),
    "Cap. II.", the author a testimonium is taken from ("Suid. s.v.", "Etymologicum Magn. s. v.", "Scholia in Hom.
    Iliad.", "Harpocr."; 957 such leads in 83 files of the Perseus and First1K clones, 655 of them Roman numerals
    in Kenyon's Aristotle). The line goes when the fragment has five Greek words, as in (2); a lead with a plain
    Latin word ("Harocration", "Primum exemplum", a Latin sentence running on) stays."""
    out = []
    for b in blocks:
        s = b[1]
        if b[0] == "p" and len(b) == 3:
            if editors_prose(s): continue                                    # shape (3)
            g = GREEK_WORD.search(s); lead = s[:g.start()] if g else s
            footnote = bool(FOOTNOTE_P.match(s)) and len(LATIN_WORD.findall(s)) >= 5
            source = bool(LATIN_WORD.search(lead) and re.search(r"\d", lead))
            m = REF_LEAD.match(s) if g else None
            source = source or bool(m and REF_LEAD_STRONG.search(m.group(1)))    # shape (4): a reference lead without a digit
            if footnote or source:
                if not g:
                    if footnote: continue
                else:
                    rest = s[g.start():]; la = len(LATIN_WORD.findall(rest)); gr = len(GREEK_WORD.findall(rest))
                    if footnote and ((la >= 3 and la * 5 >= gr) or gr < 5): continue
                    if gr >= 5 and lead.strip(): b = [b[0], rest, b[2]]
        out.append(b)
    return out
BACK_LABEL = re.compile(r"^(?:ind(?:ex|ices)\w*|addenda\w*|corrigenda\w*|corrections?|errata|sigla|conspectus\w*)$", re.I)
BACK_HEAD = re.compile(r"\b(?:INDEX|INDICES|ADDENDA|CORRIGENDA|ERRATA|SIGLA|CONSPECTUS|LOCI|AUCTORES|AUCTORUM|NOMINA|VARIETAS\s+LECTIONIS)\b")
_LATIN_LOOKALIKES = str.maketrans("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEZHIKMNOPTYX")   # Greek capitals an OCR sets for the Latin ones of a Latin heading
def _back_matter(div, parent=None):
    """The edition's own back matter cited as a division of the work: an index of words or names, an index
    of passages, addenda and corrigenda, a list of sigla, a conspectus of the manuscripts (Wallies' Themistius
    cites `n="index_verb"`, `"index_names"`, `"citations"` under "III LOCI PLATONICI ET ARISTOTELICI" and
    `"addenda"`; 36 such divisions in 13 First1K files, labelled in `n` or `subtype`, or only by a heading
    without a Greek word that names it: "CONSPECTUS LIBRORUM" in Hayduck's Philoponus, "SIGLA" in Diels'
    Anonymus Londinensis). Nothing in it is the author's: the division goes, its subdivisions with it. An
    editor's Latin heading that names a part of the work ("LIBER SECUNDUS") is not back matter; the heading
    alone goes, by the heading rule. The index of the authors a catena quotes is headed "AUCTORUM NOMINA" or
    "AUCTORES E QUIBUS CONTEXTA EST CATENA" (4 in Cramer's catenae), and an OCR sets some capitals of such a
    heading in a Greek font ("ΝΟΜΙΝΑ", "ΙΙΙ LOCI"): the look-alike capitals read as Latin before the test. 41
    headings in the three clones pass it, every one over an index, a list of sigla or addenda. So is the editor's
    collation of another witness, "SUPPLEMENTUM ET VARIETAS LECTIONIS" (page, line and the reading: three
    chapters of Cramer's catenae, a `variants` section of the Lucian scholia); "SUPPLEMENTUM" alone also heads
    the text a second manuscript adds and stays. The edition itself is never back matter: a collation published
    as a work of its own is left to the queue's checks, which quarantine it with the reason on its row. One
    index is the work's own and stays: a Greek table of contents standing before the cited text of its parent
    (`_table_of_contents`)."""
    if _is_edition(div): return False
    m = BACK_LABEL.match(div.get("n") or "") or BACK_LABEL.match(div.get("subtype") or "")
    label = m.group(0) if m else ""
    h = next((c for c in div if _tag(c) == "head"), None)
    head = "".join(h.itertext()).translate(_LATIN_LOOKALIKES) if h is not None else ""
    headed = bool(head) and not GREEK_WORD.search(head) and bool(BACK_HEAD.search(head))
    if not (label or headed): return False
    if (INDEX_LABEL.match(label) or (not label and INDEX_HEAD.search(head))) and _table_of_contents(div, parent): return False
    return True


INDEX_LABEL = re.compile(r"^ind(?:ex|ices)", re.I)
INDEX_HEAD = re.compile(r"\b(?:INDEX|INDICES)\b")
def _table_of_contents(div, parent):
    """An index division that is the work's own table of contents, not the editor's index: it stands
    before cited text of its parent (a later sibling division with a reference that is not back matter
    itself; `parent` is the caller's child-to-parent map, without which the position is unknown and the
    index goes as before) and is written in Greek (more Greek words than Latin-script ones). The editor's indices follow
    the text they index (Wallies' Themistius: `index1`, `index2`, then the loci and addenda, all back
    matter, so the first index has no text after it and goes); a work's summary of its chapters precedes
    it (Marcian's epitome of Menippus, `subtype="index"` with a Greek heading and a list of the chapters
    before the first section: 186 Greek words the translation would otherwise lack while the Greek shows
    them). A Latin list of chapters before the text is the editor's and goes with the other indices."""
    up = (parent or {}).get(div)
    if up is None: return False
    sibs = list(up); later = sibs[sibs.index(div) + 1:]
    if not any(_tag(s) == "div" and s.get("n") and s.get("type") in (None, "textpart") and not _back_matter(s, parent) for s in later):
        return False
    t = "".join(div.itertext())
    return len(GREEK_WORD.findall(t)) > len(LATIN_WORD.findall(t))
APPARATUS = re.compile(r"[Ͱ-Ͽἀ-῿]\]|(?<![A-Za-z])(?:cod|codd|om|add|del|coni|corr|secl|suppl|fort|leg|lac|cett|rell|edd|vulg)\.", re.I)
def _apparatus(s):
    """The shape of a critical apparatus: a lemma bracket after a Greek word ("ΔΕ] ΒΕ b.") or an
    apparatus abbreviation ("om.", "add."). Brackets that close a "[" are a restoration, not a lemma."""
    return bool(APPARATUS.search(re.sub(r"\[[^\[\]]*\]", " ", s)))
APP_ENTRY = re.compile(r"(?:^|[\s\ue000\ue001])(\d{1,3})\.?[\s\ue000\ue001]+(?=\S)")
MS_SIGLUM = re.compile(r"(?<=[Ͱ-Ͽἀ-῿])[\s\ue000\ue001]+[A-Z][a-z]?(?![A-Za-z])")   # a manuscript named after a reading: "γίνεται K", "πρώτιστα Mt"
FOOT_KEY = re.compile(rf"(?<={_GL})[,.;·:!?’”]?[\s\ue000\ue001]+([a-z])\1?[\s\ue000\ue001]+(?=\S)")   # a lettered footnote's key after a Greek word: "ἐπανέλθοι. t πείραν L."
APP_ABBR = re.compile(r"(?<![A-Za-z])(?:cod|codd|om|add|del|coni|corr|secl|suppl|fort|leg|lac|cett|rell|edd|vulg)\.", re.I)   # the abbreviations of APPARATUS alone
LEMMA_BRACKET = re.compile(rf"{_GL}\](?!\])")      # a lemma bracket after a Greek word; "]]" closes an editor's deletion
APP_TAIL = re.compile(r"(?:^[\d\s,.;:—–-]*|(?<=[^\d\s][.;·:!?]))[^.;·:!?]*?(?<![A-Za-z])(?:cod|codd|om|add|del|coni|corr|secl|suppl|fort|leg|lac|cett|rell|edd|vulg)\.(?:\s+[A-Z][a-z]{0,5}\.?)*\s*$", re.I)
# the clause begins after a sentence end that follows a letter (the period of a line number, "41, 22.", is not one) or at the block's start, numbers included
def _cut_final_note(s):
    """A block closing with an apparatus abbreviation, with or without the sigla after it: the editor's note
    of a manuscript's reading at the end of a scholion ("… χαλεπά. εἰς ἑαυτήν add." — a manuscript adds εἰς
    ἑαυτήν; Schwartz's scholia on Euripides tag the "add." as Latin and leave the siglum to a `ref`), or a
    collation entry the encoder made a block ("41, 22. οὐ μόνον om.", "ὡπλίϲϲατο ὡπλίϲατο cod."). The text
    from the last sentence end to the abbreviation is the reading the note is about, not the author's
    words, and goes; a block that is the note alone goes whole (the heading rule drops the empty block).
    99 blocks in 13 Greek files end so, 45 of them in one of Cramer's catenae; no Greek word is a Latin
    abbreviation with a period."""
    return APP_TAIL.sub("", s)
def _cut_apparatus(s):
    """The page's critical apparatus the encoder left as text of the paragraph: the footnote of a page
    runs on after the page's last line, through the line breaks, to the page break or the end of the
    paragraph ("1. … Α. … Edd. 3. … (sic) A. … 5. …] … om. B. …" in Pusey's Cyril; without the periods
    after the line numbers in the CAG commentaries, "15 … Ma 16 … om. M 21 …"; 19 such runs in 12 First1K files, 810 Greek words, none in Perseus). On each page of
    the block (the text between page breaks) the apparatus begins at the first editor's line number from
    which the rest of the page has the apparatus shape: three or more apparatus abbreviations ("om.",
    "add.", "Edd.", "corr.": the `APPARATUS` vocabulary the queue's sigla check counts), the first mark,
    abbreviation, lemma bracket or manuscript siglum, within eight Greek words of the number (a lemma
    and its reading, not a line of the text), and no more than ten Greek words per abbreviation or siglum
    over the whole rest (a siglum: a Latin capital, alone or with one small letter, after a Greek word,
    "γίνεται K", "πρώτιστα Mt"; the CAG apparatus names its manuscripts more often than it writes "om.",
    and quotes a long reading after "add."; counting the sigla cuts two more pages in two files, 137 Greek
    words, starts three pages' cuts at an earlier line, and loses none). The rest of the page goes. A line number printed between the author's words (the same editions' numbers every
    fifth line) with the text going on after it is not such a start, and a page without three
    abbreviations is never cut: a scholion has the lemma brackets, line numbers and sigla of an apparatus
    ("329. … ] … B.", Dindorf's Homeric scholia) and is the text.
    A page's footnotes keyed by letters instead of line numbers (Cramer's catenae: "ἐπανέλθοι. t πείραν L.
    u ἱμάτιον L. x ῥάβδον L.", often in the middle of a sentence the next page goes on with) begin at the
    first key, a small Latin letter standing alone after a Greek word, from which every entry to the page's
    end has at most eight Greek words and an apparatus abbreviation or a lemma bracket (a double bracket
    closing an editor's deletion is none): 29 such pages in 18 files, 19 of them in Cramer's catenae, the
    rest apparatus pages the line-number rule cuts already; a bare siglum does not mark an entry, as a row of
    Ptolemy's tables ("Καρκίνου o ∠ʹ βο", a code point left as text beside it) would pass. The rest of the page goes."""
    pages = s.split(_PB)
    for i, page in enumerate(pages):
        for m in APP_ENTRY.finditer(page):
            rest = re.sub(r"\[[^\[\]]*\]", " ", page[m.start():])
            marks = sorted(list(APPARATUS.finditer(rest)) + list(MS_SIGLUM.finditer(rest)), key=lambda x: x.start())
            abbr = [x for x in marks if x.re is APPARATUS and not x.group(0).endswith("]")]
            if len(abbr) < 3: break                            # a later start has fewer still
            sigla = [x for x in marks if x.re is MS_SIGLUM]
            if len(GREEK_WORD.findall(rest[:marks[0].start()])) <= 8 and len(GREEK_WORD.findall(rest)) <= 10 * (len(abbr) + len(sigla)):
                pages[i] = page[:m.start()]; break
        page = pages[i]; keys = list(FOOT_KEY.finditer(page))
        for j, k in enumerate(keys):
            ends = [x.start(1) for x in keys[j + 1:]] + [len(page)]
            entries = [page[x.end():e] for x, e in zip(keys[j:], ends)]
            if all(len(GREEK_WORD.findall(e)) <= 8 and (APP_ABBR.search(e) or LEMMA_BRACKET.search(e)) for e in entries):
                pages[i] = page[:k.start(1)].rstrip(" \ue000\ue001"); break
    return _PB.join(pages)
OWN_NUMBER = re.compile(r"^(\d+[a-z]?)(?:[.:]\s*|\s+)")   # the block's leading number ("2.", "74 ", "1a ", an OCR's "1194:"): with a period, or bare before a space
def _unnumber(s, ref):
    """"2. Ὡς δʼ …" as the text of the passage cited 2 (Hanno, the Stadiasmus, the Anametresis:
    the editor's paragraph number printed at its head): the citation carries the number, the text does not.
    The number is as often bare: "74 Ἀβρέαϲ: …" as the entry cited 74 (the Suda, 13,243 of its 24,079
    entries; the scholia on Sophocles, 4,186 of 4,190; 19,503 passages in 98 of 2,153 Greek files open
    with their own number bare, 42,232 with a period). A different number stays (577 bare: an OCR's
    misreading, another edition's count)."""
    m = OWN_NUMBER.match(s)
    return s[m.end():] if m and ref and m.group(1) == ref.split(".")[-1] else s
_LANG3 = {"la": "lat", "en": "eng", "de": "ger", "fr": "fre", "it": "ita", "el": "grc"}   # two-letter codes beside the three-letter ones in the files
def _lang(code): b = (code or "").split("-")[0].lower(); return _LANG3.get(b, b)
_LB, _LBN, _PB = "\ue000", "\ue001", "\ue002"   # line break, line break inside a word, page break: markers resolved after extraction
# modern apparatus and layout: never the author's words
_DROP = {"note", "bibl", "ref", "milestone", "fw", "figure", "graphic", "figDesc", "listBibl",
         "teiHeader", "front", "back", "rdg", "abbr", "surplus", "witDetail", "index", "interp", "interpGrp"}
_BLOCK = {"p", "ab", "head", "l", "label", "item", "docAuthor", "stage", "sp"}
_CONTAINER = {"div", "body", "text", "group", "lg", "list", "floatingText", "quote", "q", "cit", "app", "lem"}


def _tag(el): return el.tag.rsplit("}", 1)[-1]

def _is_edition(div):
    """The div that is the text: type="edition", or any div whose n is the CTS URN (First1K
    commentaries carry type="commentary" on it); a commentary or translation beside the text has no URN."""
    return div.get("type") == "edition" or (div.get("n") or "").startswith("urn:cts:")


def not_text(el, keep_del=False):
    """An inline element whose content is not the author's text: an apparatus element (`_DROP`: a
    note, a variant reading `rdg`, an editor's `surplus`, …), a variant `seg` (n or type "variant"),
    a `del` unless the work keeps deletions. The adapter skips it when reading and the exporter when
    counting the words a passage owes English for, so both answer alike: a line that is only an
    editor's `surplus` with a note has no text on either side. Clones: `surplus` 5 in 3 Perseus
    files and 196 in 20 PTA files; `rdg` 60 in 3 First1K files and 58,022 in 57 PTA files."""
    t = _tag(el)
    return t in _DROP or (t == "seg" and (el.get("n") == "variant" or el.get("type") == "variant")) or (t == "del" and not keep_del)


def unread(el, parent=None):
    """An element the adapter does not read: a note, bibliography or other apparatus element (`_DROP`),
    a div that is not the edition or a part of it (a translation, apparatus or commentary beside the
    text), or the edition's own back matter cited as a division (`_back_matter`). The exporter asks the
    same question: a passage inside such an element owes no English, so a cited index or addenda
    division never blocks the export of the text. `parent` (child-to-parent map) lets a Greek table of
    contents before the text be told from the editor's index after it (`_table_of_contents`). A division
    that is the editor's prose throughout is judged on the blocks the adapter reads (`editors_divisions`)."""
    t = _tag(el)
    return t in _DROP or (t == "div" and ((el.get("type") not in (None, "edition", "textpart") and not _is_edition(el)) or _back_matter(el, parent)))


def _urn_files(repo, urn):
    """Edition files for a textgroup, work or edition URN (Greek editions only)."""
    parts = urn.split(":")[-1].split(".")
    tg = parts[0]; works = [parts[1]] if len(parts) > 1 else None
    base = os.path.join(repo, "data", tg)
    if not os.path.isdir(base): raise SystemExit(f"no textgroup directory for {urn}: {base}")
    if works is None:
        works = sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))
    out = []
    for wk in works:
        d = os.path.join(base, wk)
        if len(parts) > 2:
            out.append(os.path.join(d, f"{tg}.{wk}.{parts[2]}.xml")); continue
        for f in sorted(os.listdir(d)):
            m = re.match(rf"{tg}\.{wk}\.([^.]+)\.xml$", f)
            if m and "grc" in m.group(1): out.append(os.path.join(d, f))
    missing = [f for f in out if not os.path.exists(f)]
    if missing: raise SystemExit(f"edition file(s) not found: {missing}")
    return out


def _cts_title(path):
    """Work title from the directory's __cts__.xml (ti:work/ti:title), or None."""
    f = os.path.join(os.path.dirname(path), "__cts__.xml")
    if not os.path.exists(f): return None
    try:
        root = ET.parse(f).getroot()
    except ET.ParseError:
        return None
    for t in root.iter(f"{{{CTS}}}title"):
        if (t.text or "").strip(): return re.sub(r"\s+", " ", t.text).strip()
    return None


def cts_names(repo, urn):
    """(author, title) of an edition URN as the clone's own metadata gives them: the work's title from
    `data/<tg>/<work>/__cts__.xml` (the first `ti:title`) and the author from the textgroup's
    `data/<tg>/__cts__.xml` (`ti:groupname`); empty where a file or element is missing. The catalogue
    reads the same files, so a work and its row agree."""
    parts = urn.split(":")[-1].split(".")
    base = os.path.join(repo, "data", parts[0])
    title = (_cts_title(os.path.join(base, parts[1], "x.xml")) if len(parts) > 1 else None) or ""
    author = ""
    f = os.path.join(base, "__cts__.xml")
    if os.path.exists(f):
        try:
            for g in ET.parse(f).getroot().iter(f"{{{CTS}}}groupname"):
                if (g.text or "").strip(): author = re.sub(r"\s+", " ", g.text).strip(); break
        except ET.ParseError:
            pass
    return author, title


def _et_path(replacement):
    """A cRefPattern's `#xpath(...)` as an ElementTree path from the root, `[@n='$k']` → `[@n]`; None
    when the pattern is not an XPath or cites no numbered element."""
    m = re.match(r"#xpath\((.*)\)$", (replacement or "").strip())
    if not m: return None
    x = re.sub(r"\[@n=\\?'\$\d+\\?'\]", "[@n]", m.group(1))     # the quotes may be escaped (`[@n=\'$1\']`: 72 files, Harpocration, the Homeric Hymns)
    x = re.sub(r"^/tei:TEI", ".", x)                                   # the root element is TEI itself
    x = x.replace("//", "/.//").replace("tei:", f"{{{TEI}}}")           # descendant axis (drama: div//l)
    return x if "[@n]" in x else None


def cts_patterns(root):
    """The file's citation levels as cRefPattern elements, shallowest first: the CTS refsDecl's own
    (copies), then one level per nesting of numbered textpart divs under the declared leaf elements
    that the declaration does not cite: a declaration shallower than the text (First1K's *De morbis*
    declares one level, "chapter", whose elements are the four books, each holding its chapters; 21
    editions of the 1,285 OGA candidates, 2026-12-13), which, followed as it stands, cites a book as one
    passage and sets nothing of the Greek against the English in the viewer's PDF, whose stylesheet
    reads the nested divisions. An added level's XPath is the level above's with `/tei:div[@n='$k']`,
    its matchPattern the level above's with one more group, its name the nested divs' one shared
    subtype (else "section"), with its level number appended when a level of that name exists; and
    once a level is added, a declared level whose elements all carry one subtype other than its name
    takes that subtype ("chapter" declared for the books becomes "book"), since the declaration is
    then known to be wrong about that level. [] without a usable CTS refsDecl."""
    pats = []
    for decl in root.iter(f"{{{TEI}}}refsDecl"):
        if decl.get("n") not in (None, "CTS"): continue
        pats = [copy.deepcopy(c) for c in decl.iter(f"{{{TEI}}}cRefPattern") if _et_path(c.get("replacementPattern"))]
        if pats: break
    seen = set(); pats = [p for p in pats if not (_et_path(p.get("replacementPattern")) in seen or seen.add(_et_path(p.get("replacementPattern"))))]
    pats.sort(key=lambda c: _et_path(c.get("replacementPattern")).count("[@n]"))
    if not pats: return []
    cited = {el for c in pats for el in root.findall(_et_path(c.get("replacementPattern")))}
    declared = len(pats)
    level_els = root.findall(_et_path(pats[-1].get("replacementPattern")))
    def nested(el):
        """The nearest numbered textpart divs inside `el` the declaration does not cite."""
        out = []
        for c in el:
            if _tag(c) == "div" and c.get("type") == "textpart" and c.get("n") and c not in cited: out.append(c)
            elif c not in cited: out.extend(nested(c))
        return out
    while True:
        below = [x for el in level_els for x in nested(el)]
        if not below: break
        parent = pats[-1]; k = len(pats) + 1
        rp = parent.get("replacementPattern", "").strip()
        q = "\\'" if "\\'" in rp else "'"
        new = ET.Element(f"{{{TEI}}}cRefPattern")
        new.set("replacementPattern", rp[:-1] + f"/tei:div[@n={q}${k}{q}])")
        mp = parent.get("matchPattern") or "(\\w+)"
        groups = re.findall(r"\([^()]*\)", mp)
        new.set("matchPattern", mp + "\\." + (groups[-1] if groups else "(\\w+)"))
        subs = {x.get("subtype") for x in below}
        new.set("n", subs.pop() if len(subs) == 1 and next(iter(subs)) else "section")
        pats.append(new); level_els = below
    if len(pats) > declared:                       # the declared names first, then the added ones made unique
        for c in pats[:declared]:
            subs = {el.get("subtype") for el in root.findall(_et_path(c.get("replacementPattern")))}
            s = next(iter(subs)) if len(subs) == 1 else None
            if s and s != c.get("n") and s not in {x.get("n") for x in pats[:declared] if x is not c}: c.set("n", s)
        for k, c in enumerate(pats[declared:], declared + 1):
            if c.get("n") in {x.get("n") for x in pats if x is not c}: c.set("n", f"{c.get('n')}{k}")
    return pats


class TEIEdition:
    """One EpiDoc edition file -> blocks with citations, following its own CTS refsDecl, extended by
    the numbered divisions nested under its declared leaves (cts_patterns)."""

    def __init__(self, path, keep_del=False):
        self.path, self.keep_del = path, keep_del
        self.root = ET.parse(path).getroot()
        self.parent = {c: p for p in self.root.iter() for c in p}
        ed = next((d for d in self.root.iter(f"{{{TEI}}}div") if _is_edition(d)), None)
        self.urn = (ed.get("n") if ed is not None else None) or os.path.basename(path)[:-4]
        self.lang = (ed.get(XML_LANG) if ed is not None else None) or self.root.get(XML_LANG)   # grc, lat, ...
        self.cited = {}                          # element -> (level, n)
        self._notes = False                      # reading a cited unit's notes as its text (_note_body)
        for level, path_ in enumerate(self._patterns(), 1):
            for el in self.root.findall(path_):
                if el not in self.cited: self.cited[el] = (level, el.get("n"))
        self.depth = len(self._patterns())

    def _patterns(self):
        """The citation levels' XPaths, shallowest first, as ElementTree paths from the root (cts_patterns)."""
        if not hasattr(self, "_pats"): self._pats = [_et_path(c.get("replacementPattern")) for c in cts_patterns(self.root)]
        return self._pats

    def _ref(self, el):
        """Citation of a cited element: its own n after those of its cited ancestors."""
        ns = []
        while el is not None:
            if el in self.cited: ns.append(self.cited[el][1])
            el = self.parent.get(el)
        return ".".join(reversed(ns))

    # -- inline text --------------------------------------------------------------
    def _inline(self, el, out):
        """Append the author's text of `el` (not its tail) to the list `out`."""
        t = _tag(el)
        if t == "note" and self._notes and self._note_ok(el):          # a note that is the unit's text (_note_body); its label ("Prov.", "Hom.") is the editor's
            self._children(el, out, own_text=bool(el.text and self._has_text(el.text))); return
        if not_text(el, self.keep_del): return
        if t == "label" and not self._has_text("".join(el.itertext())): return   # an editor's numbering inside a paragraph ("1. (1 Schw. fr. 1).", Epictetus' gnomologium): the citation carries the number
        self._tag_foreign(el)
        if t in ("lb", "pb", "cb"):
            out.append(_LBN if el.get("break") == "no" else _PB if t == "pb" else _LB); return
        if t == "gap": out.append("[…]"); return
        if t == "del":                                   # kept deletions (not_text let it through): in square brackets
            out.append("["); self._children(el, out); out.append("]"); return
        if t == "sic" and _tag(self.parent.get(el, el)) == "choice": return
        if t == "orig" and any(_tag(c) == "reg" for c in self.parent.get(el, el)): return
        if t == "app":                                            # keep the lemma only
            for c in el:
                if _tag(c) == "lem": self._inline(c, out)
            return
        if t in ("quote", "q", "cit", "said"):
            inner = []; self._children(el, inner)
            s = "".join(inner).strip()
            if s: out.append(s if s[0] in "“\"«‘'" else f"“{s}”")
            return
        if t == "stage":
            inner = []; self._children(el, inner)
            s = "".join(inner).strip()
            if s: out.append(f"[{s}]")
            return
        if t == "speaker": return                                 # handled by the sp block
        if t == "pc":                                             # a punctuation token of a tokenised edition (PTA: 19,644 `pc`; Perseus and First1K: 4): a closing mark
            inner = []; self._children(el, inner)                 # attaches to the word before it, an opening mark to the word after, as in untokenised text
            s = "".join(inner).strip()
            if s: out.append(s + _LBN if s[0] in "([{«“‘" else _LBN + s)
            return
        if t == "w": out.append(" ")
        self._children(el, out)
        if t == "w": out.append(" ")

    def _children(self, el, out, own_text=True):
        if own_text and el.text: out.append(el.text)
        kids = list(el)
        for i, c in enumerate(kids):
            self._inline(c, out)
            if c.tail and not self._footnote_rest(c, kids[i + 1] if i + 1 < len(kids) else None): out.append(c.tail)

    def _footnote_rest(self, c, nxt):
        """A footnote closed early by the encoder: the rest of the apparatus runs as paragraph text from
        the </note> to the page break ("ΔΕ] ΒΕ b. 5. ῆν ἡ] τήν b. … ΑΒΔ] τῶν ΑΔ ΑΔΒ b." before <pb n="148"/>
        in Euclid's Data; 13 such tails in 12 files). The tail of a note whose next sibling is the page
        break and which has the apparatus shape is the footnote's; a tail of the author's words stays."""
        return _tag(c) == "note" and nxt is not None and _tag(nxt) == "pb" and _apparatus(c.tail)

    def _finish(self, pieces, verse=False):
        s = "".join(pieces)
        if self.lang == "grc": s = _cut_final_note(_cut_apparatus(s))   # the page's critical apparatus the encoder left as text; the editor's note closing a block
        s = s.replace(_PB, _LB)
        s = re.sub(rf"({_GL})[-‐­][ \t]*\n\s*(?={_GL})", r"\1", s)   # printed hyphen at a line end the encoder kept as a newline (23,307 Greek words in 934 OGA files): join
        s = re.sub(rf"[-‐­]\s*{_LB}\s*", "", s)           # printed hyphen at a line end: join
        s = re.sub(rf"\s*{_LBN}\s*", "", s)
        s = s.replace(_LB, " ")
        s = FORMAT_CHARS.sub("", s)                   # a byte-order mark, zero-width space or word joiner between the words is not text
        s = re.sub(r"(?:\.\s*){3,}", "[…] ", s)        # a printed lacuna (". . . . .", 91 dots in Eusebius PE fr.) is a gap: a model echoes the dots and stops
        s = re.sub(r"#{3,}\s*", "[…] ", s)              # an encoder's run of hash signs on a line of its own (150 in First1K's Hermogenes Περὶ ἰδεῶν, 4 in Oribasius) marks unread text the same way: the model copied them, and the row ran into the gutter of the printed page
        s = re.sub(r"U\+([0-9A-Fa-f]{4})(?![0-9A-Fa-f])", lambda m: chr(int(m.group(1), 16)), s)   # a code point left as text (Ptolemy: 1,203 "U+2220" for ∠, the ½ sign) is its character
        if self.lang == "grc":                        # a Latin capital that looks like a Greek one, alone or inside a Greek word (BΓΕ, Zυγοῦ), is a mis-encoded Greek capital
            s = SIGLA_TAIL.sub(" ", s)                # a scholion's manuscript attribution after a tilde ("~ φS", "~ ΓVΟΩΔ") goes, before the homoglyph rule reads its letters as Greek
            s = _attributions(s)                      # an attribution to a manuscript or hand between the words ("add. rec.", "Q. V.") or closing the block (". V.", ". Fl. 33.", "etc.") goes, likewise before the homoglyph rule
            s = _references(s)                        # the editor's reference between the sentences ("cf. schol. or. I 69", "Parmenides Fr. 132") goes, before the homoglyph and mark rules read its numeral and number as text
            s = _angle_sign(s)                        # ∠ is the half sign with a prime or after a numeral, the capital delta otherwise
            s = HALF_SIGN.sub("½", s)                 # the half sign set as "S\"" (semis) or "L΄" is the fraction, before the homoglyph and siglum rules see a Latin letter
            s = re.sub(r"(?<![A-Za-z])[ABEZHIKMNOPTYX](?![A-Za-z])", lambda m: m.group(0).translate(_HOMOGLYPHS), s)
            s = _DIGAMMA.sub(_digamma, s)
            s = FOLIO_MARK.sub(" ", s)                # a manuscript's folio between the words ("a 1r", "d 6v": a quire letter, a leaf, recto or verso; 87 in Diels' Simplicius, two files) is the editor's
            s = _paren_marks(s)                       # a footnote mark set with a closing parenthesis ("… λόγων 3) ἔφη", "… ἦλθεν.1) ὅτι") goes; one inside an open parenthesis stays
            s = MARK_FIRST.sub("", MARK_FREE.sub(r"\1 ", MARK_GLUED.sub("", s)))   # a number of one or two digits against or between Greek words is the editor's mark (Harvey's footnote marks in Irenaeus, line numbers every fifth line, verse numbers; 4,900 in 374 files): no ancient author writes Arabic digits
        s = PAREN.sub(lambda m: _editor_ref(m, self.lang == "grc"), s)   # the editor's references printed in the text ("(p. 45)", "(Il. 2, 3)", "(β 318 — 20)", "{Α 2}", "(ibid.)")
        if self.lang == "grc":
            s = PAGE_REF.sub("", s)                # an editor's page reference printed as text, unparenthesised ("p. 338a20", "273b 5.", "p. 264 d", "p. 206, 6") goes; after the parentheses, whose "(p. 56)" goes whole
            if not self._addr: s = _unnumber_inline(s)   # an editor's continuous numbering of the sentences inside a block ("1. Οἱ … 2. Αἱ … 3. Τὸ …", Littré's Coan Prenotions) goes; in a division keyed to another text the numbers are its line addresses (_corresp_numbers)
        return re.sub(r"\s+", " ", s).strip()        # pretty-printing breaks inside l and p are not text

    # -- blocks -------------------------------------------------------------------
    def blocks(self):
        """[(kind, text, ref), ...] in document order; ref "" for text above any citation."""
        self.out = []; self._tagged = 0; self._keep = set(); self._addr = set()
        body = self.root.find(f".//{{{TEI}}}body")
        if body is None: raise SystemExit(f"{self.path}: no TEI body")
        self._walk(body, "")
        out = _letter_callouts(_editors_paragraphs(self.out)) if self.lang == "grc" else self.out
        return _unnumber_runs(out, self._keep)

    def _push(self, kind, s, ref, keep=False):
        """A block; a fourth element counts the words the encoder tagged as another language."""
        b = [kind, s, ref]
        if self._tagged: b.append(self._tagged)
        self._tagged = 0
        if keep: self._keep.add(id(b))
        self.out.append(b)

    def _emit(self, kind, pieces, ref, verse=False):
        s = self._finish(pieces, verse)
        m = ADDRESS.match(s)                          # the address of the commented line in a division keyed to another text stays (_corresp_numbers)
        keep = bool(self._addr and m and int(re.search(r"\d+", m.group(1)).group(0)) in self._addr)
        if not keep: s = _unnumber(s, ref)
        if s: self._push(kind, s, ref, keep)
        else: self._tagged = 0

    def _has_text(self, s):
        """A word of the edition's language: a Greek word in a Greek edition, any letter otherwise."""
        return bool(GREEK_WORD.search(s)) if _lang(self.lang) == "grc" else bool(re.search(r"[^\W\d_]", s))

    def _foreign(self, el):
        """The encoder tagged `el` as a language other than the edition's (xml:lang)."""
        l = el.get(XML_LANG)
        return bool(l and self.lang and _lang(l) != _lang(self.lang))

    def _tag_foreign(self, el):
        """Count the Latin-script words of an element tagged as another language, once: at the outermost
        tagged element (Perseus' ascription above every epigram of the Anthology is docAuthor, persName
        and foreign, all Latin)."""
        if not self._foreign(el): return
        p = self.parent.get(el)
        while p is not None:
            if self._foreign(p): return
            p = self.parent.get(p)
        self._tagged += len(LATIN_WORD.findall("".join(el.itertext())))

    def _note_ok(self, el):
        """A note the rule of `_note_body` may read: not attributed to an editor (`resp`) and not tagged
        as another language than the edition's."""
        return _tag(el) == "note" and not el.get("resp") and not self._foreign(el)

    def _note_body(self, el):
        """A cited unit of a Greek edition whose text the encoder put inside `note` elements: the Suda's
        entries Αι 73 (a marginal note holding the entry's paragraph) and Κ 1755 (a footnote), a chapter
        of Aristotle's Historia animalium in First1K set as notes page by page. Ten leaf units of the
        752,000 in the two Greek clones have text only inside notes; those three are the author's Greek,
        the others an apparatus footnote (Ptolemy: the apparatus shape), an editor's cast list (Perseus'
        Frogs: `resp` names the editor) and Latin, German or English notes in place of lost or untranslated
        text (`xml:lang`, or no Greek majority). True when the unit is a leaf (no cited element inside
        it), the edition is Greek, and its notes that `_note_ok` admits together hold more Greek words
        than Latin-script ones and no apparatus shape. The exporter still owes no English for such a
        unit (`export.retained_text` skips notes), so a translation made before this rule exports."""
        if _lang(self.lang) != "grc" or any(x in self.cited for x in el.iter() if x is not el): return False
        s = " ".join(" ".join(x.itertext()) for x in el.iter() if self._note_ok(x))
        return len(GREEK_WORD.findall(s)) > len(LATIN_WORD.findall(s)) and not _apparatus(s)

    def _walk(self, el, ref):
        """Containers: text-bearing children become blocks under the current citation. A cited unit that
        yields nothing is read once more with its notes as text when `_note_body` says they are."""
        addr0 = self._addr
        if el in self.cited and el.get("corresp"): self._addr = _corresp_numbers(el.get("corresp"))
        try:
            n0 = len(self.out)
            self._walk_in(el, ref)
            if len(self.out) == n0 and not self._notes and el in self.cited and self._note_body(el):
                self._notes = True
                try: self._walk_in(el, ref)
                finally: self._notes = False
        finally: self._addr = addr0

    def _walk_in(self, el, ref):
        loose = []
        def flush():
            if loose: self._emit("p", loose, ref); loose.clear()
        if el.text and el.text.strip() and (_tag(el) != "note" or self._has_text(el.text)): loose.append(el.text)   # a note's own label ("Prov.") is the editor's
        for c in el:
            t = _tag(c)
            cref = self._ref(c) if c in self.cited else ref
            if unread(c, self.parent) and not (self._notes and self._note_ok(c)):
                pass                                              # translation, apparatus, commentary beside the text; the edition's indices, addenda, sigla
            elif t == "note":
                flush(); self._walk(c, cref)                      # a note that is the unit's text (_note_body)
            elif t == "sp":
                flush(); self._speech(c, cref)
            elif t in _BLOCK:
                flush()
                if any(x in self.cited for x in c.iter() if x is not c): self._walk(c, cref)   # a paragraph holding cited lines or segments (Batrachomyomachia p/l, Antiphon p/seg) is their container
                else: self._block(c, cref)
            elif t in _CONTAINER or t in ("choice",):
                if t in ("quote", "q", "cit") and not any(_tag(x) in _BLOCK | _CONTAINER for x in c):
                    self._inline(c, loose)                        # a short quotation in running text
                else:
                    flush(); self._walk(c, cref)
            elif c in self.cited:
                flush(); self._block(c, cref)                     # a cited segment of a paragraph is a passage of its own
            elif t in ("lb", "pb", "cb", "gap", "del", "add", "supplied", "unclear", "foreign", "hi", "emph",
                       "seg", "persName", "placeName", "name", "rs", "term", "num", "date", "title", "w", "pc",
                       "corr", "expan", "ex", "reg", "sic", "orig", "said", "stage", "c", "g", "space"):
                self._inline(c, loose)
            else:
                self._walk(c, cref)                               # unknown wrapper: look inside
            if c.tail and c.tail.strip(): loose.append(c.tail)
        flush()

    def _block(self, el, ref):
        t = _tag(el)
        if t in PROSE_BLOCKS and len(el) == 1 and _tag(el[0]) == "title" and not (el.text or "").strip() and not (el[0].tail or "").strip():
            t = "head"                                # a paragraph holding only a title is the editor's heading over a group of testimonia ("DE DEMOSTHENE I" in Usener's Dionysius; 5 in 1 file of the two clones): a Latin one goes with the label headings
        self._tag_foreign(el)
        pieces = []; self._children(el, pieces)
        if t == "head": self._emit("h", pieces, ref)
        elif t == "l": self._emit("v", pieces, ref, verse=True)
        elif t == "stage":
            s = self._finish(pieces)
            if s: self._push("p", f"[{s}]", ref)
        else: self._emit("p", pieces, ref)

    def _speech(self, sp, ref):
        """sp -> one block: the speaker's name on its own line, then the speech."""
        who, lines, prose, refs = [], [], [], []
        for c in sp:
            t = _tag(c)
            if t == "speaker": self._children(c, who)
            elif t == "l":
                p = []; self._children(c, p); s = self._finish(p, verse=True)
                if s: lines.append(s); refs.append(self._ref(c) if c in self.cited else "")
            elif t == "lg":
                for l in c:
                    if _tag(l) != "l": continue
                    p = []; self._children(l, p); s = self._finish(p, verse=True)
                    if s: lines.append(s); refs.append(self._ref(l) if l in self.cited else "")
            elif t in ("p", "ab"):
                p = []; self._children(c, p); s = self._finish(p)
                if s: prose.append(s); refs.append(self._ref(c) if c in self.cited else "")
            elif t == "stage":
                p = []; self._children(c, p); s = self._finish(p)
                if s: (lines if lines or not prose else prose).append(f"[{s}]")
            elif t not in _DROP:
                self._inline(c, prose)
        name = self._finish(who).rstrip(":.") if who else ""
        refs = [r for r in refs if r]
        cite = ref if not refs else (refs[0] if len(refs) == 1 or refs[0] == refs[-1] else f"{refs[0]}-{refs[-1]}")
        if lines:
            txt = (name + ":\n" if name else "") + "\n".join(lines)
            self._push("v", txt, cite)
        else:
            body = self._finish(prose)
            if body or name:
                self._push("p", (name + ":\n" if name else "") + body, cite)

    # -- provenance ---------------------------------------------------------------
    def edition_note(self):
        sd = self.root.find(f".//{{{TEI}}}sourceDesc")
        if sd is None: return None
        s = re.sub(r"\s+", " ", "".join(sd.itertext())).strip()
        return s[:400] or None


def author_text(path):
    """The author's text of an EpiDoc edition file exactly as `fetch` delivers it: apparatus, the
    editor's deletions and layout removed, blocks joined by newlines; "" for a file without a body.
    The catalogue counts its Greek words from this, so the queue's input check compares the fetched
    units against a count made on the same rule (a text the editor deleted is not translated and
    is not counted)."""
    ed = TEIEdition(path)
    if ed.root.find(f".//{{{TEI}}}body") is None: return ""
    return "\n".join(b[1] for b in ed.blocks())


def _in_range(ref, bound):
    """ref equals bound or lies below it (bound "1.3" covers "1.3" and "1.3.7")."""
    return ref == bound or ref.startswith(bound + ".")


def _apply_range(blocks, rng):
    """Keep the blocks from the first one inside the range start to the last inside its end."""
    start, _, end = rng.partition("-"); end = end or start
    first = next((i for i, b in enumerate(blocks) if _in_range(b[2], start)), None)
    if first is None: raise SystemExit(f"range {rng!r}: no passage {start!r} in the edition")
    last = max((i for i, b in enumerate(blocks) if _in_range(b[2], end)), default=None)
    if last is None: raise SystemExit(f"range {rng!r}: no passage {end!r} in the edition")
    return blocks[first:last + 1]


MIXED_WORD = re.compile(r"[A-Za-z]+[Ͱ-Ͽἀ-῿]|[Ͱ-Ͽἀ-῿]+[A-Za-z]")   # "KIMΩN", "ΠAN": an OCR's Greek word in capitals, part Latin
def _label_heading(b):
    """A heading that is the editor's label although a Greek letter is in it: no Greek word of two letters,
    no word mixing the scripts, and a digit or a Latin word of two letters ("Cap. Ι.", "CAPUT Χ.", "Frag. Χ",
    "Α. Pal. ix. 433", "VIII 145 fr. 6 Α": a Roman numeral or a fragment's letter the homoglyph rule made
    Greek, or a Greek book letter beside Latin words; 167 in 61 Greek files of the three clones, 25 in the
    Philodemus *De musica* fragments). A heading of a single Greek letter alone ("Β.", a book's number; 328 in
    48 files) and a title in mixed capitals, an OCR's Greek ("34. KIMΩN."; 57 in 18 files), stay."""
    t = b[1]
    return b[0] == "h" and not GREEK_LETTERS2.search(t) and not MIXED_WORD.search(t) and bool(LATIN_WORD.search(t) or re.search(r"\d", t))
EDITORS_DIVISION_WORDS = 50


def editors_divisions(blocks):
    """The cited divisions of an edition that are the editor's throughout, as the citations of the blocks the
    adapter reads (`1`, `3.2`): fifty or more Latin-script words nobody tagged as another language, twice the
    Greek words or more, over all the blocks of a division once the paragraph rules have run. The paragraph rules
    (`_editors_paragraphs`) read a paragraph at a time and keep one whose Greek is more than a quarter of its
    Latin; an editor's excursus or commentary in German or Latin that quotes the Greek at every step passes them
    paragraph by paragraph (Hultsch's mathematical excursus on Proclus' Republic commentary, cited as chapter 14
    of the work: 15 paragraphs, 717 Latin-script words with 322 Greek words quoted inside), and so does a Latin
    version of the text, a Latin preface or a Latin fragment cited as a division. The queue's Latin check then
    quarantined the whole work for the one division. Nothing in such a division is the author's Greek: its
    blocks go (`under`), and the exporter owes no English for its passages, asking this function of the same
    blocks. A division is judged at every citation level, a chapter and each of its sections alone; a Greek
    division whose editor's paragraphs the paragraph rules already dropped is judged on what remains, so a
    chapter of the text is never taken for the editor's over its footnotes. Twice the Greek, not merely more:
    a Greek chapter whose encoder left the notes untagged in the text runs near one Latin-script word per Greek
    word (Hippolytus' Refutatio 7.33, a chapter of Methodius, one of Epiphanius, a proposition of Archimedes in
    the set's files, at 1.0–1.6 to one) and stays; the editor's own prose quoting the Greek runs at two or more
    (Hultsch 2.3, an editor's Latin note cited as a Homeric question of Porphyry 2.9, a collation entry cited as
    a verse of the Greek Enoch 3.0, Rufinus' Latin outweighing the Greek fragments in four homilies of Origen on
    Luke 2.0–2.8, a fragment of Musonius that survives only in Gellius' Latin 3.7, two testimonia in an unused
    Babrius edition): ten divisions in six works of the 1,290 edition files of the OGA set, 2,670 Greek words
    quoted inside them, when the rule was set (2026-12-16). The editor's prose quotes the Greek at every step,
    so its Latin-script words come in many short runs (Hultsch's excursus: 94 runs of 728 words, the longest
    42). A division whose Latin lies mainly in one run (the longest run of Latin-script words with no Greek
    letter between them holds half of them or more) is the author's Greek with an untagged passage of the
    editor's inside it, a parallel version or a long note, and is not the editor's throughout: Hippolytus'
    Refutatio 7.33.1 (Irenaeus' Latin after the Greek, 119 words in one run beside 57 Greek) and a section of
    the Greek Enoch (Dillmann's German of the Ethiopic between the Greek fragments, runs of 72 and 42 beside 38
    Greek) went whole under the count alone (2026-12-20); such a run is cut from the paragraph instead
    (`cut_latin_runs`). The exception asks for the author's Greek as well: a run of ten or more Greek words
    with no Latin-script word between them (a Latin version or note with a Greek lemma or a few quoted words
    has none and goes whole as before). Returns the set of citations."""
    counts = {}
    for b in blocks:
        if len(b) < 3 or not b[2]: continue
        parts = str(b[2]).split("-")[0].split(".")
        g = len(GREEK_WORD.findall(b[1])); la = max(0, len(LATIN_WORD.findall(b[1])) - (b[3] if len(b) > 3 else 0))
        longest = max((n for _, _, n in latin_runs(b[1])), default=0) if len(b) == 3 else 0    # a block with tagged words is not read for runs
        greek = max((n for _, _, n in greek_runs(b[1])), default=0) if len(b) == 3 else 0
        for k in range(1, len(parts) + 1):
            c = counts.setdefault(".".join(parts[:k]), [0, 0, 0, 0]); c[0] += g; c[1] += la; c[2] = max(c[2], longest); c[3] = max(c[3], greek)
    return {ref for ref, (g, la, longest, greek) in counts.items()
            if la >= EDITORS_DIVISION_WORDS and la >= 2 * g and not (2 * longest >= la and greek >= GREEK_RUN_WORDS)}


LATIN_RUN_WORDS = 20     # a run of Latin-script words this long inside a Greek paragraph is the editor's (cut_latin_runs)
GREEK_RUN_WORDS = 10     # a run of Greek words this long is the author's text, not a lemma or a quotation (editors_divisions)


def _runs(s, latin):
    runs, cur = [], None
    for m in re.finditer(r"[A-Za-z]{2,}|[Ͱ-Ͽἀ-῿]+", s):
        if (m.group(0)[0] < "\u0080") == latin:
            if cur is None: cur = [m.start(), m.end(), 1]
            else: cur[1] = m.end(); cur[2] += 1
        elif cur is not None: runs.append(tuple(cur)); cur = None
    if cur is not None: runs.append(tuple(cur))
    return runs


def latin_runs(s):
    """[(start, end, words)] of every maximal run of Latin-script words in `s` with no Greek letter between
    them (digits, punctuation, single letters and brackets do not end a run)."""
    return _runs(s, True)


def greek_runs(s):
    """[(start, end, words)] of every maximal run of Greek words in `s` with no Latin-script word between them."""
    return _runs(s, False)


def cut_latin_runs(blocks, min_words=LATIN_RUN_WORDS):
    """The blocks with every run of `min_words` or more Latin-script words cut out of an untagged paragraph of
    a Greek edition, and [(ref, words cut)]. No Greek author writes twenty Latin-script words in a row; such a
    run inside a Greek paragraph is the editor's, left untagged by the encoder: the Latin version printed after
    a Greek fragment (Jerome's Latin of Origen's homilies on Luke, 248 words in one run between two Greek runs),
    an editor's note (Crusius' Latin on Babrius), a parallel in another language (Irenaeus' Latin in Hippolytus
    7.33.1, Dillmann's German in the Greek Enoch), once an English translation left in the Greek file (Eusebius'
    History 10.8). 100 such paragraphs in 25 of the 2,139 Greek edition files of the OGA set when the rule was
    set (2026-12-20), every one the editor's; a Greek paragraph quoting a few Latin words (under twenty in a
    row) is left as it is. The rule runs after the division rule (`editors_divisions`), so an excursus whose
    Latin runs are shorter is still judged on its whole text and goes whole. A paragraph the encoder tagged for
    language (a fourth field) is not read: the tags say what is Latin there."""
    out, cut = [], []
    for b in blocks:
        if b[0] == "p" and len(b) == 3:
            runs = [r for r in latin_runs(b[1]) if r[2] >= min_words]
            if runs:
                t = b[1]
                for a, z, _ in reversed(runs): t = t[:a] + " " + t[z:]
                b = [b[0], re.sub(r"\s+", " ", t).strip(), b[2]]
                cut.append((b[2], sum(n for _, _, n in runs)))
        out.append(b)
    return out, cut


def cut_latin_runs_note(cut):
    """One line naming the passages whose Latin-script runs were cut, with the words, for the fetch log and work.json."""
    return f"Latin-script run(s) of {LATIN_RUN_WORDS} words or more cut from the text as the editor's: " + ", ".join(f"{ref} ({n} words)" for ref, n in cut)


def under(ref, divisions):
    """A citation (or the first of a range) lies in one of `divisions` or is one of them."""
    first = str(ref or "").split("-")[0]
    return any(first == d or first.startswith(d + ".") for d in divisions)


def editors_divisions_note(blocks, divisions):
    """One line naming the divisions left out with their counts, for the fetch log and work.json."""
    tops = sorted((d for d in divisions if not under(d, divisions - {d})), key=lambda d: [int(x) if x.isdigit() else x for x in d.split(".")])
    parts = []
    for d in tops:
        bs = [b for b in blocks if len(b) > 2 and under(b[2], {d})]
        g = sum(len(GREEK_WORD.findall(b[1])) for b in bs); la = sum(max(0, len(LATIN_WORD.findall(b[1])) - (b[3] if len(b) > 3 else 0)) for b in bs)
        parts.append(f"{d} ({la} Latin-script words, {g} Greek)")
    return "division(s) left out as the editor's prose throughout: " + ", ".join(parts)


def _units_from_blocks(blocks, urn, depth, lo=2000, hi=12000):
    """Group blocks into units of lo..hi Greek words along the citation hierarchy. A unit's title
    is its own first heading or None: the work title from the TEI header or __cts__.xml is not
    text and never enters the translation."""
    gw = lambda bs: sum(len(GREEK_WORD.findall(b[1])) for b in bs)
    # an editor's label in Latin or English above or between the cited passages is not text (_label_heading:
    # also one whose only Greek is a single letter), nor is a cited paragraph without a Greek word whose
    # Latin-script words nobody tagged as another language ("Reliqua desunt.", a table of page numbers at the
    # end of Alypius); a tagged one (a Latin ascription) stays
    blocks = [b for b in blocks if not _label_heading(b) and (GREEK_WORD.search(b[1])
              or (b[2] and b[0] != "h" and (len(b) > 3 or not LATIN_WORD.search(b[1]))))]
    first = lambda k: k.split("-")[0]
    last = lambda k: k.split("-")[-1]

    def divisions(bs, level):
        """Split a block list by the first `level` citation components, document order.
        Blocks above any citation (a book heading) go with the division that follows."""
        out, cur, key = [], [], None
        for b in bs:
            k = ".".join(first(b[2]).split(".")[:level]) if b[2] else None
            if k is not None and k != key and cur and key is not None:
                out.append((key, cur)); cur = []
            if k is not None: key = k
            cur.append(b)
        if cur: out.append((key, cur))
        return out

    def pieces(bs, level):
        """(first key, last key, blocks) per division; keys are citations cut to `level`."""
        out = []
        for key, part in divisions(bs, level):
            end = ".".join(last(part[-1][2]).split(".")[:level]) if key and part[-1][2] else key
            if gw(part) <= hi or key is None: out.append((key, end, part))
            elif level < depth: out += pieces(part, level + 1)
            else:                                            # no deeper citation level: cut by size
                cur = []
                for b in part:
                    if cur and gw(cur) + gw([b]) > hi: out.append((key, key, cur)); cur = []
                    cur.append(b)
                if cur: out.append((key, key, cur))
        return out

    units, cur, keys = [], [], []
    def close():
        if not cur: return
        ks = [k for k in keys if k[0]]
        ref = "" if not ks else (ks[0][0] if ks[0][0] == ks[-1][1] else f"{ks[0][0]}-{ks[-1][1]}")
        head = cur[0][1] if cur[0][0] == "h" else None
        units.append({"source": f"{urn}:{ref}" if ref else urn, "title": head, "blocks": list(cur)})
        cur.clear(); keys.clear()
    for start, end, part in pieces(blocks, 1):
        if cur and (gw(cur) >= lo or gw(cur) + gw(part) > hi): close()
        cur += part; keys.append((start, end))
    close()
    return units


def repo_version(repo):
    """How a repository directory is versioned: ("commit", sha) for a git clone, ("release", name) for an
    unpacked release whose root holds a `.snapshot` file naming it (scaife-local's build-oga-corpora.py
    writes one, e.g. "canonical-greekLit-0.0.11376425141"), else (None, None): the per-file digests in
    `files` are the pin either way."""
    try:
        sha = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        if sha: return "commit", sha
    except Exception:
        pass
    try:
        with open(os.path.join(repo, ".snapshot"), encoding="utf-8") as fh:
            name = fh.read().strip()
        if name: return "release", name
    except OSError:
        pass
    return None, None

def from_cts(work, repo, urns, keep_del=False, rng=None, update=False):
    cfg_f = f"{work}/work.json"
    cfg = read_json(cfg_f) if os.path.exists(cfg_f) else {}
    src = dict(cfg.get("source") or {})
    files = []
    for urn in urns: files += [f for f in _urn_files(repo, urn) if f not in files]
    recorded = {f["path"]: f["sha256"] for f in src.get("files", []) if isinstance(f, dict)}   # a template's text-adapter file list is not a record
    units, notes, fl, langs = [], [], [], []
    for f in files:
        rel = os.path.relpath(f, repo)
        sha = hashlib.sha256(open(f, "rb").read()).hexdigest()
        if rel in recorded and recorded[rel] != sha and not update:
            raise SystemExit(f"{rel} changed since it was recorded in work.json (sha256 {recorded[rel][:12]} -> "
                             f"{sha[:12]}); re-run with --update to accept the new text")
        fl.append({"path": rel, "sha256": sha})
        ed = TEIEdition(f, keep_del)
        if ed.lang: langs.append(ed.lang)
        blocks = ed.blocks()
        gone = editors_divisions(blocks)
        if gone:
            line = editors_divisions_note(blocks, gone)
            print(f"  {rel}: {line}"); notes.append(f"{ed.urn}: {line}")
            blocks = [b for b in blocks if not (len(b) > 2 and under(b[2], gone))]
        blocks, cut = cut_latin_runs(blocks)
        if cut:
            line = cut_latin_runs_note(cut)
            print(f"  {rel}: {line}"); notes.append(f"{ed.urn}: {line}")
        if rng:
            start, _, end = rng.partition("-")
            if not any(_in_range(b[2], start) or _in_range(b[2], end or start) for b in blocks):
                print(f"  {rel}: no passage of range {rng!r}; the file is left out of this run"); continue   # a work in several files: the range is in some of them
            blocks = _apply_range(blocks, rng)
        us = _units_from_blocks(blocks, ed.urn, ed.depth)
        if not cfg.get("title") and _cts_title(f): cfg["title"] = _cts_title(f)     # the work title for prompts and the book heading
        gwords = sum(len(GREEK_WORD.findall(b[1])) for b in blocks)
        print(f"  {rel}: {len(blocks)} blocks, {gwords} Greek words, citation depth {ed.depth}, {len(us)} units")
        units += us
        n = ed.edition_note()
        if n: notes.append(f"{ed.urn}: {n}")
    if rng and not units: raise SystemExit(f"range {rng!r}: no passage of it in any edition file of the work")
    kind, version = repo_version(repo)
    src.update({"adapter": "cts", "repo": repo, "urns": list(urns), "keep_del": bool(keep_del),
                "commit": version if kind == "commit" else None, "release": version if kind == "release" else None,
                "files": fl, "fetched": time.strftime("%Y-%m-%d"), "notes": notes})
    if rng: src["range"] = rng
    else: src.pop("range", None)
    cfg["source"] = src
    # a new work takes its language and the citation markers from the URN namespace, so a
    # work.json made by hand or by the queue cannot chunk Greek as Arabic by omission
    lang = {"greekLit": ("grc", "Greek"), "latinLit": ("la", "Latin")}.get((urns[0].split(":") + [""] * 3)[2])
    if not lang and langs:                                       # another namespace (pta, ...): the edition's own xml:lang
        lang = {"grc": ("grc", "Greek"), "la": ("la", "Latin"), "lat": ("la", "Latin")}.get(langs[0].split("-")[0].lower())
    if lang and "source_lang" not in cfg: cfg["source_lang"], cfg["source_lang_name"] = lang
    cfg.setdefault("cite_marks", ["\u27e6", "\u27e7"])          # ⟦ ⟧: neither occurs in either repository
    cfg.setdefault("heading_marker", "\u27e6#\u27e7")
    os.makedirs(work, exist_ok=True)
    write_json(cfg_f, cfg)
    save(work, units)


def from_config(work, update=False):
    cfg = read_json(f"{work}/work.json").get("source")
    if not cfg: raise SystemExit(f"{work}/work.json has no \"source\" block")
    if cfg["adapter"] == "wikisource":
        from_wikisource(work, cfg["site"], cfg.get("toc", []), cfg.get("page", []), cfg.get("chapter_regex"))
    elif cfg["adapter"] == "text":
        files = [f if os.path.isabs(f) else os.path.join(work, f) for f in cfg["files"]]
        from_text(work, files, cfg.get("heading_regex"))
    elif cfg["adapter"] == "cts":
        from_cts(work, cfg["repo"], cfg["urns"], cfg.get("keep_del", False), cfg.get("range"), update)
    else:
        raise SystemExit(f"unknown adapter {cfg['adapter']!r}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch"); f.add_argument("--work", required=True)
    f.add_argument("--update", action="store_true", help="accept source files that changed since they were recorded")
    c = sub.add_parser("cts"); c.add_argument("--work", required=True); c.add_argument("--repo", required=True)
    c.add_argument("--urn", action="append", required=True); c.add_argument("--range")
    c.add_argument("--keep-del", action="store_true"); c.add_argument("--update", action="store_true")
    t = sub.add_parser("text"); t.add_argument("--work", required=True); t.add_argument("files", nargs="+")
    t.add_argument("--heading-regex")
    w = sub.add_parser("wikisource"); w.add_argument("--work", required=True); w.add_argument("--site", required=True)
    w.add_argument("--toc", nargs="*", default=[]); w.add_argument("--page", nargs="*", default=[])
    w.add_argument("--chapter-regex")
    a = ap.parse_args()
    if a.cmd == "fetch": from_config(a.work, a.update)
    elif a.cmd == "cts": from_cts(a.work, os.path.abspath(a.repo), a.urn, a.keep_del, a.range, a.update)
    elif a.cmd == "text": from_text(a.work, a.files, a.heading_regex)
    else: from_wikisource(a.work, a.site, a.toc, a.page, a.chapter_regex)

if __name__ == "__main__":
    main()
