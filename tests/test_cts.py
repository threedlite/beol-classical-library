"""Offline tests for the cts (EpiDoc TEI) source adapter. Fixtures are synthetic: made-up
Greek words in the structures Perseus and First1K files use. Run: python3 -m unittest discover -s tests"""
import json, os, sys, tempfile, unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import sources

TEI_OPEN = '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>T</title></titleStmt>' \
           '<sourceDesc><bibl>Editor Ed., Leipzig 1900</bibl></sourceDesc></fileDesc><encodingDesc><refsDecl n="CTS">%s' \
           '</refsDecl></encodingDesc></teiHeader><text><body>%s</body></text></TEI>'


def pat(*levels):
    """cRefPattern elements for the given level steps, deepest first as the real files have them."""
    out = []
    for k in range(len(levels), 0, -1):
        path = "/tei:TEI/tei:text/tei:body/tei:div" + "".join(
            ("//" if levels[i].startswith("//") else "/") + f"tei:{levels[i].lstrip('/')}[@n='${i+1}']" for i in range(k))
        out.append(f'<cRefPattern n="l{k}" matchPattern="x" replacementPattern="#xpath({path})"/>')
    return "".join(out)


def repo_with(files):
    """A fake clone: data/<tg>/<work>/<file> plus a __cts__.xml title."""
    d = tempfile.mkdtemp()
    for name, xml in files.items():
        tg, wk = name.split(".")[:2]
        wd = os.path.join(d, "data", tg, wk); os.makedirs(wd, exist_ok=True)
        with open(os.path.join(wd, name), "w", encoding="utf-8") as f: f.write(xml)
        with open(os.path.join(wd, "__cts__.xml"), "w", encoding="utf-8") as f:
            f.write('<ti:work xmlns:ti="http://chs.harvard.edu/xmlns/cts" urn="x"><ti:title xml:lang="eng">Fixture Title</ti:title></ti:work>')
    return d


def fetch(files, urn, **kw):
    repo = repo_with(files); work = tempfile.mkdtemp()
    sources.from_cts(work, repo, [urn], **kw)
    return json.load(open(f"{work}/src/units.json")), json.load(open(f"{work}/work.json")), work, repo


def alltext(units): return "\n".join(b[1] for u in units for b in u["blocks"])


LINES_IN_P = TEI_OPEN % ('<cRefPattern n="line" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:p//tei:l[@n=\'$1\'])"/>', '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<p><l n="1">Ἄλφα βῆτα</l><l n="2">γάμμα δέλτα</l></p><p><l n="3">ἔψιλον ζῆτα</l></p></div>''')

SEGS_IN_P = TEI_OPEN % ('<cRefPattern n="section" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:p/tei:seg[@n=\'$1\'])"/>', '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<p><seg n="1"><milestone unit="section" n="1"/>Ἄλφα βῆτα</seg><seg n="2"><milestone unit="section" n="2"/>γάμμα δέλτα</seg></p></div>''')


NESTED_UNDER_LEAVES = TEI_OPEN % ('<cRefPattern n="chapter" matchPattern="(.+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n=\'$1\'])"/>', '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="book" n="1"><div type="textpart" subtype="chapter" n="1"><p>Ἄλφα βῆτα</p></div><div type="textpart" subtype="chapter" n="2"><p>γάμμα δέλτα</p></div></div>
<div type="textpart" subtype="book" n="2"><div type="textpart" subtype="chapter" n="1"><p>ἔψιλον ζῆτα</p></div></div>
<div type="textpart" subtype="book" n="3"><p>ἦτα θῆτα</p></div></div>''')


class TestDeclarationShallowerThanText(unittest.TestCase):
    """First1K's De morbis declares one level, "chapter", whose elements are the four books, each holding
    its chapters (21 OGA editions, 2026-12-13). The declaration is extended by the numbered divisions nested
    under its leaves, named by their own subtype; a declared level misnamed for its elements takes theirs."""

    def test_the_scheme_is_extended_by_the_nested_divisions(self):
        pats = sources.cts_patterns(ET.fromstring(NESTED_UNDER_LEAVES))
        self.assertEqual([(c.get("n"), c.get("matchPattern")) for c in pats], [("book", "(.+)"), ("chapter", "(.+)\\.(.+)")])
        self.assertEqual(pats[1].get("replacementPattern"), "#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1']/tei:div[@n='$2'])")
        units, cfg, work, repo = fetch({"tlg9001.tlg001.test-grc1.xml": NESTED_UNDER_LEAVES}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        refs = [b[2] for u in units for b in u["blocks"]]
        self.assertEqual(refs, ["1.1", "1.2", "2.1", "3"])                 # a book without chapters stays a passage of its own
        self.assertEqual(sources.TEIEdition(os.path.join(repo, "data/tlg9001/tlg001/tlg9001.tlg001.test-grc1.xml")).depth, 2)

    def test_a_declaration_matching_the_text_is_left_alone(self):
        two = TEI_OPEN % (pat("div", "div"), '''<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="book" n="1"><div type="textpart" subtype="chapter" n="1"><p>Ἄλφα βῆτα</p></div></div></div>''')
        self.assertEqual([c.get("n") for c in sources.cts_patterns(ET.fromstring(two))], ["l1", "l2"])   # names as declared, nothing added
        self.assertEqual(sources.cts_patterns(ET.fromstring(TEI_OPEN % ("", "<div/>"))), [])

    def test_an_added_level_sharing_a_declared_name_is_numbered(self):
        xml = NESTED_UNDER_LEAVES.replace(' subtype="book"', "")       # the books carry no subtype: "chapter" stays theirs
        self.assertEqual([c.get("n") for c in sources.cts_patterns(ET.fromstring(xml))], ["chapter", "chapter2"])


class TestCitedElementsInsideParagraphs(unittest.TestCase):
    """Batrachomyomachia (tlg1220): the lines are cited inside `p` elements; Antiphon (tlg0591): the
    sections are `seg`s of a `p`. A paragraph that holds cited elements is their container, and a cited
    segment is a passage of its own, so every unit carries citations."""

    def test_lines_inside_paragraphs_are_cited_verse(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": LINES_IN_P}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]], [["v", "Ἄλφα βῆτα", "1"], ["v", "γάμμα δέλτα", "2"], ["v", "ἔψιλον ζῆτα", "3"]])

    def test_segments_of_a_paragraph_are_cited_prose(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": SEGS_IN_P}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]], [["p", "Ἄλφα βῆτα", "1"], ["p", "γάμμα δέλτα", "2"]])


PROSE = TEI_OPEN % (pat("div", "div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
 <div type="textpart" subtype="book" n="1"><head>Βίβλος πρώτη</head>
  <div type="textpart" subtype="chapter" n="1"><p>Ἄλφα βῆτα<note type="footnote">om. codd. Bekk.</note> γάμμα
   <del>δέλτα</del> <add>ἔψιλον</add> ζῆτα <gap reason="lost"/> ἦτα.</p></div>
  <div type="textpart" subtype="chapter" n="2"><p>Θῆτα <app><lem>ἰῶτα</lem><rdg wit="#A">κάππα</rdg></app>
   <choice><sic>λάμδα</sic><corr>λάμβδα</corr></choice> μῦ <bibl>Ald. p. 3</bibl> νῦ.</p></div>
 </div>
 <div type="textpart" subtype="book" n="2">
  <div type="textpart" subtype="chapter" n="1a"><p>Ξῖ ὄμικρον.</p></div>
  <div type="textpart" subtype="chapter" n="2"><p>Πῖ ῤῶ.</p></div>
 </div>
 <div type="commentary"><p>Σίγμα ταῦ: nota editoris.</p></div>
</div>''')


URN_COMMENTARY = TEI_OPEN % (pat("div"), '''
<div type="commentary" n="urn:cts:greekLit:tlg9002.tlg001.test-grc1" xml:lang="grc">
 <div type="textpart" subtype="paragraph" n="1"><p>Ἄλφα βῆτα γάμμα.</p></div>
 <div type="textpart" subtype="paragraph" n="2"><p>Δέλτα ἔψιλον.</p></div>
</div>
<div type="translation"><p>Alpha beta gamma.</p></div>''')


class TestRangeOverSeveralFiles(unittest.TestCase):
    """A work in several edition files (Diodorus: three Perseus files) fetched with --range keeps the
    files that hold the range and leaves the others out; a range in no file is refused."""
    def files(self):
        body = lambda book, words: f'<div type="edition" n="urn:cts:greekLit:tlg9999.tlg001.x-grc{book}" xml:lang="grc"><div type="textpart" subtype="book" n="{book}"><div type="textpart" subtype="chapter" n="1"><p>{words}</p></div></div></div>'
        return {"tlg9999.tlg001.x-grc1.xml": TEI_OPEN % (pat("div", "div"), body(1, "αβγ δεζ ηθι")),
                "tlg9999.tlg001.x-grc2.xml": TEI_OPEN % (pat("div", "div"), body(2, "κλμ νξο"))}

    def test_only_the_files_holding_the_range_are_read(self):
        units, cfg, work, repo = fetch(self.files(), "urn:cts:greekLit:tlg9999.tlg001", rng="2")
        self.assertEqual([b[2] for u in units for b in u["blocks"]], ["2.1"]); self.assertEqual(cfg["source"]["range"], "2")
        self.assertEqual(len(cfg["source"]["files"]), 2)                                  # both files stay recorded
        units, _, _, _ = fetch(self.files(), "urn:cts:greekLit:tlg9999.tlg001")
        self.assertEqual([b[2] for u in units for b in u["blocks"]], ["1.1", "2.1"])
        with self.assertRaises(SystemExit) as cm: fetch(self.files(), "urn:cts:greekLit:tlg9999.tlg001", rng="7")
        self.assertIn("no passage of it in any edition file", str(cm.exception))


class TestEditionDiv(unittest.TestCase):
    def test_the_div_with_the_urn_is_the_text_whatever_its_type(self):
        """First1K commentaries (Theophylactus, Michael of Ephesus) put type="commentary" on the
        edition div itself; the URN says which div is the text. A translation or commentary beside
        it, without a URN, is still not the text."""
        units, work, _, _ = fetch({"tlg9002.tlg001.test-grc1.xml": URN_COMMENTARY}, "urn:cts:greekLit:tlg9002.tlg001")
        text = alltext(units)
        self.assertIn("Ἄλφα βῆτα γάμμα.", text); self.assertIn("Δέλτα ἔψιλον.", text)
        self.assertNotIn("Alpha", text)
        self.assertEqual([b[2] for u in units for b in u["blocks"]], ["1", "2"])


class TestProse(unittest.TestCase):
    def test_citations_blocks_and_stripping(self):
        units, cfg, work, repo = fetch({"tlg9001.tlg001.test-grc1.xml": PROSE}, "urn:cts:greekLit:tlg9001.tlg001")
        self.assertEqual(len(units), 1)
        blocks = units[0]["blocks"]
        self.assertEqual([b[0] for b in blocks], ["h", "p", "p", "p", "p"])
        self.assertEqual([b[2] for b in blocks], ["1", "1.1", "1.2", "2.1a", "2.2"])
        self.assertEqual(blocks[1][1], "Ἄλφα βῆτα γάμμα ἔψιλον ζῆτα […] ἦτα.")       # note, del gone; add kept; gap marked
        self.assertEqual(blocks[2][1], "Θῆτα ἰῶτα λάμβδα μῦ νῦ.")                   # lem kept, rdg/sic/bibl gone
        t = alltext(units)
        for bad in ("om.", "codd.", "Bekk", "κάππα", "λάμδα", "Ald.", "δέλτα", "nota editoris", "Σίγμα"):
            self.assertNotIn(bad, t)
        self.assertEqual(units[0]["title"], "Βίβλος πρώτη")
        self.assertEqual(units[0]["source"], "urn:cts:greekLit:tlg9001.tlg001.test-grc1:1-2")
        src = cfg["source"]
        self.assertEqual(src["adapter"], "cts"); self.assertEqual(len(src["files"]), 1)
        self.assertEqual(len(src["files"][0]["sha256"]), 64); self.assertIn("Leipzig 1900", src["notes"][0])

    def test_a_printed_lacuna_is_a_gap(self):
        """Eusebius, Praeparatio fragment 1.2: 91 printed dots before the text; the draft model echoed
        the dots and stopped. A run of three or more dots is the same gap mark as `gap`; a sentence's
        own full stop is untouched."""
        units, *_ = fetch({"tlg9001.tlg001.test-grc1.xml": PROSE.replace("Πῖ ῤῶ.", "Πῖ . . . . . . ῤῶ. Σάν... τάν. ########## Ταῦ #a τό.")}, "urn:cts:greekLit:tlg9001.tlg001")
        self.assertEqual(units[0]["blocks"][4][1], "Πῖ […] ῤῶ. Σάν[…] τάν. […] Ταῦ #a τό.")   # an encoder's run of hash signs is the same gap; a lone sign is left
        self.assertEqual(units[0]["blocks"][1][1], "Ἄλφα βῆτα γάμμα ἔψιλον ζῆτα […] ἦτα.")

    def test_code_points_left_as_text_and_latin_lookalike_capitals(self):
        """Ptolemy, Syntaxis (First1K): 1,203 literal "U+2220" where the edition means ∠ (the ½ sign, which the angle rule then reads as ½), and
        diagram letters typed as Latin capitals (BΓΕ, Zυγοῦ). The input check took them for sigla."""
        units, *_ = fetch({"tlg9001.tlg001.test-grc1.xml": PROSE.replace("Πῖ ῤῶ.", "Πῖ ὑπὸ BΓΕ δ U+2220΄ Zυγοῦ U+03F2ώματα Caesar ῤῶ.")}, "urn:cts:greekLit:tlg9001.tlg001")
        self.assertEqual(units[0]["blocks"][4][1], "Πῖ ὑπὸ ΒΓΕ δ ½ Ζυγοῦ ϲώματα Caesar ῤῶ.")

    def test_keep_del_and_range(self):
        units, *_ = fetch({"tlg9001.tlg001.test-grc1.xml": PROSE}, "urn:cts:greekLit:tlg9001.tlg001", keep_del=True)
        self.assertIn("[δέλτα]", units[0]["blocks"][1][1])
        units, cfg, *_ = fetch({"tlg9001.tlg001.test-grc1.xml": PROSE}, "urn:cts:greekLit:tlg9001.tlg001", rng="2")
        self.assertEqual([b[2] for b in units[0]["blocks"]], ["2.1a", "2.2"])
        self.assertEqual(cfg["source"]["range"], "2")
        units, *_ = fetch({"tlg9001.tlg001.test-grc1.xml": PROSE}, "urn:cts:greekLit:tlg9001.tlg001", rng="1.2-2.1a")
        self.assertEqual([b[2] for b in units[0]["blocks"]], ["1.2", "2.1a"])

    def test_changed_file_refused_unless_update(self):
        units, cfg, work, repo = fetch({"tlg9001.tlg001.test-grc1.xml": PROSE}, "urn:cts:greekLit:tlg9001.tlg001")
        f = os.path.join(repo, cfg["source"]["files"][0]["path"])
        with open(f, "a", encoding="utf-8") as fh: fh.write("\n")
        with self.assertRaises(SystemExit): sources.from_config(work)
        sources.from_config(work, update=True)                              # accepted when asked


VERSE = TEI_OPEN % (pat("div", "//l"), '''
<div type="edition" n="urn:cts:greekLit:tlg9002.tlg001.test-grc1" xml:lang="grc">
 <div type="textpart" subtype="book" n="1">
  <l n="1">Ἄλφα βῆτα
     γάμμα</l>
  <l n="2">Δέλτα<note>v. l. ἔψιλον</note> ζῆτα</l>
  <lg type="stanza"><l n="3">Ἦτα θῆτα</l><l n="4">Ἰῶτα κάππα</l></lg>
 </div>
</div>''')

NO_TEXTPART = TEI_OPEN % (pat("l"), '''
<div type="edition" n="urn:cts:greekLit:tlg9003.tlg001.test-grc1" xml:lang="grc">
 <l n="1">Ἄλφα βῆτα</l><l n="2">Γάμμα δέλτα</l>
</div>''')


class TestVerse(unittest.TestCase):
    def test_lines_under_book_and_stanza(self):
        units, *_ = fetch({"tlg9002.tlg001.test-grc1.xml": VERSE}, "urn:cts:greekLit:tlg9002.tlg001.test-grc1")
        b = units[0]["blocks"]
        self.assertEqual([x[0] for x in b], ["v"] * 4)
        self.assertEqual([x[2] for x in b], ["1.1", "1.2", "1.3", "1.4"])
        self.assertEqual(b[0][1], "Ἄλφα βῆτα γάμμα"); self.assertEqual(b[1][1], "Δέλτα ζῆτα")

    def test_poem_without_textpart_divs(self):
        units, cfg, *_ = fetch({"tlg9003.tlg001.test-grc1.xml": NO_TEXTPART}, "urn:cts:greekLit:tlg9003")   # textgroup URN
        self.assertEqual([(x[0], x[2]) for x in units[0]["blocks"]], [("v", "1"), ("v", "2")])
        self.assertIsNone(units[0]["title"])                 # the __cts__ work title is not a heading in the text
        self.assertEqual(cfg["title"], "Fixture Title")      # it becomes the work title when work.json has none


DRAMA = TEI_OPEN % ('<cRefPattern n="line" matchPattern="x" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div//tei:l[@n=\'$1\'])"/>', '''
<div type="edition" n="urn:cts:greekLit:tlg9004.tlg001.test-grc1" xml:lang="grc">
 <div type="textpart" subtype="Prologue">
  <sp><speaker>Δικαιόπολις</speaker><l n="1">Ἄλφα βῆτα</l><l n="2">γάμμα δέλτα</l></sp>
  <stage>ἔρχεται</stage>
  <sp><speaker>Κῆρυξ</speaker><l n="3">ἔψιλον</l></sp>
  <sp><speaker>Χορός</speaker><lg type="strophe"><l n="4">ζῆτα</l><l n="4a">ἦτα</l></lg></sp>
 </div>
</div>''')


class TestDrama(unittest.TestCase):
    def test_speeches(self):
        units, *_ = fetch({"tlg9004.tlg001.test-grc1.xml": DRAMA}, "urn:cts:greekLit:tlg9004.tlg001")
        b = units[0]["blocks"]
        self.assertEqual(b[0], ["v", "Δικαιόπολις:\nἌλφα βῆτα\nγάμμα δέλτα", "1-2"])
        self.assertEqual(b[1], ["p", "[ἔρχεται]", ""])
        self.assertEqual(b[2], ["v", "Κῆρυξ:\nἔψιλον", "3"])
        self.assertEqual(b[3], ["v", "Χορός:\nζῆτα\nἦτα", "4-4a"])
        self.assertEqual(units[0]["source"], "urn:cts:greekLit:tlg9004.tlg001.test-grc1:1-4a")


COMMENTARY = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9005.tlg001.test-grc1" xml:lang="grc">
 <head>SIMPLICII IN LIBROS</head>
 <div type="textpart" subtype="chapter" n="1">
  <p><quote>Ἄλφα βῆτα</quote> τοῦτο λέγει· <q>γάμμα</q> δέλτα <ref target="x">Ambr.</ref> ἔψιλον.</p>
  <p>Ζῆτα ἦτα<pb n="12"/> θῆτα κατη-
   <lb n="5"/>γορία ἰῶτα κάπ<lb n="6" break="no"/>πα λάμβδα<lb n="7"/>μῦ <seg type="variant">νῦ</seg> ξῖ ὄμι-
   κρον πῖ- ῥῶ.</p>
 </div>
</div>''')


class TestCommentaryAndBreaks(unittest.TestCase):
    def test_lemmata_breaks_and_variants(self):
        units, *_ = fetch({"tlg9005.tlg001.test-grc1.xml": COMMENTARY}, "urn:cts:greekLit:tlg9005.tlg001")
        b = units[0]["blocks"]
        self.assertEqual([x[0] for x in b], ["p", "p"])                     # the editor's Latin title is dropped
        self.assertEqual(b[0][1], "“Ἄλφα βῆτα” τοῦτο λέγει· “γάμμα” δέλτα ἔψιλον.")
        self.assertEqual(b[1][1], "Ζῆτα ἦτα θῆτα κατηγορία ἰῶτα κάππα λάμβδα μῦ ξῖ ὄμικρον πῖ- ῥῶ.")   # a word broken at an lb, a break="no" lb or a line end of the file joins; a hyphen before a space stays
        self.assertEqual(b[1][2], "1")


BIG_CHAPTER = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9006.tlg001.test-grc1" xml:lang="grc">
 <div type="textpart" subtype="chapter" n="1">%s</div>
 <div type="textpart" subtype="chapter" n="2"><p>Ὠμέγα.</p></div>
</div>''' % "".join(f"<p>{'ἄλφα ' * 500}</p>" for _ in range(30)))


class TestUnitSizing(unittest.TestCase):
    def test_oversize_division_is_cut_by_size_and_small_ones_grouped(self):
        units, *_ = fetch({"tlg9006.tlg001.test-grc1.xml": BIG_CHAPTER}, "urn:cts:greekLit:tlg9006.tlg001")
        gw = [sum(len(sources.GREEK_WORD.findall(b[1])) for b in u["blocks"]) for u in units]
        self.assertTrue(all(w <= 12000 for w in gw), gw)
        self.assertGreaterEqual(len(units), 2)
        self.assertEqual(units[-1]["blocks"][-1][2], "2")                   # the tiny chapter joined the last unit

    def test_save_tolerates_three_element_blocks(self):
        work = tempfile.mkdtemp()
        sources.save(work, [{"source": "s", "title": None, "blocks": [["p", "ἄλφα βῆτα", "1.1"], ["h", "x", "1.2"]]}])
        self.assertEqual(json.load(open(f"{work}/src/units.json"))[0]["blocks"][0][2], "1.1")


TAGGED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="chapter" n="1">
<docAuthor xml:lang="lat"><persName xml:lang="lat" key="tlg-0138"><foreign xml:lang="lat">Anonymi Epigrammatici</foreign></persName></docAuthor>
<p>Ἄλφα βῆτα <foreign xml:lang="la">consul designatus</foreign> γάμμα cod. δέλτα</p>
<head xml:lang="eng">Book One</head>
<p>ἔψιλον ζῆτα</p>
</div></div>''')


LABELLED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1"><p rend="indent"><label xml:lang="lat">1. (1 Schw. fr. 1).</label> Ἐπικτήτου. Ὁ λόγος μένει.</p></div>
<div type="textpart" subtype="section" n="2"><p><label>2. (2).</label> Ψυχὴ χαίρουσα μέτρῳ.</p></div>
<div type="textpart" subtype="section" n="3"><p><label>Ἐπικτήτου·</label> Εἰ βούλει μανθάνειν.</p></div>
</div>''')


class TestNumberingLabels(unittest.TestCase):
    """Epictetus, *Gnomologium* from Stobaeus (tlg0557.tlg005): every saying opens with the editor's
    number and Schweighäuser's concordance as a `label` inside the paragraph, 6.7% digit runs. A label
    inside a paragraph without a word of the text's language is the editor's numbering and is dropped;
    the citation carries the number. A label with Greek (an attribution) stays."""

    def test_numbering_labels_dropped_greek_labels_kept(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": LABELLED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "Ἐπικτήτου. Ὁ λόγος μένει.", "1"], ["p", "Ψυχὴ χαίρουσα μέτρῳ.", "2"], ["p", "Ἐπικτήτου· Εἰ βούλει μανθάνειν.", "3"]])


class TestTaggedForeignWords(unittest.TestCase):
    """Greek Anthology (tlg7000): Perseus writes a Latin ascription above every epigram as docAuthor,
    persName and foreign, all tagged `xml:lang="lat"`. A block counts the words the encoder tagged as
    another language as a fourth element, once at the outermost tagged element; untagged Latin (an
    apparatus leaking into the text) is not counted, so the queue's Latin-share check still sees it."""

    def test_tagged_words_are_counted_once_and_untagged_ones_not(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": TAGGED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "Anonymi Epigrammatici", "1", 2], ["p", "Ἄλφα βῆτα consul designatus γάμμα cod. δέλτα", "1", 2],
                          ["p", "ἔψιλον ζῆτα", "1"]])                     # an editor's heading without Greek is dropped as before


if __name__ == "__main__":
    unittest.main()


PAGED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="fragment" n="9">
<head>9. Τρόπου τινὸς σημεῖα.</head>
<p>Προσλαμβανόμενος ω (p. 56) καὶ ἡμίμυ (p.57) ἀριστερόν (S. 12) φῖ (col. 3a) δίγαμμον (p. 58-59) ταῦ</p>
<p>10. ἔδοξε βέλτιον εἶναι (β 318 — 20) τί δηλοῖ (ω 299. 300)· ἢ ναύτηϲ (Il. 2, 3) (Gen. 1, 2) ἔφη (fr. 95 D.) καὶ (ὁρᾶτε β΄) (Ἀθ. 3) τέλος (2).</p>
<p>Εἴπερ τι [p. 169 Fr.] ἄλλο [ p. 1 71 | διὰ τούτων |p. 173] καὶ [τὸ 3] οὐκ […] ἐκ τῶν σημείων.</p>
<p>2ἘΠΙ τὴν ὁδὸν 3 βαδίζοντές τινες, φιλονε3ικοῦσιν· ἡ γὰρ 1
   πλάνη, ἔτη 120 καὶ 3.</p>
<p>Reliqua desunt.</p>
<p>Toni Alypi. diat. chrom. Lydius p. 368 p. 384 Aeolius „ 372 „ 387</p>
<p>Ἦλθεν ὁ ἀνήρ 1) καὶ εἶπεν.2) ἔφη 3). μένει (ὁρᾶτε 2) ἔτι.</p>
<p>4) Τότε δὲ ἔφη.</p>
<head>XI 12 fr. 3 A</head>
<head>7. ΞENIAΣ.</head>
<head>B.</head>
<p>[…]</p>
<p>(p. 60)</p>
</div></div>''')


class TestEditorsReferencesNumbersAndParagraphs(unittest.TestCase):
    """Editorial matter printed as text, found by the queue's digit check. Alypius, *Isagoge musica*
    (tlg2135): the reference edition's page numbers in parentheses ("(p. 45)"), then the editor's Latin
    "Reliqua desunt." and a table of page numbers. Porphyry's *Homeric questions* (tlg2034.tlg015): the
    Homeric references ("(β 318 — 20)", "(ω 299. 300)"); Christian authors: scripture ("(Gen. 1, 2)");
    Pseudo-Polemon (tlg2233): Foerster's page numbers in square brackets, an OCR turning either bracket
    into "|" ("[p. 169 Fr.]", "[ p. 1 71 |", "|p. 173]"); 34,600 such parentheses in 324 files. Irenaeus
    (tlg1447, Harvey 1857): the footnote marks printed against or between the words ("2ἘΠΙ", "πανούργως 1
    συγκεκροτημένης"), the shape also of line numbers every fifth line and of verse numbers, and of an
    OCR's digit inside a word ("φιλονε3ικοῦσιν"); 4,900 in 374 files. A number of one or two digits against
    or between Greek words goes; a longer number, or one not between Greek words, stays. The same mark set
    with a closing parenthesis after a Greek word or its punctuation, or opening a block ("… ἀνήρ 1) καὶ",
    "εἶπεν.2) ἔφη", "ἔφη 3).", "4) Τότε"): the footnote reference of a 19th-century edition whose notes open
    with the same numbers (the 1871 Zonaras *Argumenta*, 284 marks; 588 in 56 Greek files of the three
    clones) goes; a number closing a parenthesis opened in the block ("(ὁρᾶτε 2)") stays. A heading that is the
    editor's label although the homoglyph rule left a Greek letter in it, a fragment's or a Roman numeral's
    ("XI 12 fr. 3 A", a Herculaneum papyrus edition's fragment headings, 25 in the Philodemus *De musica*
    file; 167 in 61 Greek files), goes like a Latin heading: no Greek word of two letters, no word mixing the
    scripts, a digit or a Latin word. A title in OCR's mixed capitals ("7. ΞENIAΣ.") and a single Greek
    letter, a book's number ("B." made "Β."), stay. Hanno, the *Stadiasmus*, the *Anametresis* (tlg0064, tlg0077,
    ggm0001): every paragraph opens with its own number, "2. Ὡς δʼ…" cited 2. Rules: a parenthesis with
    a digit and no Greek word of two letters is the editor's reference and goes (no ancient author
    writes Arabic digits; a Greek word inside keeps it); a block's leading "N." equal to the last
    component of its citation is the editor's number and goes (a different number stays); a cited
    paragraph without a Greek word whose Latin-script words nobody tagged as another language is
    dropped (a tagged ascription stays, TestTaggedForeignWords); a paragraph of marks alone stays."""

    def test_references_numbers_and_latin_paragraphs(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": PAGED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["h", "Τρόπου τινὸς σημεῖα.", "9"],
                          ["p", "Προσλαμβανόμενος ω καὶ ἡμίμυ ἀριστερόν φῖ δίγαμμον ταῦ", "9"],
                          ["p", "10. ἔδοξε βέλτιον εἶναι τί δηλοῖ· ἢ ναύτηϲ ἔφη καὶ (ὁρᾶτε β΄) (Ἀθ. 3) τέλος.", "9"],
                          ["p", "Εἴπερ τι ἄλλο διὰ τούτων καὶ [τὸ 3] οὐκ […] ἐκ τῶν σημείων.", "9"],
                          ["p", "ἘΠΙ τὴν ὁδὸν βαδίζοντές τινες, φιλονεικοῦσιν· ἡ γὰρ πλάνη, ἔτη 120 καὶ 3.", "9"],
                          ["p", "Ἦλθεν ὁ ἀνήρ καὶ εἶπεν. ἔφη. μένει (ὁρᾶτε 2) ἔτι.", "9"],
                          ["p", "Τότε δὲ ἔφη.", "9"],
                          ["h", "7. ΞENIAΣ.", "9"],
                          ["h", "Β.", "9"],
                          ["p", "[…]", "9"]])


FOOTED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="76">
<p>ἐπεὶ γάρ δέδοται τὸ ΑΒΓ σχῆμα τῷ μεγέθει, δο-
<lb n="25"/> θεῖσα ἄρα ἐστὶ καὶ ἡ ΑΒ πλευρά. ἔστι δὲ καὶ
<note type="footnote">2. ἔχοντα] ἐχέτωσαν b. αἱ] om. b.</note>
ΔΕ] ΒΕ b. 5. ῆν ἡ] τήν b. 8. Post σχῆμα add. ἔστω b. 22. Ante ἡ ΑΔ
add. ἦκται b. ΑΒΔ] τῶν ΑΔ ΑΔΒ b.

<pb n="148"/>
ἡ ΒΓ δοθεῖσα· καὶ λοιπὴ ἄρα ἡ ΓΑ ἐστι δοθεῖσα.</p>
<p>τὸ δὲ σημεῖον <note type="footnote">3. ἔσται] add. m. 2 Vat.</note> ], τοῦ ὑμένος τὸ σημεῖον δῆλον <pb n="149"/> ἔσται.</p>
<p>ὁ δὲ <note type="footnote">7. τό] τῷ a.</note> [ἃ] εἶδες Φιλίππου, <pb n="150"/> ταῦτα λέγει.</p>
<p>καὶ ταῦτα <note type="footnote">1. καί] om. a.</note> μὲν om. L δὴ λέγει.</p>
</div></div>''')


LEAKED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="3">
<p>ὁ δὲ κυβερνήτης ἔφη τοῖς ναύταις ὅτι δεῖ πλεῖν, 20
<lb n="21"/> καὶ οἱ ναῦται ἐπείθοντο αὐτῷ πάντες.
1. ναύταις Α. ναύτῃσι Edd. 3. πλεῖν] πλέειν Β. Statim καὶ om. Α. 5. ἐπείθοντο
<lb/> Α.Β. ἐπείθον Edd. 7. πάντες assumptum ex Β.
<pb n="12"/>
τῇ δὲ ὑστεραίᾳ ἀνήγοντο ἐκ τοῦ λιμένος.</p>
<p>ἡ ναῦς ἔπλει πρὸς τὴν νῆσον. 15 ἔνθα κατέμειναν τρεῖς ἡμέρας καὶ ἀνεπαύοντο ἐν τῷ λιμένι τῆς νήσου.
2 ἔπλει Β 4 νῆσον] νήσους Α 6 κατέμειναν om. Β 8 ἡμέρας Edd. 9 λιμένι] λιμένα codd.</p>
<p>ὁ ἄνεμος ἐπέπνει μέγας, 10 καὶ πάντες ἐφοβοῦντο τὸν χειμῶνα.</p>
<p>ὁ δὲ κυβερνήτης εἶπε 5. τὸ πλοῖον σῶσαι δεῖ, ὡς ἔφη καὶ ὁ ποιητής, ἡ μάλιστα] ἡ Β.</p>
<p>12. ἀφραδής] ἀσύνετος, ἢ ἄφρων. V. νόστος] ἡ εἰς οἶκον ἐπάνοδος. L. καμάτου] πόνου. V.
14. ἄλγεα] λύπας. Q. ἐνίσπες] εἶπον. V.</p>
</div></div>''')


class TestApparatusLeftAsText(unittest.TestCase):
    """The page's critical apparatus the encoder left as text of the paragraph: the footnote runs on
    after the page's last line, through the line breaks, to the page break or the end of the paragraph
    (Pusey's Cyril, with periods after the line numbers; the CAG commentaries without them). On each
    page of the block the apparatus begins at the first editor's line number from which the rest of the
    page has the apparatus shape (three or more marks, the first within eight Greek words, no more than
    ten Greek words per mark) and the rest of the page goes. A fifth-line number between the author's
    words with the text going on after it is not such a start; a page without three apparatus abbreviations
    is never cut, so a scholion, with the lemma brackets, line numbers and sigla of an apparatus, stays."""

    def test_apparatus_run_to_the_page_break_or_paragraph_end_goes(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": LEAKED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "ὁ δὲ κυβερνήτης ἔφη τοῖς ναύταις ὅτι δεῖ πλεῖν, καὶ οἱ ναῦται ἐπείθοντο αὐτῷ πάντες. τῇ δὲ ὑστεραίᾳ ἀνήγοντο ἐκ τοῦ λιμένος.", "3"],
                          ["p", "ἡ ναῦς ἔπλει πρὸς τὴν νῆσον. ἔνθα κατέμειναν τρεῖς ἡμέρας καὶ ἀνεπαύοντο ἐν τῷ λιμένι τῆς νήσου.", "3"],
                          ["p", "ὁ ἄνεμος ἐπέπνει μέγας, καὶ πάντες ἐφοβοῦντο τὸν χειμῶνα.", "3"],
                          ["p", "ὁ δὲ κυβερνήτης εἶπε 5. τὸ πλοῖον σῶσαι δεῖ, ὡς ἔφη καὶ ὁ ποιητής, ἡ μάλιστα] ἡ Β.", "3"],
                          ["p", "12. ἀφραδής] ἀσύνετος, ἢ ἄφρων. νόστος] ἡ εἰς οἶκον ἐπάνοδος. καμάτου] πόνου. 14. ἄλγεα] λύπας. ἐνίσπες] εἶπον.", "3"]])   # the scholion is not cut as apparatus; its sigla go as attributions


class TestFootnoteClosedEarly(unittest.TestCase):
    """Euclid, *Data* (tlg1799.tlg007, Heiberg): the encoder closed a footnote after its first line, and
    the rest of the apparatus runs as paragraph text to the page break ("ΔΕ] ΒΕ b. 5. … ΑΒΔ] τῶν ΑΔ ΑΔΒ
    b." before <pb n="148"/>); 13 such tails in 12 files, found by the queue's sigla check. Rule: the
    tail of a note whose next sibling is the page break and which has the apparatus shape (a lemma
    bracket after a Greek word, or an apparatus abbreviation) is the footnote's and goes. A tail of the
    author's words stays: a stray "]" with no Greek word before it (Hippocrates), a bracket that closes
    a "[" (a restoration), or the apparatus shape with no page break after it (one stray "om. L" between
    the words is not a leak of the page's apparatus; it goes as an attribution, by that rule)."""

    def test_apparatus_tail_before_page_break_goes(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": FOOTED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "ἐπεὶ γάρ δέδοται τὸ ΑΒΓ σχῆμα τῷ μεγέθει, δοθεῖσα ἄρα ἐστὶ καὶ ἡ ΑΒ πλευρά. ἔστι δὲ καὶ ἡ ΒΓ δοθεῖσα· καὶ λοιπὴ ἄρα ἡ ΓΑ ἐστι δοθεῖσα.", "76"],
                          ["p", "τὸ δὲ σημεῖον ], τοῦ ὑμένος τὸ σημεῖον δῆλον ἔσται.", "76"],
                          ["p", "ὁ δὲ [ἃ] εἶδες Φιλίππου, ταῦτα λέγει.", "76"],
                          ["p", "καὶ ταῦτα μὲν δὴ λέγει.", "76"]])


TOC = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="toc">
<head>Πίναξ.</head>
<lg>
<l>1. Περὶ τοῦ πῶς δεῖ πλεῖν.</l>
<l>2. Περὶ τῆς τῶν ναυτῶν εὐνοίας.</l>
<l>3. Περὶ τῆς τῶν ἀνέμων γνώσεως.</l>
<l>4. Περὶ τοῦ πῶς ἄν τις λιμένα εὕροι.</l>
</lg>
</div>
<div type="textpart" subtype="section" n="1">
<head>1. Περὶ τοῦ πῶς δεῖ πλεῖν.</head>
<p>Τὸν κυβερνήτην δεῖ εἶναι νήφοντα.</p>
<p>7. Ὁ δὲ ναύκληρος ἔφη.</p>
<p>8. Ὁ δὲ ἔμπορος ἔφη.</p>
<p>12. Ὁ δὲ ἁλιεὺς ἔφη.</p>
</div></div>''')


class TestEditorsNumberedList(unittest.TestCase):
    """Polyaenus, *Excerpta* (tlg0616.tlg002, Melber 1887): the table of contents, 58 chapter titles as
    lines each opening with the editor's Arabic number, cited "toc", so the number never equals the
    citation; found by the queue's digit check (2.5% digit runs in the unit). 3,569 runs of three or
    more consecutive blocks opening with consecutive numbers in 179 files, all an editor's numbering
    (tables of contents, lists of chapter headings, paragraph numbers). Rule: in such a run the numbers
    go and the lines stay; a run of two, or a single number not equal to the citation, stays."""

    def test_consecutive_numbers_over_three_blocks_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": TOC}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["h", "Πίναξ.", "toc"],
                          ["v", "Περὶ τοῦ πῶς δεῖ πλεῖν.", "toc"],
                          ["v", "Περὶ τῆς τῶν ναυτῶν εὐνοίας.", "toc"],
                          ["v", "Περὶ τῆς τῶν ἀνέμων γνώσεως.", "toc"],
                          ["v", "Περὶ τοῦ πῶς ἄν τις λιμένα εὕροι.", "toc"],
                          ["h", "Περὶ τοῦ πῶς δεῖ πλεῖν.", "1"],
                          ["p", "Τὸν κυβερνήτην δεῖ εἶναι νήφοντα.", "1"],
                          ["p", "7. Ὁ δὲ ναύκληρος ἔφη.", "1"],
                          ["p", "8. Ὁ δὲ ἔμπορος ἔφη.", "1"],
                          ["p", "12. Ὁ δὲ ἁλιεὺς ἔφη.", "1"]])


KEYED_BODY = '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1"%s>
<p>13. λέξις] ἑρμηνεία τῆς λέξεως.</p>
</div>
<div type="textpart" subtype="section" n="2"%s>
<p>14. *ἄλλη λέξις] ὅτι περισσὸς ὁ σύνδεσμος.</p>
</div>
<div type="textpart" subtype="section" n="3"%s>
<p>15. τρίτη λέξις] οὕτως Ἀρίσταρχος.</p>
</div>
<div type="textpart" subtype="section" n="4"%s>
<p>16, 17. δύο στίχοι] ἀθετοῦνται. 18. ἄλλο σχόλιον. 19. καὶ ἄλλο.</p>
</div>
<div type="textpart" subtype="section" n="5"%s>
<p>5. ἄνευ ἀριθμοῦ στίχου.</p>
</div></div>'''
KEYED = TEI_OPEN % (pat("div"), KEYED_BODY % tuple(f' corresp="urn:cts:greekLit:tlg0012.tlg001:{r}"' for r in ("1.13", "1.14", "1.15", "1.16-1.19", "1.20")))
UNKEYED = TEI_OPEN % (pat("div"), KEYED_BODY % (("",) * 5))


class TestCommentaryAddresses(unittest.TestCase):
    """Dindorf's Iliad scholia (tlg5026.tlg001), found by the preflight's digit check (2–3% digit runs per
    unit): each section is keyed to the commented line by `corresp` and opens with that line's number
    ("174. πάῤ ἔμοιγε] …", "4, 5. ὅτι …"), the address the reader needs beside the English. The
    paragraph-number and numbered-list rules had stripped 7,100 of the 24,683 addresses (three scholia on
    consecutive lines look like an editor's list; a section number equal to the line number looks like a
    paragraph's own number). Rule: a block of a division keyed by `corresp` that opens with one of the
    commented numbers keeps it, and the numbering inside such a block is not an editor's sentence count;
    28 editions key their sections, three open them with the number (the Iliad and Euripides scholia, the
    paraphrases of Dionysius Periegetes). The queue's digit check does not count such addresses."""

    def test_addresses_of_commented_lines_stay(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": KEYED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "13. λέξις] ἑρμηνεία τῆς λέξεως.", "1"],
                          ["p", "14. *ἄλλη λέξις] ὅτι περισσὸς ὁ σύνδεσμος.", "2"],
                          ["p", "15. τρίτη λέξις] οὕτως Ἀρίσταρχος.", "3"],
                          ["p", "16, 17. δύο στίχοι] ἀθετοῦνται. 18. ἄλλο σχόλιον. 19. καὶ ἄλλο.", "4"],
                          ["p", "ἄνευ ἀριθμοῦ στίχου.", "5"]])       # not a commented number: the paragraph-number rule applies as usual

    def test_without_corresp_the_numbering_rules_apply(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": UNKEYED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b[1] for u in units for b in u["blocks"]],
                         ["λέξις] ἑρμηνεία τῆς λέξεως.", "*ἄλλη λέξις] ὅτι περισσὸς ὁ σύνδεσμος.", "τρίτη λέξις] οὕτως Ἀρίσταρχος.",
                          "16, 17. δύο στίχοι] ἀθετοῦνται. 18. ἄλλο σχόλιον. 19. καὶ ἄλλο.", "ἄνευ ἀριθμοῦ στίχου."])


BRACED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="3">
<p>ὃϲ πολλὰ ἔπλει {α 1 seq.}, ἔθηκε {Α 2} καὶ {Α 271{ τέλος {Pindari frgm. 167 Bergk4 186 Schr.} ὤψεον (fr. Ahrens) θύραιϲ (Menandri fr. CCXCIII Meineke) εἶπεν (ibid.) ὅρα {α} καὶ {β} (sic) λέγει (ὁρᾶτε β΄). ἔφη (λόγοις cod.) ἦλθε (leg. ἔλεγεν) μένειν [μένων del. Nomen] ἤδη.</p>
<p>ἐλθεῖν ἄτερ Fέθεν· Αἰολεῖϲ ϲὺν τῷ F· δοκεῖ Fοι οὗτοϲ, εἰϲ τὸ Fῦ, ψαλμὸϲ ΡΙFʹ καὶ Fʹ.</p>
</div></div>''')


class TestBracesLatinParenthesesAndDigamma(unittest.TestCase):
    """Apollonius Dyscolus, found by the queue's digit and single-capital checks. *De constructione*
    (tlg0082.tlg004, Uhlig 1910): the editor's references in curly braces ("{Α 2}", "{α 1 seq.}",
    "{Pindari frgm. 167 Bergk4 186 Schr.}", an OCR's "{Α 271{"; 400 in the file), the shape of the
    parentheses rule; a Greek letter in braces ("{α}") stays. *De pronominibus* (tlg0082.tlg001,
    Schneider 1878): the editor's references in parentheses without a digit ("(fr. Ahrens)", "(Menandri
    fr. CCXCIII Meineke)"), the shape also of "(ibid.)", "(IV)", "(sub finem)", "(sic)" in 223 files: in a
    Greek edition a parenthesis with a Latin word of two letters and no Greek word of two letters is the
    editor's; "(ὁρᾶτε β΄)" stays. A parenthesis or bracket holding an apparatus abbreviation is the editor's
    variant reading whatever Greek it holds ("(… cod.)", "(leg. …)", "[… del. Nomen]"; the shape of 119 in 27
    files, found by the queue's apparatus check on a testimonia collection). The digamma set as Latin F ("Fέθεν", "τὸ Fῦ"; Swete's psalm number
    "ΡΙFʹ", the numeral six) becomes the Greek letter, small before a small letter, capital otherwise;
    a lone F between Greek words ("τῷ F·", the letter named, or a manuscript siglum) stays."""

    def test_braces_latin_parentheses_and_digamma(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": BRACED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "ὃϲ πολλὰ ἔπλει, ἔθηκε καὶ τέλος ὤψεον θύραιϲ εἶπεν ὅρα {α} καὶ {β} λέγει (ὁρᾶτε β΄). ἔφη ἦλθε μένειν ἤδη.", "3"],
                          ["p", "ἐλθεῖν ἄτερ ϝέθεν· Αἰολεῖϲ ϲὺν τῷ F· δοκεῖ ϝοι οὗτοϲ, εἰϲ τὸ ϝῦ, ψαλμὸϲ ΡΙϜʹ καὶ Ϝʹ.", "3"]])


RECEIPT = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="chapter" n="1">
<p>♃ κηροῦ δραχ. β΄ S". ἐλαίου ξεστ. α΄ (S''). μάννης ξε. S΄. ὀβολοὺς γ΄ S" καὶ χαλκοῦ&#xFEFF; δραχ. α΄&#x200B; λεῖα ποιήσας χρῶ.</p>
<p>ὁμοῦ Μ φλδ L΄ ξδ΄ καὶ τὸ ἀπὸ ΕΓ L΄ δ΄. ἡ κοτύλη S. ἔχει· σίγμα S παραπλήσιος, ὡς&#x2060;περ A΄ γράφει.</p>
</div></div>''')


class TestHalfSignAndFormatCharacters(unittest.TestCase):
    """Galen's pharmacological works (tlg0057.tlg076-078, Kühn 1827), quarantined by the queue's
    single-capital check: the half sign set as the Latin letter S with a double prime after a measure
    ("λίτρας S\".", "γο α΄ (S'')", "ξε. S΄"; 476 in 5 First1K files) is the fraction ½, and so is the
    astronomers' half set as L with a keraia among unit fractions ("L΄ δ΄ ξδ΄", Theon). A bare "S." or "S"
    beside Greek words stays (a siglum as often as a half), and so does another letter with a prime
    ("A΄", a siglum). The byte-order marks, zero-width spaces and word joiners Kühn's files carry between
    the words (2,063 U+FEFF in 92 files) are not text."""

    def test_half_sign_is_the_fraction_and_format_characters_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": RECEIPT}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "♃ κηροῦ δραχ. β΄ ½. ἐλαίου ξεστ. α΄ (½). μάννης ξε. ½. ὀβολοὺς γ΄ ½ καὶ χαλκοῦ δραχ. α΄ λεῖα ποιήσας χρῶ.", "1"],
                          ["p", "ὁμοῦ Μ φλδ ½ ξδ΄ καὶ τὸ ἀπὸ ΕΓ ½ δ΄. ἡ κοτύλη S. ἔχει· σίγμα S παραπλήσιος, ὡςπερ Α΄ γράφει.", "1"]])


ANGLED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="chapter" n="1">
<p>ἔστω κύκλος ὁ ΑΒΓ∠Ε περὶ κέντρον τὸ ∠, καὶ ἡ ∠ Ζ εὐθεῖα πρὸς τὴν Β∠· οἱ δὲ ἀριθμοὶ οἱ Β Γ ∠ Ε. ∠ημοσθένης δὲ U+2220ιὰ τοῦτο ἔφη.</p>
<p>μοίρας κϚ ∠΄ γ΄ καὶ στάδια υ∠΄· γίγνεται η∠. ἑξηκοστὰ νγ ∠, μοίραις ξ ∠ δ΄, μίλια φν γ ∠ Γίνεται ὁ πᾶς περίπλους.</p>
</div></div>''')


class TestAngleSign(unittest.TestCase):
    """Heiberg's Ptolemy, Hero, Euclid, Autolycus and Theon in First1K (42 files, 9,003 times): the angle
    sign ∠, also left as the text "U+2220", is the half sign when a prime follows or a Greek numeral in small
    letters precedes ("κϚ ∠΄", "υ∠΄", "η∠.", "νγ ∠,", "ξ ∠ δ΄"; the prime goes with it), and the capital
    delta otherwise: a point of the figure ("ΑΒΓ∠Ε", "τὸ ∠", "ἡ ∠ Ζ"), a numeral in capitals ("Β Γ ∠ Ε"),
    the first letter of a word ("∠ημοσθένης"). A capitalised word after a lone ∠ is not a point label."""

    def test_angle_sign_is_half_or_delta_by_shape(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": ANGLED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "ἔστω κύκλος ὁ ΑΒΓΔΕ περὶ κέντρον τὸ Δ, καὶ ἡ Δ Ζ εὐθεῖα πρὸς τὴν ΒΔ· οἱ δὲ ἀριθμοὶ οἱ Β Γ Δ Ε. Δημοσθένης δὲ Διὰ τοῦτο ἔφη.", "1"],
                          ["p", "μοίρας κϚ ½ γ΄ καὶ στάδια υ½· γίγνεται η½. ἑξηκοστὰ νγ ½, μοίραις ξ ½ δ΄, μίλια φν γ ½ Γίνεται ὁ πᾶς περίπλους.", "1"]])


TOKENISED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:pta:pta9001.pta001.pta-grc1" xml:lang="grc">
<div type="textpart" subtype="chapter" n="1">
<p><w>Ἀβραὰμ</w> <w>ἐγέννησεν</w> <w>τὸν</w> <w>Ἰσαάκ</w> <pc>,</pc> <w>Ἰσαὰκ</w> <w>δὲ</w> <w>τὸν</w> <w>Ἰακώβ</w> <pc>.</pc>
<pc>(</pc><w>οὕτως</w> <pc>“</pc><w>γέγραπται</w><pc>”</pc> <w>γάρ</w><pc>)</pc> <w>ἀμήν</w><pc>·</pc></p>
</div></div>''')


class TestTokenisedEdition(unittest.TestCase):
    """A tokenised edition (the Patristic Text Archive: 28 Greek files with `w` and `pc` tokens, 19,644
    `pc`; Perseus and First1K have 4) must read as untokenised text: a closing punctuation token attaches
    to the word before it, an opening one to the word after, so the queue's checks, the chunker and the
    models see words and sentences, not tokens. The namespace `pta` takes its language from the edition's
    own `xml:lang`."""

    def test_punctuation_tokens_attach_to_their_words(self):
        units, work, _, _ = fetch({"pta9001.pta001.pta-grc1.xml": TOKENISED}, "urn:cts:pta:pta9001.pta001.pta-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "Ἀβραὰμ ἐγέννησεν τὸν Ἰσαάκ, Ἰσαὰκ δὲ τὸν Ἰακώβ. (οὕτως “γέγραπται” γάρ) ἀμήν·", "1"]])
        self.assertEqual((work["source_lang"], work["source_lang_name"]), ("grc", "Greek"))


BEKKER = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="chapter" n="1">
<p>p. 338a20 Περὶ μὲν οὖν τῶν πρώτων ὁ λόγος.</p>
<p>τοῦτο πρόκειται ζητῆσαι. p. 339 b 16 Ἡμῖν μὲν οὖν εἴρηται· ἱστορεῖ δὲ Meteor. p.373b4 Θάσιόν τινα, ὡς p. 15 a 13 sqq. λέγει, καὶ 273b 5. ὁμοειδὲς, καὶ Strabo 9 p. 443 ὅτι τὸ ὄρος, Etymol. m. p. 206, 6 ὅτι ποταμός, Phaedr. p. 264 d ἔφη.</p>
<p>ἔτη 338 καὶ 20 ἄνδρες καὶ ἡ 5 a ὁδός καὶ ἡ β 3 ἐπιστολή.</p>
</div></div>''')


class TestEditorsPageReferences(unittest.TestCase):
    """Olympiodorus *In Meteora* (tlg4019.tlg003, Stüve 1900), found by the queue's digit check: each lemma
    opens with the Bekker reference of Aristotle's passage printed as text ("p. 338a20 Περὶ …", 790 in
    the file; 6,459 in 38 files, nearly all commentaries on Aristotle), also spaced ("p. 339 b 16"), bare
    ("273b 5."), with "sqq.", a Stephanus page ("p. 264 d"), a page alone ("p. 443") and a page and line
    ("p. 206, 6"). In a Greek edition all of these are the editor's and go. A plain number ("ἔτη 338",
    "5 a ὁδός") stays; a one- or two-digit number between Greek words ("20 ἄνδρες", "β 3 ἐπιστολή") goes to
    the footnote-mark rule as before; the lemma line's own period after a bare reference ("273b 5.") stays."""

    def test_bekker_stephanus_and_page_references_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": BEKKER}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "Περὶ μὲν οὖν τῶν πρώτων ὁ λόγος.", "1"],
                          ["p", "τοῦτο πρόκειται ζητῆσαι. Ἡμῖν μὲν οὖν εἴρηται· ἱστορεῖ δὲ Meteor. Θάσιόν τινα, ὡς λέγει, καὶ . ὁμοειδὲς, καὶ Strabo 9 ὅτι τὸ ὄρος, Etymol. m. ὅτι ποταμός, Phaedr. ἔφη.", "1"],
                          ["p", "ἔτη 338 καὶ ἄνδρες καὶ ἡ 5 a ὁδός καὶ ἡ β ἐπιστολή.", "1"]])


COAN = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="chapter" n="5">
<head>ΠΡΟΓΝΩΣΙΕΣ.</head>
<p>Ι. 1. Οἱ ἐκ κόπου πυρέσσοντες, ἀναπαυσάμενοι ὑγιαίνουσιν. 2. Αἱ μετὰ ὕπνου κεφαλαλγίαι κοῦφαι. 3. Δίψα μετὰ ῥίγεος, χαλεπόν· 4. Ἐκ πόνου ὕπνος ἄλογος.</p>
<p>29. Οἱ πυκνὰ βήσσοντες ἐπίπονον. 30. Βὴξ ἐν συνεχεῖ κάκιον.</p>
<p>1. Ἡ πρώτη. 3. Ἡ τρίτη. 7. Ἡ ἑβδόμη. 8. Ἡ ὀγδόη.</p>
<p>1. προσλαμβανόμενος α. 2. μέση β. 3. ὑπάτη γ.</p>
</div></div>''')


class TestEditorsNumberingInsideABlock(unittest.TestCase):
    """Hippocrates, *Coa praesagia* (tlg0627.tlg017, Littré 1846), found by the queue's digit check (4–7%
    digit runs in every unit): Littré's continuous numbering of the 640 prenotions printed inside the 35
    chapter paragraphs, cited by chapter, so the number never equals the citation ("1. Οἱ … 2. Αἱ … 3.
    Τὸ …"; 622 numbers in the file, 651 in 4 files of the two repositories). Rule: three or more
    consecutive numbers, each with a period at the block's start or after a sentence end and before a
    Greek capital, go and the sentences stay; the chapter's own numeral ("Ι.") stays. A run of two
    ("29. … 30."), numbers out of sequence ("1. 3. 7. 8.": a run of 7, 8 is only two) and numbers before a
    small letter (a table's rows) stay."""

    def test_consecutive_sentence_numbers_in_a_block_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": COAN}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["h", "ΠΡΟΓΝΩΣΙΕΣ.", "5"],
                          ["p", "Ι. Οἱ ἐκ κόπου πυρέσσοντες, ἀναπαυσάμενοι ὑγιαίνουσιν. Αἱ μετὰ ὕπνου κεφαλαλγίαι κοῦφαι. Δίψα μετὰ ῥίγεος, χαλεπόν· Ἐκ πόνου ὕπνος ἄλογος.", "5"],
                          ["p", "29. Οἱ πυκνὰ βήσσοντες ἐπίπονον. 30. Βὴξ ἐν συνεχεῖ κάκιον.", "5"],
                          ["p", "1. Ἡ πρώτη. 3. Ἡ τρίτη. 7. Ἡ ἑβδόμη. 8. Ἡ ὀγδόη.", "5"],
                          ["p", "1. προσλαμβανόμενος α. 2. μέση β. 3. ὑπάτη γ.", "5"]])


INDEXED = TEI_OPEN % (pat("div", "div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="book" n="1"><head>ΠΑΡΑΦΡΑΣΙΣ ΠΡΩΤΗ.</head>
<div type="textpart" subtype="chapter" n="1"><p>Πᾶσα τέχνη ἐκ μαθήσεως γίνεται καὶ πᾶσα μάθησις ἐκ γνώσεως.</p></div></div>
<div type="textpart" subtype="book" n="2"><head>LIBER SECUNDUS</head>
<div type="textpart" subtype="chapter" n="1"><p>Τὰ ζητούμενα τέτταρα τὸν ἀριθμόν ἐστιν.</p></div></div>
<div type="textpart" subtype="book" n="index_verb"><head>I INDEX VERBORUM</head>
<div type="textpart" subtype="chapter" n="1"><p>βλέπειν dist. ὁρᾶν 7,26 sq. ἁπλῶς opp. πρός τι ibid. 28 sq.</p></div></div>
<div type="textpart" subtype="book" n="3"><head>II INDEX NOMINUM</head>
<div type="textpart" subtype="chapter" n="1"><p>Σόλων ex Arist. exempl. 28,7</p></div></div>
<div type="textpart" subtype="book" n="4"><head>III LOCI PLATONICI ET ARISTOTELICI</head><p>Plat. Phileb. c. 14 p. 27 D 64,19 Meno c. 14 p. 80 D 4,18 Timaeus c. 24</p></div>
<div type="textpart" subtype="book" n="5"><head>CONSPECTUS LIBRORUM</head><p>PARISINUS 1234, chartac. saec. XV: τοῦ δεῖνος ἐξήγησις. consentit cum Z, ex quo descriptum esse suspicor.</p></div>
<div type="textpart" subtype="sigla" n="6"><p>ABBREV = αἴτιος, αἰτία cet. ABBREV = γίνεσθαι ABBREV = δύναμις cet.</p></div>
<div type="textpart" subtype="book" n="addenda"><head>ADDENDA ET CORRIGENDA</head><p>p. 2,23 not. ὑμᾶς SW] 1. CW ὑμῖν corrige.</p></div>
</div>''')


class TestEditionsBackMatter(unittest.TestCase):
    """Themistius *Analyticorum Posteriorum Paraphrasis* (tlg2001.tlg038, Wallies 1900), found by the queue's
    Latin and digit checks (8–14% Latin-script words, 28–48% digit runs in two units): the edition's index of
    words, index of names, index of passages and addenda are cited as chapters of the work (`n="index_verb"`,
    `"index_names"`, `"citations"` under "III LOCI PLATONICI ET ARISTOTELICI", `"addenda"`; 36 such divisions
    in 13 First1K files, Hayduck's "CONSPECTUS LIBRORUM" and Diels' `subtype="sigla"` among them). A division
    labelled as the edition's back matter in `n` or `subtype`, or headed without a Greek word by a heading that
    names it, goes with its subdivisions. An editor's Latin heading over a book of the work ("LIBER SECUNDUS")
    drops only the heading, as before."""

    def test_indices_addenda_sigla_and_conspectus_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": INDEXED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["h", "ΠΑΡΑΦΡΑΣΙΣ ΠΡΩΤΗ.", "1"],
                          ["p", "Πᾶσα τέχνη ἐκ μαθήσεως γίνεται καὶ πᾶσα μάθησις ἐκ γνώσεως.", "1.1"],
                          ["p", "Τὰ ζητούμενα τέτταρα τὸν ἀριθμόν ἐστιν.", "2.1"]])


LETTERED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1"><p>Ἡ δὲ τροφὴ a αὐτοῦ σύμβολον ἦν b τῆς λογικῆς τροφῆς, οὐκ ἐσθίοντος c τι τῶν πετεινῶν.</p></div>
<div type="textpart" subtype="section" n="2"><p>Οἱ δὲ ἁμαρτωλοὶ δίκην τίνουσι d, καὶ τοὺς διδασκάλους e· τοῦτο γὰρ δηλοῖ f.</p></div>
<div type="textpart" subtype="section" n="3"><p>Οὐδὲ γὰρ δεῖ φονεύειν τὸν ἄνδρα, <lb n="25"/>ἀλλὰ τοῦ δεσπότου τὴν γνώμην ἀναμένουσιν· ὁ δὲ g πόλιν Cod. h ὡς ἀκαιρία τις om. L. <pb n="106"/> δεσπότης κωλύει τοὺς δούλους.</p></div>
<div type="textpart" subtype="section" n="4"><p>Τοῦτο δὲ εἶπεν ἐν τῷ προοιμίῳ i.</p></div>
</div>''')

UNLETTERED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1"><p>Τὸ o εἰς τὸ α μεταπίπτει παρὰ ταῖς διαλέκτοις, τῷ δὲ i οὐκ ἐχρήσαντο.</p></div>
<div type="textpart" subtype="section" n="2"><p>Ἀπρόσληπτα τοῦ c κατὰ τὴν γενικήν, βαρύνεται δὲ τὸ o πάντοτε.</p></div>
</div>''')


class TestLetteredFootnotes(unittest.TestCase):
    """Cramer's catenae (tlg4102, 33 editions, 1.9 million words), found by the queue's sigla and Latin checks: the
    footnotes are keyed by letters, a to z and again, the key set in the text after the word it belongs to
    ("παρὰ b ταύτην", 3,400 such letters in 21 files), and on some pages the footnotes themselves are left in
    the paragraph before the page break, in the middle of the sentence the next page goes on with
    ("ὁ δὲ t πείραν L. u ἱμάτιον L. ¶ δεσπότης κωλύει"; 19 such pages). The page's lettered footnotes go from
    the first key whose every entry to the page's end is short and marked with an apparatus abbreviation or
    lemma bracket; the callouts go throughout an edition whose lone letters run through the alphabet (one run
    of three different consecutive letters; 25 files, all with lettered footnotes). A grammarian's lone letters
    ("τὸ o εἰς τὸ α", a lunate sigma read as "c") form no such run and stay (139 files)."""

    def test_callouts_and_page_foot_entries_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": LETTERED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b[1] for u in units for b in u["blocks"]],
                         ["Ἡ δὲ τροφὴ αὐτοῦ σύμβολον ἦν τῆς λογικῆς τροφῆς, οὐκ ἐσθίοντος τι τῶν πετεινῶν.",
                          "Οἱ δὲ ἁμαρτωλοὶ δίκην τίνουσι, καὶ τοὺς διδασκάλους· τοῦτο γὰρ δηλοῖ.",
                          "Οὐδὲ γὰρ δεῖ φονεύειν τὸν ἄνδρα, ἀλλὰ τοῦ δεσπότου τὴν γνώμην ἀναμένουσιν· ὁ δὲ δεσπότης κωλύει τοὺς δούλους.",
                          "Τοῦτο δὲ εἶπεν ἐν τῷ προοιμίῳ."])

    def test_a_grammarians_letters_stay(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": UNLETTERED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b[1] for u in units for b in u["blocks"]],
                         ["Τὸ o εἰς τὸ α μεταπίπτει παρὰ ταῖς διαλέκτοις, τῷ δὲ i οὐκ ἐχρήσαντο.",
                          "Ἀπρόσληπτα τοῦ c κατὰ τὴν γενικήν, βαρύνεται δὲ τὸ o πάντοτε."])


ATTRIBUTED_HANDS = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1"><p>352. ἔμπεδοι] ἀσφαλεῖς, βέβαιοι add. rec. 358. ἀολλέες] ὁμοῦ συνηγμένοι ad pr. add. sec. 360. θύσανοι] κροσσοί. a m. rec.</p></div>
<div type="textpart" subtype="section" n="2"><p>ἐν τῷ τυκτῷ καλουμένῳ δαπέδῳ Q. V. ἄλλως· τὸ δάπεδον τὸ ἔδαφος. V.</p></div>
<div type="textpart" subtype="section" n="3"><p>προσέταξαν, ἀπεφήναντο, ἔταξαν. Fl. 25. ἄλλοτε μέν· ἐπάγεται γὰρ τὸ νῦν δέ. Gu. Fl. 59.</p></div>
<div type="textpart" subtype="section" n="4"><p>εἰς τὸ πρὸ τούτου κτλ. Cf. etc.</p></div>
<div type="textpart" subtype="section" n="5"><p>καὶ ὀξυτάτης Ps. Pol. μαντείας τῶν συγγνωριζομένων, τὸ Α Β σχῆμα, ἡ τοῦ κόσμου ἀρχή ο ο ςʹ βο.</p></div>
<div type="textpart" subtype="section" n="6"><p>Verba διὰ τὴν αἰτίαν in marg. adscripta non glossema sunt, sed ad scholium referuntur. Q. V.</p></div>
<div type="textpart" subtype="section" n="7"><p>λάβετε: κρατήσατέ με. 56. 59. Gr. φέρετε: βαστάζετε. 34. Gr. πέμπετε: στείλατε. 6. 9. 21.</p></div>
<div type="textpart" subtype="section" n="8"><p>165. ἀΐδηλος] ὀλέθρου ἄξιος. 2. 173. σφῶϊ] ὑμεῖς οἱ δύο.</p></div>
</div>''')


class TestManuscriptAndHandAttributions(unittest.TestCase):
    """Dindorf's Iliad scholia (tlg5026.tlg001, 713,725 words), found by the queue's sigla check on one unit with
    five "add." in it: the editor's attribution of a scholion to a hand or margin stands between the glosses a
    block strings together ("add. rec.", "ad pr. add. sec.", "a m. rec."), and in the Odyssey and Euripides scholia
    the manuscript sigla close each scholion (". V.", "Q. V.", ". Gu. Fl. 59.": 3,324 and 1,082 block tails) and
    stand between two scholia of a block ("ἄφρων. V. νόστος]", "νυκτός. Fl. 25. ἔρχομαι": 3,557 in 15 files).
    Two or more apparatus or hand tokens between Greek words go, so does a single siglum with a period after a
    scholion's closing punctuation, so does a list of manuscript numbers after it ("με. 56. 59. Gr. φέρετε", 496
    lists, 491 in the Euripides scholia; not when the next word is a lemma with its bracket, whose verse the last
    number is), and a block's tail of sigla, abbreviations and numbers goes, in a block with more Greek than Latin
    words; other Latin tokens stay ("Ps. Pol."), Greek
    capitals and a table's zeros stay, and an editor's Latin paragraph is left to the paragraph rules."""

    def test_attributions_go_and_other_latin_stays(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": ATTRIBUTED_HANDS}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        got = [b[1] for u in units for b in u["blocks"]]
        self.assertEqual(got[:5],
                         ["352. ἔμπεδοι] ἀσφαλεῖς, βέβαιοι 358. ἀολλέες] ὁμοῦ συνηγμένοι 360. θύσανοι] κροσσοί.",
                          "ἐν τῷ τυκτῷ καλουμένῳ δαπέδῳ ἄλλως· τὸ δάπεδον τὸ ἔδαφος.",
                          "προσέταξαν, ἀπεφήναντο, ἔταξαν. 25. ἄλλοτε μέν· ἐπάγεται γὰρ τὸ νῦν δέ.",
                          "εἰς τὸ πρὸ τούτου κτλ.",
                          "καὶ ὀξυτάτης Ps. Pol. μαντείας τῶν συγγνωριζομένων, τὸ Α Β σχῆμα, ἡ τοῦ κόσμου ἀρχή ο ο ςʹ βο."])
        self.assertTrue(got[5].endswith("Q. V."), got[5])      # the Latin paragraph is not this rule's business
        self.assertEqual(got[6:], ["λάβετε: κρατήσατέ με. φέρετε: βαστάζετε. πέμπετε: στείλατε.",
                                   "165. ἀΐδηλος] ὀλέθρου ἄξιος. 2. 173. σφῶϊ] ὑμεῖς οἱ δύο."])   # manuscript numbers go; a lemma's verse stays


FOOTED_EXPECT = None
FOLIATED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1"><p>Ἡ ψυχὴ μᾶλλον e 1v καὶ ἧττόν ἐστιν ἁρμονία, ὁ δὲ δημιουργὸς a 3 v πᾶσαν τὴν φύσιν ἐποίησε d 12r καλῶς.</p></div>
</div>''')


class TestFolioMarks(unittest.TestCase):
    """Diels' Simplicius on the Physics (tlg4015.tlg008–009): the folio of the manuscript is printed in the margin
    and the encoder set it between the words, a quire letter, a leaf number and recto or verso ("e 1v", "a 3 v";
    87 marks in the two files, none elsewhere but two in Kroll's Proclus). The mark goes; its letter is not a
    footnote key, so it does not make the edition a lettered one."""

    def test_folio_marks_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": FOLIATED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b[1] for u in units for b in u["blocks"]],
                         ["Ἡ ψυχὴ μᾶλλον καὶ ἧττόν ἐστιν ἁρμονία, ὁ δὲ δημιουργὸς πᾶσαν τὴν φύσιν ἐποίησε καλῶς."])


CATENA_INDEX = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="chapter" n="1"><p>Τοῦ Χρυσοστόμου. Μετὰ τὸ γενέσθαι τὸν φόβον σημεῖα ποιεῖ καὶ αὐτός.</p></div>
<div type="textpart" subtype="chapter" n="authors"><head>AUCTORUM ΝΟΜΙΝΑ Ε QUIBUS CATENA ΙΝ EVANGELIUM CONFLATA EST.</head>
<p>Anonymus (Ἄλλος) 13, 16. 22, 1. 31, 25.</p><p>Chrysostomus 5, 2. 8, 22. ἐκ τοῦ περὶ ἱερωσύνης 12, 30.</p></div>
<div type="textpart" subtype="chapter" n="sup1"><head>SCHOLIA E COD. 123.</head><p>Τοῦ αὐτοῦ. Ὅρα πῶς τὴν ταπείνωσιν διδάσκει.</p></div>
<div type="textpart" subtype="chapter" n="sup2"><head>SUPPLEMENTUM ET VARIETAS LECTIONIS</head><p>Ρ. 418, Β. ἐκεῖνοι τε καὶ ἡμεῖς. 419, Α. ἀπὸ πολλῆς γὰρ. mox om. ὑψηλήν.</p></div>
</div>''')


class TestIndexOfAuthors(unittest.TestCase):
    """Cramer's catenae close with the index of the authors quoted, cited as a chapter (`n="authors"`) under
    "AUCTORUM NOMINA" or "AUCTORES E QUIBUS CONTEXTA EST CATENA", with page and line numbers after each name
    (four such indices); the OCR set some capitals of the heading in a Greek font ("ΝΟΜΙΝΑ", "ΙΝ"). The heading's
    look-alike capitals read as Latin, the heading names an index, and the division goes as the edition's back
    matter (41 headings in the three clones pass the test, every one over an index, sigla or addenda). So does
    the editor's collation of another witness, "SUPPLEMENTUM ET VARIETAS LECTIONIS" (three chapters of the
    catenae, a `variants` section of the Lucian scholia); the scholia a second manuscript adds, "SCHOLIA E COD.",
    are text and stay. A whole work headed so stays for the queue's checks to quarantine with its reason."""

    def test_index_of_authors_and_collation_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": CATENA_INDEX}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "Τοῦ Χρυσοστόμου. Μετὰ τὸ γενέσθαι τὸν φόβον σημεῖα ποιεῖ καὶ αὐτός.", "1"],
                          ["p", "Τοῦ αὐτοῦ. Ὅρα πῶς τὴν ταπείνωσιν διδάσκει.", "sup1"]])


TOC_BEFORE_TEXT = TEI_OPEN % (pat("div", "div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="book" n="1">
<div type="textpart" subtype="index"><head><title>ΥΠΟΘΕΣΙΣ.</title> <title>Τάδε ἔνεστιν ἐν τῷ βιβλίῳ·</title></head>
<list type="index"><item>Προοίμιον.</item><item>Βιθυνίας περίπλους.</item></list></div>
<div type="textpart" subtype="index"><head>INDEX CAPITUM</head><list><item>Prooemium.</item><item>Periplus Bithyniae.</item></list></div>
<div type="textpart" subtype="section" n="1"><p>Μαρκιανὸς τῷ ἑταίρῳ εὖ πράττειν.</p></div>
<div type="textpart" subtype="section" n="index1"><head>I INDEX VERBORUM</head><p>ἑταῖρος 1. πράττω 1.</p></div>
<div type="textpart" subtype="section" n="addenda"><head>ADDENDA</head><p>1 lege ἑταίρῳ.</p></div>
</div></div>''')


class TestTableOfContentsBeforeTheText(unittest.TestCase):
    """An index division is the editor's back matter only when it follows the text: a Greek index standing
    before cited text of its parent is the work's own table of contents (Marcian's epitome of Menippus opens
    each book with a summary and the list of its chapters, `subtype="index"`, 186 Greek words) and is read
    with the book. The editor's indices still go wherever they stand: a Latin list of chapters before the
    text, an index of words after it followed only by more back matter (Wallies' Themistius: `index1`,
    `index2`, loci, addenda), the addenda themselves. Of 2,743 Greek edition files in the First1K and Perseus
    sets, one has such a table of contents (one more in the PTA set, a Greek list of chapters headed "ΠΙΝΑΞ");
    the seven other back-matter divisions standing before cited text are the editor's (sigla, collations,
    the Themistius indices) and still go."""

    def test_a_greek_index_before_the_text_is_read_and_the_editors_indices_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": TOC_BEFORE_TEXT}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        text = alltext(units)
        for s in ("Τάδε ἔνεστιν", "Προοίμιον", "Βιθυνίας περίπλους", "Μαρκιανὸς"): self.assertIn(s, text)
        for s in ("Prooemium", "Periplus Bithyniae", "ἑταῖρος 1", "lege"): self.assertNotIn(s, text)
        tree = ET.fromstring(TOC_BEFORE_TEXT.encode()); NS = "{http://www.tei-c.org/ns/1.0}"
        divs = {(d.get("subtype"), d.get("n"), (d.findtext(f"{NS}head") or "").strip()[:5]): d for d in tree.iter(f"{NS}div")}
        parent = {c: p for p in tree.iter() for c in p}
        back = {k: sources.unread(d, parent) for k, d in divs.items() if k[0] in ("index", "section") and k[1] != "1"}
        self.assertEqual(back, {("index", None, ""): False,          # the Greek table of contents
                                ("index", None, "INDEX"): True,      # the editor's Latin one
                                ("section", "index1", "I IND"): True, ("section", "addenda", "ADDEN"): True})

    def test_a_long_latin_run_inside_a_greek_section_is_cut_and_the_section_stays(self):
        """A Greek section with an untagged passage of the editor's inside it (a Latin parallel after the Greek:
        Hippolytus 7.33.1) counts more Latin-script words than twice its Greek, but its Latin lies in one run, so
        it is not the editor's prose throughout; the run is cut from the paragraph and the Greek on both sides
        stays and is translated. A Greek paragraph quoting a few Latin words is left as it is."""
        units, wj, _, repo = fetch({"tlg9001.tlg001.test-grc1.xml": LATIN_RUN_DIVISION}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        text = alltext(units)
        for s in ("Κήρινθος δέ τις", "τὸν δὲ Ἰησοῦν ὑπέθετο", "ut ait Herodotus in libro quarto", "ἦλθεν ἐς τὴν πόλιν"): self.assertIn(s, text)
        for s in ("Cerinthus", "Iesum autem", "vgl. Iren."): self.assertNotIn(s, text)
        self.assertEqual(sorted(u["source"].rsplit(":", 1)[-1] for u in units), ["1-2"])
        self.assertEqual([n for n in wj["source"]["notes"] if "Latin-script run" in n],
                         [f"urn:cts:greekLit:tlg9001.tlg001.test-grc1: {sources.cut_latin_runs_note([('1', 72)])}"])
        blocks = sources.TEIEdition(os.path.join(repo, "data/tlg9001/tlg001/tlg9001.tlg001.test-grc1.xml")).blocks()
        self.assertEqual(sources.editors_divisions(blocks), set())            # the exporter owes English for section 1
        b1 = next(b for b in blocks if b[2] == "1")
        self.assertEqual([n for _, _, n in sources.latin_runs(b1[1])], [72])
        self.assertEqual(sources.latin_runs("ἀλφα, ut ait Herodotus 12 P et alii, βῆτα"), [(6, 35, 5)])
        self.assertEqual([n for _, _, n in sources.greek_runs("ἀλφα βῆτα, ut ait Herodotus, γάμμα")], [2, 1])
        self.assertEqual(sources.editors_divisions([["p", "lorem ipsum " * 30 + "ἀλφα βῆτα γάμμα", "6"]]), {"6"})   # a Latin version with a Greek lemma: no Greek run of its own
        self.assertEqual(sources.cut_latin_runs([["p", "ἀλφα ut ait Herodotus βῆτα", "3"], ["h", "A", "3"]]), ([["p", "ἀλφα ut ait Herodotus βῆτα", "3"], ["h", "A", "3"]], []))
        cut_blocks, cut = sources.cut_latin_runs([["p", "ἀλφα " + " ".join(["verbum"] * 20) + " βῆτα", "3"], ["p", "ἀλφα " + " ".join(["verbum"] * 20) + " βῆτα", "4", 20]])
        self.assertEqual((cut_blocks[0], cut), (["p", "ἀλφα βῆτα", "3"], [("3", 20)]))   # a paragraph with tagged words (a fourth field) is not read
        self.assertEqual(cut_blocks[1][1], "ἀλφα " + " ".join(["verbum"] * 20) + " βῆτα")

    def test_a_division_that_is_the_editors_prose_throughout_goes_whole(self):
        """An editor's excursus or commentary cited as a division of the work, German or Latin prose quoting
        the Greek at every step: its paragraphs pass the paragraph rule (Greek over a quarter of the Latin),
        the division as a whole holds fifty or more Latin-script words and more than its Greek; it goes
        whole and owes no English (`sources.unread`). A Greek section quoting a few Latin words stays, and
        the edition itself is never judged."""
        units, wj, _, repo = fetch({"tlg9001.tlg001.test-grc1.xml": EDITORS_DIVISION}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        text = alltext(units)
        self.assertNotIn("Damit sind", text); self.assertNotIn("Exkurs", text); self.assertNotIn("τὸν ἀριθμὸν μετρεῖ", text)
        self.assertIn("πέμπεσθαι", text); self.assertIn("ut ait Herodotus", text)
        self.assertEqual(sorted(u["source"].rsplit(":", 1)[-1] for u in units), ["1-3"])
        self.assertIn("division(s) left out as the editor's prose throughout: 2 (", wj["source"]["notes"][0])   # recorded with the fetch
        blocks = sources.TEIEdition(os.path.join(repo, "data/tlg9001/tlg001/tlg9001.tlg001.test-grc1.xml")).blocks()
        self.assertEqual(sources.editors_divisions(blocks), {"2"})     # the exporter asks the same of the same blocks
        self.assertTrue(sources.under("2", {"2"}) and sources.under("2.3", {"2"}) and sources.under("2.3-2.5", {"2"}))
        self.assertFalse(sources.under("22", {"2"}) or sources.under("1", {"2"}))
        tree = ET.fromstring(EDITORS_DIVISION.encode()); NS = "{http://www.tei-c.org/ns/1.0}"
        paragraphs = [p for d in tree.iter(f"{NS}div") if d.get("n") == "2" for p in d.iter(f"{NS}p")]
        self.assertFalse(any(sources.editors_prose("".join(p.itertext())) for p in paragraphs))   # the paragraph rule alone keeps every one
        # a Greek chapter whose editor's footnote paragraphs the paragraph rules drop is judged on what remains
        kept = [["p", "ἄλφα βῆτα γάμμα δέλτα " * 20, "5"], ["p", "ἔψιλον ζῆτα ἦτα θῆτα " * 20, "5.1"]]
        self.assertEqual(sources.editors_divisions(kept + [["p", "lorem ipsum " * 30, "6"]]), {"6"})
        # a Greek chapter whose untagged notes run near one Latin word per Greek word stays: twice the Greek or more is the editor's
        self.assertEqual(sources.editors_divisions([["p", "lorem ipsum dolor ἄλφα βῆτα " * 20, "7"], ["p", "lorem ipsum dolor sit ἄλφα " * 15, "8"]]), {"8"})
        # the same counts with the Latin in one run beside a run of Greek: the author's Greek with the editor's passage inside, kept (the run is cut)
        self.assertEqual(sources.editors_divisions([["p", "lorem ipsum dolor sit " * 15 + "ἄλφα βῆτα " * 15, "8"]]), set())


EDITORS_DIVISION = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1"><p>πέμπεσθαι δὲ τοὺς ἀγγέλους πρὸς τὴν πόλιν, ὅπως ἐκεῖ πρῶτον ἀκούσωσιν καὶ ταῦτα λέγωσιν.</p></div>
<div type="textpart" subtype="section" n="2">
<head>Exkurs</head>
<p>Damit sind die Worte des Autors erklärt: ὁ ποταμὸς ῥεῖ ἐπὶ τὴν θάλασσαν ἀεί. Denn nach der Lehre der Alten mifst eine Zahl die andere, wenn sie τὸν ἀριθμὸν μετρεῖ ohne Rest.</p>
<p>Damit sind die Worte des Autors erklärt: ὁ ποταμὸς ῥεῖ ἐπὶ τὴν θάλασσαν ἀεί. Denn nach der Lehre der Alten mifst eine Zahl die andere, wenn sie τὸν ἀριθμὸν μετρεῖ ohne Rest.</p>
<p>Damit sind die Worte des Autors erklärt: ὁ ποταμὸς ῥεῖ ἐπὶ τὴν θάλασσαν ἀεί. Denn nach der Lehre der Alten mifst eine Zahl die andere, wenn sie τὸν ἀριθμὸν μετρεῖ ohne Rest.</p>
<p>Damit sind die Worte des Autors erklärt: ὁ ποταμὸς ῥεῖ ἐπὶ τὴν θάλασσαν ἀεί. Denn nach der Lehre der Alten mifst eine Zahl die andere, wenn sie τὸν ἀριθμὸν μετρεῖ ohne Rest.</p>
<p>Damit sind die Worte des Autors erklärt: ὁ ποταμὸς ῥεῖ ἐπὶ τὴν θάλασσαν ἀεί. Denn nach der Lehre der Alten mifst eine Zahl die andere, wenn sie τὸν ἀριθμὸν μετρεῖ ohne Rest.</p>
<p>Damit sind die Worte des Autors erklärt: ὁ ποταμὸς ῥεῖ ἐπὶ τὴν θάλασσαν ἀεί. Denn nach der Lehre der Alten mifst eine Zahl die andere, wenn sie τὸν ἀριθμὸν μετρεῖ ohne Rest.</p>
</div>
<div type="textpart" subtype="section" n="3"><p>Ἀριστέας ὁ ποιητής, ut ait Herodotus, ἦλθεν ἐς τὴν πόλιν.</p><p>πέμπεσθαι δὲ τοὺς ἀγγέλους πρὸς τὴν πόλιν, ὅπως ἐκεῖ πρῶτον ἀκούσωσιν καὶ ταῦτα λέγωσιν.</p></div>
</div>''')


LATIN_RUN_DIVISION = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1"><p>Κήρινθος δέ τις, αὐτὸς Αἰγυπτίων παιδείᾳ ἀσκηθείς, ἔλεγεν οὐχ ὑπὸ τοῦ πρώτου θεοῦ γεγονέναι τὸν κόσμον, ἀλλὰ ὑπὸ τινος κεχωρισμένης τῆς ὑπὲρ τὰ ὅλα ἐξουσίας καὶ ἀγνοούσης τὸν ὑπὲρ πάντα θεόν.
Et Cerinthus autem quidam in Asia non a primo deo factum esse mundum docuit, sed a virtute quadam valde separata et distante ab ea principalitate quae est super universa et ignorante eum qui est super omnia deum. Iesum autem subiecit non ex virgine natum, impossibile enim hoc ei visum est, fuisse autem eum Ioseph et Mariae filium similiter ut reliqui omnes homines, et plus potuisse iustitia et prudentia et sapientia ab omnibus. 12 S. 221, 6 vgl. Iren. I 26, 1.
τὸν δὲ Ἰησοῦν ὑπέθετο μὴ ἐκ παρθένου γεγενῆσθαι.</p></div>
<div type="textpart" subtype="section" n="2"><p>Ἀριστέας ὁ ποιητής, ut ait Herodotus in libro quarto de rebus Scythicis, ἦλθεν ἐς τὴν πόλιν καὶ ταῦτα εἶπεν.</p></div>
</div>''')


FOOTNOTED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="6">
<p>πέμπεσθαι δὲ τοὺς ἀγγέλους πρὸς τὴν πόλιν, ὅπως ἐκεῖ πρῶτον ἀκούσωσιν.</p>
<p>4 ff vgl. oben S. 12, 3 ff; dazu Meyer, Studien II 45 quae de his dicuntur ὁ σοφὸς οὐ θαυμάζει non recte intellexit; vgl. auch ὅτι οὐ δεῖ τὸν μαθητὴν προκαθέζεσθαι, dazu Schmidt.</p>
<p>2 Matth. 3, 4. — 4 Marc. 1, 2. — 5 Luc. 7, 8. — 6 Ezech. 1, 1.</p>
<p>6 Cod. Par. fol. 12v Ἀριστέας ὁ ποιητής. ὁ ποταμὸς ῥεῖ ἐπὶ τὴν θάλασσαν ἀεὶ καὶ οὐδέποτε ἵσταται, Diosc. II 126.</p>
<p>1 Flor. III 1, 48 H. ecl. cum lemmate hab. MA sed lemmate in A abscisso || 3 φέρειν seclusit Nauck ||</p>
<p>8 sqq. ἀποροῦσι πῶς ὁ ποιητὴς τοῦτο λέγει, ὑπισχνούμενος τὴν νίκην, cf. Schol. A.</p>
<p>90 RV: ἄκανθα οἱ δὲ λευκὴν καλοῦσιν, Ῥωμαῖοι σπίνα.</p>
<p>2. Cod. f. 12 b. XI. 3. Ἦλθεν ὁ ἀνὴρ καὶ εἶπε τάδε πάντα τοῖς φίλοις.</p>
<p>Steph. B. 20, 4: ὁρᾶτε δύο.</p>
<p xml:lang="la">5 vgl. oben 76, 3, 5 Meyer ep. 51, 3, 3 patrem laudare non debetis, ὡς ὁ σοφός.</p>
<p>Sequitur altera oratio. Nam quae in codicibus huic antecedit declamatio, ὁ τοῦ ῥήτορος λόγος, non huius auctoris sed alterius est, ut stilus docet.</p>
<p>ὁ ποιητὴς λέγει τάδε περὶ τῶν θεῶν, ut ait Homerus in Iliade primo libro, καὶ οὐδὲν ἄλλο προστίθησιν.</p>
</div></div>''')


class TestFootnotesLeftAsParagraphs(unittest.TestCase):
    """Epiphanius *Panarion* (tlg2021.tlg002, Holl 1933), found by the queue's Latin check (8% and 22%
    Latin-script words in two units): nine of Holl's footnotes, German and Latin with Greek quotations inside,
    are `p` elements of the text instead of `note`s (105 such paragraphs in 14 files: Hense's Musonius, Consbruch's
    Hephaestion, Dindorf's consular dates). In a Greek edition a paragraph opening with the editor's line number
    and a Latin-script word, with five or more untagged Latin-script words, is the editor's: when Latin goes on
    after the Greek begins the whole paragraph goes, quotations included; a source line heading a Greek fragment
    ("6 Cod. … fol. 30r" before the fragment's Greek) goes alone and the fragment stays; an apparatus entry whose Greek is a
    stray variant reading goes whole. Any paragraph whose text before its first Greek letter holds a Latin-script
    word and a digit is headed by the editor's source line, whatever opens it (a manuscript folio with chapter and
    verse, "2. Cod. f. 12 b. XI. 3.", Migne's Origen fragments; an author and page, Lentz's Herodian; a scholion's
    line reference, "8 sqq."; a recension mark, "90 RV:"; 4,037 in 152 files): the line goes when the fragment has
    five Greek words, a shorter fragment keeps it; a paragraph the encoder tagged as Latin stays whole. A
    paragraph of ten or more untagged Latin-script words, four times its Greek words or more, is the editor's
    prose with Greek titles quoted inside (a note on authenticity, a preface, an excursus, an index of authors;
    493 in 34 files, 437 of them in works quarantined whole) and goes whole; one with fewer Latin words, or
    with Greek more than a quarter of its Latin, stays."""

    def test_footnote_paragraphs_go_fragments_stay(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": FOOTNOTED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b for u in units for b in u["blocks"]],
                         [["p", "πέμπεσθαι δὲ τοὺς ἀγγέλους πρὸς τὴν πόλιν, ὅπως ἐκεῖ πρῶτον ἀκούσωσιν.", "6"],
                          ["p", "Ἀριστέας ὁ ποιητής. ὁ ποταμὸς ῥεῖ ἐπὶ τὴν θάλασσαν ἀεὶ καὶ οὐδέποτε ἵσταται, Diosc. II 126.", "6"],
                          ["p", "ἀποροῦσι πῶς ὁ ποιητὴς τοῦτο λέγει, ὑπισχνούμενος τὴν νίκην,", "6"],
                          ["p", "ἄκανθα οἱ δὲ λευκὴν καλοῦσιν, Ῥωμαῖοι σπίνα.", "6"],
                          ["p", "Ἦλθεν ὁ ἀνὴρ καὶ εἶπε τάδε πάντα τοῖς φίλοις.", "6"],
                          ["p", "Steph. Β. 20, 4: ὁρᾶτε δύο.", "6"],       # a short fragment keeps its line; the lone B is Greek by the homoglyph rule
                          ["p", "5 vgl. oben 76, 3, 5 Meyer ep. 51, 3, 3 patrem laudare non debetis, ὡς ὁ σοφός.", "6", 8],
                          ["p", "ὁ ποιητὴς λέγει τάδε περὶ τῶν θεῶν, ut ait Homerus in Iliade primo libro, καὶ οὐδὲν ἄλλο προστίθησιν.", "6"]])   # seven Latin words: not the editor's prose


ESCAPED = TEI_OPEN % ('<cRefPattern n="entry" matchPattern="(\\w+).(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n=\\\'$1\\\']/tei:div[@n=\\\'$2\\\'])"/>'
                      '<cRefPattern n="letter" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n=\\\'$1\\\'])"/>', """
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="letter" n="a">
<div type="textpart" subtype="entry" n="halpha"><head>ἌΛΦΑ</head><p>τὸ πρῶτον τῶν στοιχείων παρὰ τοῖς παλαιοῖς.</p></div>
<div type="textpart" subtype="entry" n="habax"><head>ἌΒΑΞ</head><p>σανὶς ἐφ' ἧς ψηφίζουσιν οἱ λογισταί.</p></div>
</div></div>""")


class TestEscapedQuotesInCitationPatterns(unittest.TestCase):
    """A `replacementPattern` whose XPath escapes its quotes (`[@n=\\'$1\\']`: 72 files of the three
    clones, Harpocration's lexicon, the Homeric Hymns) cites like one with plain quotes; before, such an
    edition had no cited element and the queue refused it for carrying no citation."""

    def test_escaped_quotes_cite(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": ESCAPED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b[2] for u in units for b in u["blocks"]], ["a.halpha", "a.halpha", "a.habax", "a.habax"])


BARE_OWN = TEI_OPEN % (pat("div"), """
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="7"><p>7 λέξις τις: ἑρμηνεία τῆς λέξεως.</p></div>
<div type="textpart" subtype="section" n="8"><p>109 ἄλλη λέξις: ἄλλη ἑρμηνεία.</p></div>
<div type="textpart" subtype="section" n="9a"><p>9a τρίτη λέξις: τρίτη ἑρμηνεία.</p></div>
<div type="textpart" subtype="section" n="10"><p>10: τετάρτη λέξις· τετάρτη ἑρμηνεία.</p></div>
<div type="textpart" subtype="section" n="11"><p>1100 στάδια ἀπέχει ἡ πόλις.</p></div>
</div>""")


class TestBareOwnNumber(unittest.TestCase):
    """A lexicon's or a scholia collection's entries open with their own number without a period ("74
    Ἀβρέαϲ: …" cited 74: the Suda, 13,243 of 24,079 entries; the scholia on Sophocles, 4,186 of 4,190;
    19,503 passages in 98 files). Rule: a block's leading number, with a period or bare before a space,
    a letter suffix or an OCR's colon included, equal to the last component of its citation goes; a
    different number stays (one of three digits here: a block's leading number of one or two digits before
    a Greek word is the footnote mark of the MARK_FIRST rule and goes anyway), and so does a longer
    number that merely begins with the citation's digits."""

    def test_own_bare_number_goes_other_numbers_stay(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": BARE_OWN}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b[1] for u in units for b in u["blocks"]],
                         ["λέξις τις: ἑρμηνεία τῆς λέξεως.", "109 ἄλλη λέξις: ἄλλη ἑρμηνεία.", "τρίτη λέξις: τρίτη ἑρμηνεία.",
                          "τετάρτη λέξις· τετάρτη ἑρμηνεία.", "1100 στάδια ἀπέχει ἡ πόλις."])


ATTRIBUTED = TEI_OPEN % (pat("div"), """
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1">
<p>δυνάστης] βασιλεύς. ~ S</p>
<p>πάρεδροι*] πάρεδρος τοῦ δεῖνος. ~ φS</p>
<p>ἀρχαῖος: ὁ εὐήθης. ~ Δ — ἁπλοῦς. ~ SK Addit K: καὶ εὐήθης. ~ ΓVΟΩΔ</p>
<p>εἰ μέλλοιμεν] εἰ θέλ⸤οιμεν⸥. ~ ⸤B⸥C⸢V⸣MΝUΩΔ</p>
<p>τὸ πλοῖον, ἐν ᾧ ἔπλευσεν. ~ Γ2, cf. φS</p>
<p>σημείωσαι. ~</p>
<p>τὸ α~. ἔστιν οὖν διττὸν τὸ ῥῆμα.</p>
</div></div>""")


class TestManuscriptAttributionAfterTilde(unittest.TestCase):
    """Rabe's scholia on Lucian close each note with a tilde and the sigla of the manuscripts that carry it
    (2,193 blocks end so, 365 hold the shape between the notes a block joins; no other Greek edition of the
    three clones follows a tilde with sigla). Rule: a tilde with a run of sigla (capitals of either script,
    φ, digits, superscripts, half brackets, a second group after "cf."), a bare tilde closing a block, or one
    before the editor's Latin word goes; the tilde of an abbreviation mark ("α~.") stays. The editor's
    "Addit K:" stays, its siglum made a Greek capital by the homoglyph rule."""

    def test_sigla_after_tilde_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": ATTRIBUTED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b[1] for u in units for b in u["blocks"]],
                         ["δυνάστης] βασιλεύς.", "πάρεδροι*] πάρεδρος τοῦ δεῖνος.",
                          "ἀρχαῖος: ὁ εὐήθης. — ἁπλοῦς. Addit Κ: καὶ εὐήθης.", "εἰ μέλλοιμεν] εἰ θέλ⸤οιμεν⸥.",
                          "τὸ πλοῖον, ἐν ᾧ ἔπλευσεν.", "σημείωσαι.", "τὸ α~. ἔστιν οὖν διττὸν τὸ ῥῆμα."])


SIGLA_FOOTED = TEI_OPEN % (pat("div"), """
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="3">
<p>ἡ δὲ ψυχὴ κινεῖ τὸ σῶμα καθ' αὑτήν, ὥς φησιν ὁ φιλόσοφος ἐν τοῖς
<lb n="5"/> περὶ ψυχῆς, καὶ τοῦτο δῆλον ἐκ τῶν εἰρημένων.
2 κινεῖ Mt κινεῖται L 3 φησιν om. K 4 τοῦτο δῆλον] δῆλον τοῦτο A 5 post εἰρημένων add. ὡς
καὶ ἐν τοῖς πρότερον εἴρηται, ἡ γὰρ ψυχὴ τοῦ σώματος ἀρχὴ κινήσεως οὖσα κινεῖ αὐτὸ καθ' αὑτὴν ὥσπερ
καὶ τὰ ἄλλα πάντα κινεῖται ὑπ' αὐτῆς Mt 7 ὥσπερ om. L
<pb n="12"/>
τὸ δὲ σῶμα κινεῖται ὑπὸ τῆς ψυχῆς.</p>
</div></div>""")


class TestApparatusWithSigla(unittest.TestCase):
    """A CAG page's apparatus names its manuscripts after the readings ("κινεῖ Mt", "φησιν om. K") more often
    than it writes an abbreviation, and quotes a long reading after "add.": with abbreviations alone the
    rest of the page has more than ten Greek words per abbreviation and the apparatus stayed as text. Rule:
    a manuscript siglum (a Latin capital, alone or with one small letter, after a Greek word) is a mark
    too, and the ten words are per abbreviation or siglum; three abbreviations are still required."""

    def test_apparatus_dense_in_sigla_goes(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": SIGLA_FOOTED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b[1] for u in units for b in u["blocks"]],
                         ["ἡ δὲ ψυχὴ κινεῖ τὸ σῶμα καθ' αὑτήν, ὥς φησιν ὁ φιλόσοφος ἐν τοῖς περὶ ψυχῆς, καὶ τοῦτο δῆλον ἐκ τῶν εἰρημένων. τὸ δὲ σῶμα κινεῖται ὑπὸ τῆς ψυχῆς."])


NOTED = TEI_OPEN % (pat("div"), """
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1">
<p>“δεινά”: χαλεπά. εἰς ἑαυτήν <foreign xml:lang="lat">add.</foreign> <ref xml:lang="lat">Gu.</ref></p>
<p>“ἀσπίδας”: ἀντὶ τοῦ ὅπλα· καταχρηστικῶς om. L.</p>
<p>ὡπλίϲϲατο ὡπλίϲατο cod.</p>
<p>τὸ δὲ ὄνομα παρὰ τοῖς παλαιοῖς ἄλλως ἐλέγετο.</p>
</div></div>""")


class TestEditorsNoteClosingABlock(unittest.TestCase):
    """A scholion closing with an apparatus abbreviation (the manuscript's reading the editor notes, its
    siglum tagged or left to a `ref`), or a block that is a collation entry: the text from the last sentence
    end to the abbreviation goes; a block that is the note alone goes whole; a block without the shape is
    untouched (99 blocks in 13 Greek files)."""

    def test_final_note_goes(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": NOTED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b[1] for u in units for b in u["blocks"]],
                         ["“δεινά”: χαλεπά.", "“ἀσπίδας”: ἀντὶ τοῦ ὅπλα·", "τὸ δὲ ὄνομα παρὰ τοῖς παλαιοῖς ἄλλως ἐλέγετο."])


class TestNamespace(unittest.TestCase):
    def test_other_namespace_takes_language_from_xml_lang(self):
        """A PTA edition (urn:cts:pta:) is Greek by its edition div's xml:lang, not by the namespace."""
        pta = PROSE.replace("urn:cts:greekLit:tlg9001.tlg001.test-grc1", "urn:cts:pta:pta9001.pta001.pta-grc1")
        units, cfg, *_ = fetch({"pta9001.pta001.pta-grc1.xml": pta}, "urn:cts:pta:pta9001.pta001.pta-grc1")
        self.assertEqual(cfg["source_lang"], "grc"); self.assertEqual(cfg["source_lang_name"], "Greek")
        self.assertEqual([b[2] for b in units[0]["blocks"][:2]], ["1", "1.1"])    # heading, then the first passage


NOTE_UNITS = TEI_OPEN % (pat("div", "div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9031.tlg001.test-grc1" xml:lang="grc">
 <div type="textpart" subtype="book" n="1">
  <div type="textpart" subtype="section" n="1"><p>Ἄλφα βῆτα.</p></div>
  <div type="textpart" subtype="section" n="2"><note type="marginal">Prov.<p>2 Γάμμα δέλτα ἔψιλον.</p></note></div>
  <div type="textpart" subtype="section" n="3"><pb n="7"/><note type="marginal">Hom.</note><note type="footnote">3 Ζῆτα ἦτα θῆτα.</note></div>
  <div type="textpart" subtype="section" n="4"><p><note type="footnote">1. ἰῶτα] A, om. B C. 2. κάππα] λάμβδα D.</note></p></div>
  <div type="textpart" subtype="section" n="5"><p><note resp="editor"><p>Μῦ νῦ ξῖ.</p></note></p></div>
  <div type="textpart" subtype="section" n="6"><p><note xml:lang="lat">Nihil huius superest.</note></p></div>
  <div type="textpart" subtype="section" n="7"><p>Ὄμικρον πῖ.<note>Ῥῶ σίγμα ταῦ.</note></p></div>
  <div type="textpart" subtype="section" n="8"><p><note>Υ̓͂ φῖ<lb n="5"/> χῖ.</note><pb n="8"/><note>Ψῖ ὠμέγα.</note></p></div>
  <div type="textpart" subtype="section" n="9"><p><note>Ἄλφα cf. Hom. Il. 1, 2 et Od. 3, 4 ubi item.</note></p></div>
 </div>
 <div type="textpart" subtype="book" n="2">
  <note>Βῆτα γάμμα δέλτα.</note>
  <div type="textpart" subtype="section" n="1"><p><note type="footnote">1. ἰῶτα] A, om. B.</note></p></div>
 </div>
</div>''')

NOTE_UNITS_LATIN = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:latinLit:phi9031.phi001.test-lat1" xml:lang="lat">
 <div type="textpart" subtype="chapter" n="1"><p>Lorem ipsum.</p></div>
 <div type="textpart" subtype="chapter" n="2"><p><note type="footnote">Dolor sit amet consectetur.</note></p></div>
</div>''')


class TestNotesThatAreTheText(unittest.TestCase):
    """A cited unit of a Greek edition with no text outside its notes reads the notes that are its text:
    the Suda's entries the encoder set inside a marginal note or a footnote, a chapter First1K set as
    notes page by page. An apparatus footnote, an editor's note (`resp`), a note in another language
    (`xml:lang`) or one without a Greek majority is not the text; a unit with text of its own never reads
    its notes; a division that is not a leaf never reads its own notes; a Latin edition is not covered."""

    def test_greek_notes_are_read_only_where_the_unit_has_no_other_text(self):
        units, *_ = fetch({"tlg9031.tlg001.test-grc1.xml": NOTE_UNITS}, "urn:cts:greekLit:tlg9031.tlg001")
        blocks = [(b[2], b[1]) for u in units for b in u["blocks"]]
        self.assertEqual(blocks, [
            ("1.1", "Ἄλφα βῆτα."),
            ("1.2", "Γάμμα δέλτα ἔψιλον."),          # the marginal note's paragraph; the editor's label "Prov." and the entry's own number go
            ("1.3", "Ζῆτα ἦτα θῆτα."),              # the footnote; the marginal "Hom." has no Greek word
            ("1.7", "Ὄμικρον πῖ."),                 # a unit with text keeps its notes out
            ("1.8", "Υ̓͂ φῖ χῖ. Ψῖ ὠμέγα."),           # notes page by page inside one paragraph read as one block
        ])
        self.assertNotIn("Nihil", alltext(units)); self.assertNotIn("Μῦ νῦ", alltext(units))
        self.assertNotIn("ἰῶτα", alltext(units)); self.assertNotIn("cf. Hom.", alltext(units))
        self.assertNotIn("Βῆτα γάμμα", alltext(units))            # book 2 yields nothing, but it is no leaf

    def test_a_latin_edition_never_reads_its_notes(self):
        repo = repo_with({"phi9031.phi001.test-lat1.xml": NOTE_UNITS_LATIN})     # blocks only: units are sized by Greek words
        blocks = sources.TEIEdition(os.path.join(repo, "data", "phi9031", "phi001", "phi9031.phi001.test-lat1.xml")).blocks()
        self.assertEqual([(b[2], b[1]) for b in blocks], [("1", "Lorem ipsum.")])

    def test_note_body_rule_pieces(self):
        """The rule's three tests on invented note texts: a Greek majority, no apparatus shape, no editor."""
        self.assertTrue(sources._apparatus("1. ἰῶτα] A, om. B C."))
        self.assertFalse(sources._apparatus("Ζῆτα ἦτα θῆτα."))
        ed = sources.TEIEdition.__new__(sources.TEIEdition); ed.lang = "grc"
        import xml.etree.ElementTree as ET
        n = ET.fromstring('<note xmlns="http://www.tei-c.org/ns/1.0">Ἄλφα</note>')
        self.assertTrue(ed._note_ok(n))
        n.set("resp", "editor"); self.assertFalse(ed._note_ok(n))
        del n.attrib["resp"]; n.set("{http://www.w3.org/XML/1998/namespace}lang", "lat"); self.assertFalse(ed._note_ok(n))


REFERENCED = TEI_OPEN % (pat("div"), '''
<div type="edition" n="urn:cts:greekLit:tlg9001.tlg001.test-grc1" xml:lang="grc">
<div type="textpart" subtype="section" n="1"><p>II. Ἡ πόλις ἔχει πολλοὺς ἀνθρώπους καὶ νόμους παλαιούς.</p></div>
<div type="textpart" subtype="section" n="2"><p>Lex. Rhet. s.v. γαμηλία: ἑορτὴ τῶν γάμων παρὰ τοῖς παλαιοῖς ἐνομίζετο.</p></div>
<div type="textpart" subtype="section" n="3"><p>Scholia in Hom. Iliad. ὁ ποιητὴς λέγει τοῦτο περὶ τῶν θεῶν ἀεί.</p></div>
<div type="textpart" subtype="section" n="4"><p>Harocration ὁ ποιητὴς λέγει τοῦτο περὶ τῶν θεῶν ἀεί.</p></div>
<div type="textpart" subtype="section" n="5"><p>Suid. s.v. ὁρᾶτε δύο.</p></div>
<div type="textpart" subtype="section" n="6"><p>τοῦτο λέγει ὁ ῥήτωρ ἐν τῷ λόγῳ. cf. schol. or. I 69 ἄλλοι δὲ τοῦτο ἀξιοῦσιν.</p></div>
<div type="textpart" subtype="section" n="7"><p>ἔρως ἐστὶ θεῶν πρεσβύτατος· Parmenides Fr. 132 οὕτω πολλαχόθεν ὁμολογεῖται τοῦτο.</p></div>
<div type="textpart" subtype="section" n="8"><p>τὴν τάξιν ὅση γεγένηται p. 315 Sch. δοκεῖ δὲ τραγικώτερον κεχρῆσθαι τῇ μεταφορᾷ.</p></div>
<div type="textpart" subtype="section" n="9"><p>ὁ ποιητὴς λέγει τάδε. sic enim Homerus λέγει ἀεὶ περὶ τῶν θεῶν.</p></div>
<div type="textpart" subtype="section" n="10"><p><title>DE DEMOSTHENE I</title></p><p>Διονύσιος φησὶ τοῦτο περὶ τοῦ ῥήτορος σαφῶς.</p></div>
<div type="textpart" subtype="section" n="11"><p><title>Περὶ Δημοσθένους</title></p><p>λέγει δὲ ὁ ῥήτωρ ταῦτα πάντα σαφῶς.</p></div>
</div>''')


class TestEditorsReferences(unittest.TestCase):
    """An editor's collection of testimonia (Usener's Dionysius, Kenyon's Aristotle fragments) cites the source of
    each Greek quotation in Latin before it and between its sentences, and Kenyon numbers each chapter of the
    *Constitution of the Athenians* with a Roman numeral before its paragraph. In a Greek edition: (1) a paragraph's
    lead of reference tokens only, with an abbreviation, a reference word or a Roman numeral among them, goes when
    five Greek words follow (957 such leads in 83 files of the two clones); one of plain Latin words stays, and a
    short fragment keeps its line; (2) after a Greek word's closing punctuation, two or more reference tokens with
    such a token among them, before the next Greek word, go (1,090 in 90 files); a run of other Latin words stays;
    (3) an editor's name abbreviated after a page reference goes with the page ("p. 315 Sch.", 779 in 43 files);
    (4) a paragraph holding only a `title` is a heading, so a Latin one goes with the label headings and a Greek
    one stays as the heading it is."""

    def test_reference_leads_runs_and_pages_go(self):
        units, _, _, _ = fetch({"tlg9001.tlg001.test-grc1.xml": REFERENCED}, "urn:cts:greekLit:tlg9001.tlg001.test-grc1")
        self.assertEqual([b[:3] for u in units for b in u["blocks"]],
                         [["p", "Ἡ πόλις ἔχει πολλοὺς ἀνθρώπους καὶ νόμους παλαιούς.", "1"],                 # Kenyon's chapter number
                          ["p", "γαμηλία: ἑορτὴ τῶν γάμων παρὰ τοῖς παλαιοῖς ἐνομίζετο.", "2"],              # the lexicon a testimonium is taken from
                          ["p", "ὁ ποιητὴς λέγει τοῦτο περὶ τῶν θεῶν ἀεί.", "3"],                            # a name written out with abbreviations
                          ["p", "Harocration ὁ ποιητὴς λέγει τοῦτο περὶ τῶν θεῶν ἀεί.", "4"],                # a plain Latin word is not a reference
                          ["p", "Suid. s.v. ὁρᾶτε δύο.", "5"],                                               # a short fragment keeps its line
                          ["p", "τοῦτο λέγει ὁ ῥήτωρ ἐν τῷ λόγῳ. ἄλλοι δὲ τοῦτο ἀξιοῦσιν.", "6"],             # a cross-reference between the sentences
                          ["p", "ἔρως ἐστὶ θεῶν πρεσβύτατος· οὕτω πολλαχόθεν ὁμολογεῖται τοῦτο.", "7"],       # a parallel cited by author and fragment
                          ["p", "τὴν τάξιν ὅση γεγένηται δοκεῖ δὲ τραγικώτερον κεχρῆσθαι τῇ μεταφορᾷ.", "8"],  # a page with the editor's name
                          ["p", "ὁ ποιητὴς λέγει τάδε. sic enim Homerus λέγει ἀεὶ περὶ τῶν θεῶν.", "9"],      # Latin words that are no reference stay
                          ["p", "Διονύσιος φησὶ τοῦτο περὶ τοῦ ῥήτορος σαφῶς.", "10"],                        # the Latin title over the group is gone
                          ["h", "Περὶ Δημοσθένους", "11"],                                                   # a Greek title is the heading
                          ["p", "λέγει δὲ ὁ ῥήτωρ ταῦτα πάντα σαφῶς.", "11"]])

    def test_reference_rule_pieces(self):
        g = "ὁ ῥήτωρ λέγει ταῦτα πάντα σαφῶς ἐν τῷ λόγῳ."                 # the rule works in a block with more Greek than Latin-script words
        self.assertEqual(sources._references(g + " cf. schol. or. I 69 ἄλλοι."), g + " ἄλλοι.")
        self.assertEqual(sources._references(g + " 2. 173. σφῶϊ] ὑμεῖς."), g + " 2. 173. σφῶϊ] ὑμεῖς.")     # numbers alone: a lemma's verse, the attribution rule's
        self.assertEqual(sources._references(g + " ut ait Homerus in Iliade, καὶ οὐδέν."), g + " ut ait Homerus in Iliade, καὶ οὐδέν.")
        self.assertEqual(sources._references(g + " — Schol. Luc. IV p. 170 Jac. οἱ ἕνδεκα."), g + " οἱ ἕνδεκα.")
        self.assertEqual(sources._references("Lorem ipsum dolor sit amet. cf. Hom. Il. ἄλλοι"), "Lorem ipsum dolor sit amet. cf. Hom. Il. ἄλλοι")   # a Latin block is the paragraph rules'
        self.assertEqual(sources.PAGE_REF.sub("", "γεγένηται p. 315 Sch. δοκεῖ"), "γεγένηται  δοκεῖ")
        self.assertEqual(sources.PAGE_REF.sub("", "γεγένηται p. 315 Σχ. δοκεῖ"), "γεγένηται  Σχ. δοκεῖ")


class TestRepoVersion(unittest.TestCase):
    """A source repository is versioned by its git commit, else by the release name a `.snapshot` file at
    its root gives (an unpacked release such as the OGA set), else not at all; the header says which."""
    def test_snapshot_release_and_unversioned(self):
        import tempfile, sources, export
        d = tempfile.mkdtemp()
        self.assertEqual(sources.repo_version(d), (None, None))                 # no git, no .snapshot
        open(f"{d}/.snapshot", "w").write("invented-corpus-0.0.1\n")
        self.assertEqual(sources.repo_version(d), ("release", "invented-corpus-0.0.1"))
        self.assertEqual(export.source_version({"commit": "abc123"}), "clone commit abc123")
        self.assertEqual(export.source_version({"commit": None, "release": "invented-corpus-0.0.1"}), "release invented-corpus-0.0.1")
        self.assertEqual(export.source_version({}), "unversioned copy")
        cfg = {"source": {"adapter": "cts", "repo": f"{d}", "release": "invented-corpus-0.0.1", "files": [], "fetched": "2026-01-01"}, "source_lang_name": "Greek"}
        line = export.source_bibl(cfg, "x.xml", "urn:cts:greekLit:xx0001.xx001.test-grc1")
        self.assertIn("release invented-corpus-0.0.1", line); self.assertNotIn("None", line)

    def test_a_git_clone_reports_its_commit(self):
        import sources, os
        kind, v = sources.repo_version(os.path.dirname(os.path.abspath(sources.__file__)))   # this repository
        self.assertEqual(kind, "commit"); self.assertEqual(len(v), 40)
