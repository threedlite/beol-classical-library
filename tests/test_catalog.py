"""Offline tests of catalog.py on a synthetic pair of clones (GREEK_PLAN.md section 2)."""
import os, random, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import catalog, sources

TEI = 'xmlns="http://www.tei-c.org/ns/1.0"'
GREEK = ("ἄνθρωπος λόγος πόλις θεός ψυχή σῶμα φύσις ἀρετή δίκη νόμος χρόνος κόσμος βίος ἔργον τέχνη "
         "ἀρχή τέλος δύναμις ἐνέργεια οὐσία ").split()


def greek_text(n, seed=0):
    # pseudo-random so that two seeds share almost no 4-word shingles (rule 3 needs real difference)
    return " ".join(random.Random(seed).choices(GREEK, k=n))


def edition(words, title="Opus", year="1908", note="", latin="", licence="", urn="urn:cts:greekLit:x.y.z", n="1"):
    avail = f'<publicationStmt><availability><licence target="{licence}"/></availability></publicationStmt>' if licence else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<TEI {TEI}><teiHeader><fileDesc><titleStmt><title>{title}</title></titleStmt>{avail}
<sourceDesc><biblStruct><monogr><editor>Ed. Itor</editor><imprint><date>{year}</date></imprint></monogr></biblStruct></sourceDesc></fileDesc>
<encodingDesc><refsDecl n="CTS"><cRefPattern n="section" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1'])"/></refsDecl></encodingDesc></teiHeader>
<text><body><div type="edition" n="{urn}" xml:lang="grc">
<div type="textpart" subtype="section" n="{n}"><p>{words}{note} {latin}</p></div>
</div></body></text></TEI>"""


def cts_work(tg, wk, title, editions, lang="grc"):
    eds = "".join(f'<ti:edition urn="urn:cts:greekLit:{tg}.{wk}.{e}" workUrn="urn:cts:greekLit:{tg}.{wk}" xml:lang="grc"><ti:label>{title}</ti:label></ti:edition>' for e in editions)
    return f'<ti:work xmlns:ti="http://chs.harvard.edu/xmlns/cts" groupUrn="urn:cts:greekLit:{tg}" urn="urn:cts:greekLit:{tg}.{wk}" xml:lang="{lang}"><ti:title>{title}</ti:title>{eds}</ti:work>'


def make_repo(works):
    """works: list of (tg, author, wk, title, {filename: xml}, extra files)."""
    d = tempfile.mkdtemp()
    for tg, author, wk, title, files, extra in works:
        os.makedirs(f"{d}/data/{tg}/{wk}", exist_ok=True)
        with open(f"{d}/data/{tg}/__cts__.xml", "w") as f:
            f.write(f'<ti:textgroup xmlns:ti="http://chs.harvard.edu/xmlns/cts" urn="urn:cts:greekLit:{tg}"><ti:groupname>{author}</ti:groupname></ti:textgroup>')
        eds = [fn.split(".")[2] for fn in files if "-grc" in fn]
        with open(f"{d}/data/{tg}/{wk}/__cts__.xml", "w") as f: f.write(cts_work(tg, wk, title, eds))
        for fn, xml in files.items():
            with open(f"{d}/data/{tg}/{wk}/{fn}", "w") as f: f.write(xml)
        for fn in extra: open(f"{d}/data/{tg}/{wk}/{fn}", "w").write("{}")
    return d


def make_pta_repo(works):
    """A Patristic Text Archive clone: urn:cts:pta, `dc:identifier` TLG ids, manuscript and Bibex files.
    works: list of (tg, author, wk, title, {filename: xml}, [TLG ids])."""
    d = tempfile.mkdtemp()
    for tg, author, wk, title, files, tlg in works:
        os.makedirs(f"{d}/data/{tg}/{wk}", exist_ok=True)
        with open(f"{d}/data/{tg}/__cts__.xml", "w") as f:
            f.write(f'<ti:textgroup xmlns:ti="http://chs.harvard.edu/xmlns/cts" urn="urn:cts:pta:{tg}"><ti:groupname xml:lang="eng">{author}</ti:groupname></ti:textgroup>')
        eds = "".join(f'<ti:edition urn="urn:cts:pta:{tg}.{wk}.{fn.split(".")[2]}" workUrn="urn:cts:pta:{tg}.{wk}" xml:lang="{"grc" if "-grc" in fn else "syc"}"><ti:label>{title}</ti:label></ti:edition>' for fn in files if "-grc" in fn or "-syc" in fn)
        trs = "".join(f'<ti:translation urn="urn:cts:pta:{tg}.{wk}.{fn.split(".")[2]}" workUrn="urn:cts:pta:{tg}.{wk}" xml:lang="eng"><ti:label>{title}</ti:label></ti:translation>' for fn in files if "-eng" in fn)
        ids = "".join(f"<dc:identifier>TLG:{t}</dc:identifier>" for t in tlg)
        with open(f"{d}/data/{tg}/{wk}/__cts__.xml", "w") as f:
            f.write(f'<ti:work xmlns:ti="http://chs.harvard.edu/xmlns/cts" xmlns:cpt="http://purl.org/capitains/ns/1.0#" xmlns:dc="http://purl.org/dc/elements/1.1/" groupUrn="urn:cts:pta:{tg}" urn="urn:cts:pta:{tg}.{wk}" xml:lang="grc">'
                    f'<ti:title xml:lang="lat">{title}</ti:title><cpt:structured-metadata><dc:identifier>PTA:{tg}.{wk}</dc:identifier>{ids}</cpt:structured-metadata>{eds}{trs}</ti:work>')
        for fn, xml in files.items():
            with open(f"{d}/data/{tg}/{wk}/{fn}", "w") as f: f.write(xml)
    return d


class TestCatalog(unittest.TestCase):
    def test_rules(self):
        A, B = greek_text(1200, 0), greek_text(1200, 3)
        perseus = make_repo([
            ("tlg0001", "Alpha", "tlg001", "Prosa", {"tlg0001.tlg001.perseus-grc1.xml": edition(A)}, ["tlg0001.tlg001.perseus-eng1.tracking.json"]),
            ("tlg0002", "Beta", "tlg001", "Translata", {"tlg0002.tlg001.perseus-grc1.xml": edition(A), "tlg0002.tlg001.perseus-eng1.xml": edition("x")}, []),
            ("tlg0003", "Gamma", "tlg001", "Volumina",
             {"tlg0003.tlg001.perseus-grc1.xml": edition(A), "tlg0003.tlg001.perseus-grc2.xml": edition(B)}, []),
            ("tlg0004", "Delta", "tlg001", "Alternae",
             {"tlg0004.tlg001.perseus-grc1.xml": edition(A + " " + greek_text(200, 5)), "tlg0004.tlg001.perseus-grc2.xml": edition(A)}, []),
            ("tlg0007", "Eta", "tlg001", "Tomi",                                     # rule 3: 5–50% overlap, disjoint top-level references: volumes
             {"tlg0007.tlg001.perseus-grc1.xml": edition(A + " " + greek_text(300, 7), n="1"), "tlg0007.tlg001.perseus-grc2.xml": edition(B + " " + greek_text(300, 7), n="2")}, []),
            ("tlg0008", "Theta", "tlg001", "Dubia",                                  # the same overlap with a shared reference: review
             {"tlg0008.tlg001.perseus-grc1.xml": edition(A + " " + greek_text(300, 7)), "tlg0008.tlg001.perseus-grc2.xml": edition(B + " " + greek_text(300, 7))}, []),
        ])
        first1k = make_repo([
            ("tlg0002", "Beta", "tlg001", "Translata", {"tlg0002.tlg001.1st1K-grc1.xml": edition(A)}, []),          # English in Perseus: not a gap
            ("tlg0005", "Epsilon", "tlg001", "Latina", {"tlg0005.tlg001.1st1K-grc1.xml": edition(A, latin="lorem ipsum " * 100)}, []),
            ("tlg0006", "Zeta", "tlg001", "Recens", {"tlg0006.tlg001.1st1K-grc1.xml": edition(A, year="1965")}, []),
            ("tlg0001", "Alpha", "tlg001", "Prosa", {"tlg0001.tlg001.1st1K-grc1.xml": edition(A + " " + B)}, []),  # both repos: longer kept
        ])
        rows = {r["urn"].split(":")[-1]: r for r in catalog.build(perseus, first1k)}
        self.assertNotIn("tlg0002.tlg001", rows)                                   # rule 1 (Perseus has eng) and rule 2
        self.assertEqual(rows["tlg0001.tlg001"]["repo"], "first1k")                # rule 4: longer text
        self.assertIn("also in perseus", rows["tlg0001.tlg001"]["overlap"])
        self.assertTrue(rows["tlg0003.tlg001"]["overlap"].startswith("volumes"))   # rule 3: disjoint files
        self.assertEqual(rows["tlg0003.tlg001"]["files"].count(";"), 1)
        self.assertTrue(rows["tlg0004.tlg001"]["overlap"].startswith("alternatives"))
        self.assertEqual(rows["tlg0004.tlg001"]["files"].count(";"), 0)           # longest only
        self.assertTrue(rows["tlg0004.tlg001"]["alternatives"].startswith("tlg0004.tlg001.perseus-grc2.xml:"))   # the shorter one, for the queue's fallback
        self.assertEqual(rows["tlg0003.tlg001"]["alternatives"], "")              # volumes: all used, nothing left over
        self.assertTrue(rows["tlg0007.tlg001"]["overlap"].startswith("volumes by reference"), rows["tlg0007.tlg001"]["overlap"])
        self.assertEqual(rows["tlg0007.tlg001"]["files"].count(";"), 1)           # both tomes used
        self.assertTrue(rows["tlg0008.tlg001"]["overlap"].startswith("review"), rows["tlg0008.tlg001"]["overlap"])
        self.assertEqual(rows["tlg0008.tlg001"]["files"].count(";"), 0)
        self.assertEqual(rows["tlg0005.tlg001"]["status"], "quarantine")           # rule 7
        self.assertEqual(rows["tlg0006.tlg001"]["rights"], "review")               # rule 8
        self.assertEqual(rows["tlg0003.tlg001"]["rights"], "")
        self.assertEqual(rows["tlg0003.tlg001"]["genre"], "prose")
        self.assertEqual(rows["tlg0003.tlg001"]["cite_depth"], 1)
        self.assertTrue(all(r["batch"] for r in rows.values() if not r["status"]))
        self.assertEqual(rows["tlg0005.tlg001"]["batch"], "")                      # quarantined: not queued
        self.assertIn("first1k: English in Perseus (rule 2) 1", catalog.summary(list(rows.values())) + " " + "; ".join(f"{k} {v}" for k, v in catalog.DROPPED.items()))

    def test_with_english_keeps_the_works_with_english_as_a_coverage_wave(self):
        """`--with-english` (the OGA coverage pass): a work the English rules drop becomes a row of wave 8 in a
        `<tg>-english` batch of its own, `free_english` saying where the English is; the other rules still
        hold (longer text of two repos, deferred groups stay deferred); the default build is unchanged."""
        A, B = greek_text(1200, 0), greek_text(1200, 3)
        perseus = make_repo([
            ("tlg0002", "Beta", "tlg001", "Translata", {"tlg0002.tlg001.perseus-grc1.xml": edition(A), "tlg0002.tlg001.perseus-eng1.xml": edition("x")}, []),
            ("tlg0002", "Beta", "tlg002", "Graeca", {"tlg0002.tlg002.perseus-grc1.xml": edition(B)}, []),
            ("tlg0009", "Iota", "tlg001", "Fragmenta", {"tlg0009.tlg001.perseus-grc1.xml": edition(A, title="Fragmenta"), "tlg0009.tlg001.perseus-eng1.xml": edition("x")}, []),
            ("tlg0010", "Kappa", "tlg001", "Historia", {"tlg0010.tlg001.perseus-grc1.xml": edition(A)}, []),                  # a gap work whose First1K copy is longer but has English
            ("tlg0011", "Lambda", "tlg001", "Anglica utraque", {"tlg0011.tlg001.perseus-grc1.xml": edition(A), "tlg0011.tlg001.perseus-eng1.xml": edition("x")}, []),
        ])
        first1k = make_repo([
            ("tlg0002", "Beta", "tlg001", "Translata", {"tlg0002.tlg001.1st1K-grc1.xml": edition(A + " " + B)}, []),   # English in Perseus; the longer Greek
            ("tlg0003", "Gamma", "tlg001", "Anglica", {"tlg0003.tlg001.1st1K-grc1.xml": edition(B), "tlg0003.tlg001.1st1K-eng1.xml": edition("x")}, []),
            ("tlg0010", "Kappa", "tlg001", "Historia", {"tlg0010.tlg001.1st1K-grc1.xml": edition(A + " " + B), "tlg0010.tlg001.1st1K-eng1.xml": edition("x")}, []),
            ("tlg0010", "Kappa", "tlg002", "Anglica", {"tlg0010.tlg002.1st1K-grc1.xml": edition(B), "tlg0010.tlg002.1st1K-eng1.xml": edition("x")}, []),
            ("tlg0011", "Lambda", "tlg002", "Anglica altera", {"tlg0011.tlg002.1st1K-grc1.xml": edition(B), "tlg0011.tlg002.1st1K-eng1.xml": edition("x")}, []),
        ])
        P = lambda tg, wk, e: f"urn:cts:pta:{tg}.{wk}.{e}"
        pta = make_pta_repo([("pta0002", "Chrysostom", "pta001", "Anglice", {"pta0002.pta001.pta-grc1.xml": edition(B, urn=P("pta0002", "pta001", "pta-grc1")),
                                                                            "pta0002.pta001.pta-eng1.xml": edition("x", urn=P("pta0002", "pta001", "pta-eng1"))}, [])])
        plain = {r["urn"].split(":")[-1]: r for r in catalog.build(perseus, first1k, pta)}
        self.assertEqual(set(plain), {"tlg0002.tlg002", "tlg0010.tlg001", "pta0002.pta001"})   # the gap works only
        self.assertEqual(plain["pta0002.pta001"]["wave"], "deferred")
        self.assertEqual((plain["tlg0010.tlg001"]["repo"], plain["tlg0010.tlg001"]["batch"]), ("perseus", "tlg0010"))
        rows = {r["urn"].split(":")[-1]: r for r in catalog.build(perseus, first1k, pta, with_english=True)}
        self.assertEqual(set(rows), {"tlg0002.tlg001", "tlg0002.tlg002", "tlg0003.tlg001", "tlg0009.tlg001", "tlg0010.tlg001", "tlg0010.tlg002",
                                     "tlg0011.tlg001", "tlg0011.tlg002", "pta0002.pta001"})
        g = rows["tlg0010.tlg001"]                                                           # the gap row keeps its text, wave and batch name
        self.assertEqual((g["repo"], g["wave"], g["batch"], g["free_english"]), ("perseus", 3, "tlg0010", ""))
        self.assertEqual(catalog.DROPPED["first1k: Greek in both repos, shorter text (rule 4)"], 1)
        self.assertEqual(rows["tlg0010.tlg002"]["batch"], "tlg0010-english")                 # its textgroup's coverage batch, joining without a rename
        self.assertEqual((rows["tlg0011.tlg001"]["batch"], rows["tlg0011.tlg002"]["batch"]), ("tlg0011-perseus-english", "tlg0011-first1k-english"))   # coverage in both repos: never mixed
        r = rows["tlg0002.tlg001"]
        self.assertEqual((r["repo"], r["wave"], r["batch"], r["free_english"]), ("first1k", 8, "tlg0002-english", "English in perseus"))   # rule 4 still picks the longer text; coverage in one repo: no repo in the name
        self.assertEqual((rows["tlg0002.tlg002"]["wave"], rows["tlg0002.tlg002"]["batch"], rows["tlg0002.tlg002"]["free_english"]), (3, "tlg0002", ""))   # the gap work is unchanged; gap batches are named without regard to coverage batches
        self.assertEqual((rows["tlg0003.tlg001"]["wave"], rows["tlg0003.tlg001"]["batch"], rows["tlg0003.tlg001"]["free_english"]), (8, "tlg0003-english", "English in first1k"))
        self.assertEqual((rows["pta0002.pta001"]["wave"], rows["pta0002.pta001"]["batch"], rows["pta0002.pta001"]["free_english"]), (8, "pta0002-english", "PTA English translation"))
        self.assertEqual((rows["tlg0009.tlg001"]["wave"], rows["tlg0009.tlg001"]["batch"]), ("deferred", ""))   # fragments stay deferred, English or not
        self.assertTrue(all(r["tier"] for r in rows.values() if r["wave"] == 8))
        self.assertEqual(catalog.DROPPED.get("perseus: has English", 0), 0)

    def test_pta_is_a_third_repository_with_its_own_rules(self):
        """GREEK_PLAN.md section 10.1: PTA Greek editions are rows of repo `pta` (tier 1, wave 7) with the
        file's licence; manuscript transcriptions are never files of a row; a Bibex file is a second edition
        (rule 3); a work whose TLG id has English in Perseus is not a gap, one whose TLG id is Greek in First1K
        is quarantined "translated there"; a work with a PTA English translation is deferred; a non-commercial
        licence (NC or ND) quarantines for the user's review; without `--pta` nothing changes."""
        A, B = greek_text(1200, 0), greek_text(1200, 3)
        BY, BYSA, NC = ("https://creativecommons.org/licenses/by/4.0/", "https://creativecommons.org/licenses/by-sa/4.0/",
                        "https://creativecommons.org/licenses/by-nc-sa/3.0/")
        perseus = make_repo([("tlg0002", "Beta", "tlg001", "Translata", {"tlg0002.tlg001.perseus-grc1.xml": edition(A), "tlg0002.tlg001.perseus-eng1.xml": edition("x")}, [])])
        first1k = make_repo([("tlg0005", "Epsilon", "tlg001", "Graeca", {"tlg0005.tlg001.1st1K-grc1.xml": edition(B)}, [])])
        P = lambda tg, wk, e: f"urn:cts:pta:{tg}.{wk}.{e}"
        pta = make_pta_repo([
            ("pta0001", "Severian", "pta001", "Sermo", {"pta0001.pta001.pta-grc1.xml": edition(A, licence=BYSA, urn=P("pta0001", "pta001", "pta-grc1")),
                                                        "pta0001.pta001.pta-grcBibex.xml": edition(A + " " + greek_text(100, 7), licence=BYSA, urn=P("pta0001", "pta001", "pta-grcBibex")),
                                                        "pta0001.pta001.pta-MsPa.xml": edition(B, urn=P("pta0001", "pta001", "pta-MsPa")),
                                                        "pta0001.pta001.pta-syc1.xml": edition(B, urn=P("pta0001", "pta001", "pta-syc1"))}, ["tlg4139.tlg099"]),
            ("pta0001", "Severian", "pta002", "In Perseo", {"pta0001.pta002.pta-grc1.xml": edition(B, licence=BY, urn=P("pta0001", "pta002", "pta-grc1"))}, ["tlg0002.tlg001"]),
            ("pta0001", "Severian", "pta003", "In First1K", {"pta0001.pta003.pta-grc1.xml": edition(B, licence=BY, urn=P("pta0001", "pta003", "pta-grc1"))}, ["tlg0005.tlg001"]),
            ("pta0002", "Chrysostom", "pta001", "Anglice", {"pta0002.pta001.pta-grc1.xml": edition(B, licence=BY, urn=P("pta0002", "pta001", "pta-grc1")),
                                                            "pta0002.pta001.pta-eng1.xml": edition("x", urn=P("pta0002", "pta001", "pta-eng1"))}, []),
            ("pta0003", "Anonymus", "pta001", "Non commercialis", {"pta0003.pta001.pta-grc1.xml": edition(B, licence=NC, urn=P("pta0003", "pta001", "pta-grc1"))}, []),
        ])
        rows = {r["urn"]: r for r in catalog.build(perseus, first1k, pta)}
        self.assertEqual({u for u in rows if ":pta:" in u}, {"urn:cts:pta:pta0001.pta001", "urn:cts:pta:pta0001.pta003", "urn:cts:pta:pta0002.pta001", "urn:cts:pta:pta0003.pta001"})
        r = rows["urn:cts:pta:pta0001.pta001"]
        self.assertEqual((r["repo"], r["tier"], r["wave"], r["batch"], r["licence"], r["author"], r["language"]), ("pta", 1, 7, "pta0001", BYSA, "Severian", "grc"))
        self.assertTrue(r["files"].startswith("pta0001.pta001.pta-grcBibex.xml:")); self.assertNotIn("Ms", r["files"]); self.assertNotIn("syc", r["files"])
        self.assertTrue(r["overlap"].startswith("alternatives")); self.assertEqual(r["status"], "")
        self.assertEqual(catalog.DROPPED["pta: English in perseus or first1k (rule 2)"], 1)
        self.assertEqual((rows["urn:cts:pta:pta0001.pta003"]["status"], rows["urn:cts:pta:pta0001.pta003"]["reason"]), ("quarantine", "Greek in first1k (tlg0005.tlg001): translated there"))
        self.assertEqual((rows["urn:cts:pta:pta0002.pta001"]["wave"], rows["urn:cts:pta:pta0002.pta001"]["free_english"], rows["urn:cts:pta:pta0002.pta001"]["batch"]), ("deferred", "PTA English translation", ""))
        self.assertEqual(rows["urn:cts:pta:pta0003.pta001"]["status"], "quarantine"); self.assertTrue(rows["urn:cts:pta:pta0003.pta001"]["reason"].startswith("licence review"))
        self.assertTrue(all(catalog.BUILD_REASON.match(rows[u]["reason"]) for u in ("urn:cts:pta:pta0001.pta003", "urn:cts:pta:pta0003.pta001")))
        self.assertEqual(rows["urn:cts:greekLit:tlg0005.tlg001"]["licence"], "")
        self.assertFalse(any(":pta:" in r["urn"] for r in catalog.build(perseus, first1k)))

    def test_a_group_without_its_inventory_file_takes_the_author_from_the_work_file(self):
        """One PTA group directory has no `__cts__.xml` (upstream too); its works' rows name the author
        from the work file's `dc:creator` instead of an empty field (the exporter writes the group file)."""
        A = greek_text(1200, 0); BYSA = "https://creativecommons.org/licenses/by-sa/4.0/"
        pta = make_pta_repo([("pta0002", "Chrysostom", "pta161", "Homiliae",
                              {"pta0002.pta161.pta-grc1.xml": edition(A, licence=BYSA, urn="urn:cts:pta:pta0002.pta161.pta-grc1")}, ["tlg2062.tlg161"])])
        os.remove(f"{pta}/data/pta0002/__cts__.xml")
        cts = f"{pta}/data/pta0002/pta161/__cts__.xml"; text = open(cts).read()
        open(cts, "w").write(text.replace("</ti:title>", "</ti:title><cpt:structured-metadata><dc:creator>Joannes\n  Chrysostomus</dc:creator></cpt:structured-metadata>"))
        rows = {r["urn"]: r for r in catalog.build(make_repo([]), make_repo([]), pta)}
        self.assertEqual(rows["urn:cts:pta:pta0002.pta161"]["author"], "Joannes Chrysostomus")

    def test_counts_the_words_the_fetch_delivers(self):
        """The queue's input check compares the fetched units with the catalogue's count, so the
        catalogue counts on the adapter's rule: the editor's deletions, notes and variant readings
        are not the author's words (Onasander: 578 deleted words, a 5% gap, a false quarantine)."""
        apparatus = ("<del>" + greek_text(50, 1) + "</del><note>" + greek_text(20, 2) + "</note>"
                     "<app><lem>λόγος</lem><rdg>" + greek_text(5, 4) + "</rdg></app>")
        perseus = make_repo([("tlg0648", "Onasander", "tlg001", "Strategicus",
                              {"tlg0648.tlg001.perseus-grc2.xml": edition(greek_text(1000, 0) + " ", note=apparatus)}, [])])
        rows = catalog.build(perseus, tempfile.mkdtemp())
        self.assertEqual(rows[0]["greek_words"], 1001)                              # the text and the lemma
        path = f"{perseus}/data/tlg0648/tlg001/tlg0648.tlg001.perseus-grc2.xml"
        fetched = " ".join(b[1] for b in sources.TEIEdition(path).blocks())
        self.assertEqual(rows[0]["greek_words"], len(sources.GREEK_WORD.findall(fetched)))


if __name__ == "__main__":
    unittest.main()


class TestBatchesAndState(unittest.TestCase):
    def test_a_batch_never_mixes_repos(self):
        """Theocritus: Idylls in Perseus, Syrinx only in First1K -> two batches, one per repo."""
        A = greek_text(1200, 0)
        perseus = make_repo([("tlg0005", "Theocritus", "tlg001", "Idyllia", {"tlg0005.tlg001.perseus-grc2.xml": edition(A)}, []),
                             ("tlg0006", "Other", "tlg001", "Opus", {"tlg0006.tlg001.perseus-grc1.xml": edition(A)}, [])])
        first1k = make_repo([("tlg0005", "Theocritus", "tlg003", "Syrinx", {"tlg0005.tlg003.1st1K-grc1.xml": edition(greek_text(300, 7))}, [])])
        rows = catalog.build(perseus, first1k)
        by = {r["urn"].split(":")[-1]: r for r in rows}
        self.assertEqual(by["tlg0005.tlg001"]["batch"], "tlg0005-perseus")
        self.assertEqual(by["tlg0005.tlg003"]["batch"], "tlg0005-first1k")
        self.assertEqual(by["tlg0006.tlg001"]["batch"], "tlg0006")          # a single-repo textgroup keeps the plain name
        for r in rows: self.assertEqual(len({x["repo"] for x in rows if x["batch"] == r["batch"]}), 1)

    def test_rerun_keeps_queue_state_by_urn(self):
        d = tempfile.mkdtemp(); path = f"{d}/c.tsv"
        rows = [{"urn": "urn:cts:greekLit:tlg0001.tlg001", "status": "", "reason": "", "batch": "tlg0001"},
                {"urn": "urn:cts:greekLit:tlg0002.tlg001", "status": "quarantine", "reason": "90% Latin-script words", "batch": ""}]
        for r in rows: catalog.carry_state([r], path)          # no file yet: columns added, nothing carried
        self.assertEqual(rows[0]["effort"], "")
        rows[0].update(status="trial", reason="2 passages unreviewed", effort="low", hours="0.40", free_english="yes"); rows[1].update(reason="90% Latin-script words")
        catalog.write_tsv(rows, path)
        fresh = [{"urn": "urn:cts:greekLit:tlg0001.tlg001", "status": "", "reason": "", "batch": "tlg0001"},
                 {"urn": "urn:cts:greekLit:tlg0002.tlg001", "status": "quarantine", "reason": "91% Latin-script words", "batch": ""},
                 {"urn": "urn:cts:greekLit:tlg0003.tlg001", "status": "", "reason": "", "batch": "tlg0003"}]
        catalog.carry_state(fresh, path)
        self.assertEqual((fresh[0]["status"], fresh[0]["reason"], fresh[0]["effort"], fresh[0]["hours"], fresh[0]["free_english"]), ("trial", "2 passages unreviewed", "low", "0.40", "yes"))
        self.assertEqual(fresh[1]["reason"], "91% Latin-script words")     # the build's own quarantine wins
        self.assertEqual((fresh[2]["status"], fresh[2]["effort"]), ("", ""))

    def test_a_lapsed_build_quarantine_is_not_carried(self):
        """A Latin-share quarantine is the build's own verdict and is decided afresh each run: when a
        better count clears a work, it is queued again. The queue's quarantines (input checks, export
        failures) are the queue's verdicts and stay until `runqueue.py requeue`."""
        d = tempfile.mkdtemp(); path = f"{d}/c.tsv"
        catalog.write_tsv([{"urn": "urn:cts:greekLit:tlg0001.tlg001", "status": "quarantine", "reason": "21% Latin-script words", "batch": "", "effort": "", "hours": "", "free_english": ""},
                           {"urn": "urn:cts:greekLit:tlg0002.tlg001", "status": "quarantine", "reason": "input checks: U001: duplicate unit", "batch": "", "effort": "", "hours": "", "free_english": ""}], path)
        fresh = [{"urn": "urn:cts:greekLit:tlg0001.tlg001", "status": "", "reason": "", "batch": "tlg0001"},
                 {"urn": "urn:cts:greekLit:tlg0002.tlg001", "status": "", "reason": "", "batch": "tlg0002"}]
        catalog.carry_state(fresh, path)
        self.assertEqual((fresh[0]["status"], fresh[0]["reason"]), ("", ""))
        self.assertEqual((fresh[1]["status"], fresh[1]["reason"]), ("quarantine", "input checks: U001: duplicate unit"))

    def test_the_kits_own_export_is_not_an_existing_translation(self):
        A = greek_text(1200, 0)
        perseus = make_repo([("tlg0009", "Auctor", "tlg001", "Opus",
                              {"tlg0009.tlg001.perseus-grc1.xml": edition(A), "tlg0009.tlg001.kit-eng1.xml": edition("x"),
                               "tlg0009.tlg001.kit-eng1-high.xml": edition("x")}, []),
                             ("tlg0010", "Alius", "tlg001", "Translatum",
                              {"tlg0010.tlg001.perseus-grc1.xml": edition(A), "tlg0010.tlg001.perseus-eng1.xml": edition("x")}, [])])
        rows = catalog.build(perseus, tempfile.mkdtemp())
        self.assertEqual([r["urn"].split(":")[-1] for r in rows], ["tlg0009.tlg001"])
