"""The review archive (scripts/deliver.py): the TEI files and PDFs of a finished level, manifest and README."""
import importlib.util, io, os, re, sys, tempfile, unittest, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
spec = importlib.util.spec_from_file_location("deliver", os.path.join(ROOT, "scripts", "deliver.py"))
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)


class TestDeliver(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp(); self.pdf = tempfile.mkdtemp()
        for wk, files in (("tlg001", ["tlg9001.tlg001.test-grc1.xml", "tlg9001.tlg001.kit-eng1.xml", "tlg9001.tlg001.kit-eng1-high.xml", "__cts__.xml"]),
                          ("tlg002", ["tlg9001.tlg002.test-grc1.xml", "__cts__.xml"])):
            d = f"{self.repo}/data/tlg9001/{wk}"; os.makedirs(d)
            for f in files: open(f"{d}/{f}", "w").write(f"<x>{f}</x>")
        for f in ("tlg9001.tlg001.test-grc1+kit-eng1.pdf", "tlg9001.tlg001.test-grc1+kit-eng1.cover.pdf", "tlg9001.tlg001.test-grc1+kit-eng1.vol1.pdf",
                  "tlg9001.tlg001.test-grc1+kit-eng1.vol1.cover.pdf", "tlg9001.tlg001.test-grc1+kit-eng1.json", "tlg9001.tlg001.test-grc1+kit-eng1-high.pdf", "README.md"):
            open(f"{self.pdf}/{f}", "w").write(f)
        open(f"{self.pdf}/INDEX.csv", "w").write(
            "file,author,work,pages,quality,date,source,volume,cover\n"
            "tlg9001.tlg001.test-grc1+kit-eng1.pdf,A,One,900,\"Quality: not reviewed. 1 source word.\",2026-12-15,\"Opera, ed. B. Editor, Leipzig, 1850\",,\n"
            "tlg9001.tlg001.test-grc1+kit-eng1.vol1.pdf,A,One,450,\"Quality: not reviewed. 1 source word.\",2026-12-15,\"Opera, ed. B. Editor, Leipzig, 1850\",1 of 2: Books 1–8,tlg9001.tlg001.test-grc1+kit-eng1.vol1.cover.pdf\n")
        self.cfg = {"catalog": "works/_q/candidates.tsv", "repos": {"first1k": self.repo}, "export": {"label": "kit-eng1", "label_by_effort": {"high": "kit-eng1-high"}}}
        self.rows = [{"urn": "urn:cts:greekLit:tlg9001.tlg001", "repo": "first1k", "files": "tlg9001.tlg001.test-grc1.xml:100:abc", "author": "A", "title": "One & Only",
                      "edition": "Opera, ed. B. Editor, Leipzig", "edition_year": "1850", "greek_words": "12345"},
                     {"urn": "urn:cts:greekLit:tlg9001.tlg002", "repo": "first1k", "files": "tlg9001.tlg002.test-grc1.xml:50:def", "author": "A", "title": "Two"}]

    def test_entries_cover_the_level_and_report_what_is_missing(self):
        ents, missing = D.entries(self.cfg, [("b1", "low", self.rows)], "low", self.pdf)
        paths = sorted(e[0] for e in ents)
        self.assertEqual(paths, ["pdf/INDEX.csv", "pdf/README.md", "pdf/tlg9001.tlg001.test-grc1+kit-eng1.cover.pdf", "pdf/tlg9001.tlg001.test-grc1+kit-eng1.json",
                                 "pdf/tlg9001.tlg001.test-grc1+kit-eng1.pdf", "pdf/tlg9001.tlg001.test-grc1+kit-eng1.vol1.cover.pdf", "pdf/tlg9001.tlg001.test-grc1+kit-eng1.vol1.pdf",
                                 "tei/first1k/data/tlg9001/tlg001/__cts__.xml", "tei/first1k/data/tlg9001/tlg001/tlg9001.tlg001.kit-eng1.xml",
                                 "tei/first1k/data/tlg9001/tlg001/tlg9001.tlg001.test-grc1.xml",
                                 "tei/first1k/data/tlg9001/tlg002/__cts__.xml", "tei/first1k/data/tlg9001/tlg002/tlg9001.tlg002.test-grc1.xml"])
        self.assertEqual({e[0]: e[2] for e in ents if e[0].startswith("pdf/tlg")},
                         {"pdf/tlg9001.tlg001.test-grc1+kit-eng1.pdf": "book", "pdf/tlg9001.tlg001.test-grc1+kit-eng1.cover.pdf": "cover",
                          "pdf/tlg9001.tlg001.test-grc1+kit-eng1.vol1.pdf": "volume", "pdf/tlg9001.tlg001.test-grc1+kit-eng1.vol1.cover.pdf": "cover",
                          "pdf/tlg9001.tlg001.test-grc1+kit-eng1.json": "report"})
        self.assertEqual([(w, r["urn"]) for w, r in missing], [("translation file", "urn:cts:greekLit:tlg9001.tlg002"), ("book PDF", "urn:cts:greekLit:tlg9001.tlg002")])
        # a row the batch's run left out (quarantined by the input checks) is listed with the catalogue's reason; no file of it is expected
        left = {"urn": "urn:cts:greekLit:tlg9001.tlg003", "repo": "first1k", "files": "tlg9001.tlg003.test-grc1.xml:50:ghi", "author": "A", "title": "Three",
                "status": "quarantine", "reason": "input checks: U012: 16% Latin-script words"}
        ents, missing = D.entries(self.cfg, [("b1", "low", self.rows + [left])], "low", self.pdf)
        self.assertEqual([(w, r["urn"]) for w, r in missing if "tlg003" in r["urn"]],
                         [("left out of the run (quarantine: input checks: U012: 16% Latin-script words)", "urn:cts:greekLit:tlg9001.tlg003")])
        self.assertFalse([e for e in ents if "tlg003" in e[0]])
        self.assertIn("- left out of the run (quarantine: input checks: U012: 16% Latin-script words): urn:cts:greekLit:tlg9001.tlg003 (A, Three)",
                      D.readme(self.cfg, "low", ents, missing, "2026-12-20"))
        self.assertIn("<li>left out of the run (quarantine: input checks: U012: 16% Latin-script words): urn:cts:greekLit:tlg9001.tlg003 (A, Three)</li>",
                      D.index_html(self.cfg, "low", ents, missing, "2026-12-20", self.pdf))
        # another level: its own label, the low's files untouched; a run at another level is skipped
        ents, missing = D.entries(self.cfg, [("b1", "high", self.rows[:1]), ("b2", "low", self.rows[1:])], "high", self.pdf)
        self.assertEqual(sorted(e[0] for e in ents if "kit-eng1" in e[0]), ["pdf/tlg9001.tlg001.test-grc1+kit-eng1-high.pdf", "tei/first1k/data/tlg9001/tlg001/tlg9001.tlg001.kit-eng1-high.xml"])
        self.assertEqual(missing, [])

    def test_the_zip_holds_readme_manifest_and_files(self):
        ents, missing = D.entries(self.cfg, [("b1", "low", self.rows)], "low", self.pdf)
        out = os.path.join(tempfile.mkdtemp(), "d", "review.zip")
        D.write(out, ents, D.readme(self.cfg, "low", ents, missing, "2026-12-19"), D.manifest(ents))
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            self.assertEqual(names[:2], ["README.md", "MANIFEST.tsv"]); self.assertEqual(len(names), 2 + len(ents))
            rd = z.read("README.md").decode()
            self.assertIn("2 works; 1 translation files (label `kit-eng1`), 2 Greek edition files, 1 books as PDF with 2 covers and 1 volume parts, 1 build reports", rd)
            self.assertIn("- translation file: urn:cts:greekLit:tlg9001.tlg002 (A, Two)", rd); self.assertIn("`index.html`", rd)
            self.assertIn("not a verdict", rd); self.assertIn("no published translation was an input", rd)
            man = [l.split("\t") for l in z.read("MANIFEST.tsv").decode().splitlines()]
            self.assertEqual(man[0], ["path", "kind", "work", "author", "title", "bytes", "sha256"])
            row = next(m for m in man if m[0] == "tei/first1k/data/tlg9001/tlg001/tlg9001.tlg001.kit-eng1.xml")
            self.assertEqual((row[1], row[2], row[3], row[4], len(row[6])), ("translation", "urn:cts:greekLit:tlg9001.tlg001", "A", "One & Only", 64))
            self.assertEqual(z.read("tei/first1k/data/tlg9001/tlg001/tlg9001.tlg001.kit-eng1.xml").decode(), "<x>tlg9001.tlg001.kit-eng1.xml</x>")

    def test_the_index_page_lists_every_work_with_relative_links_to_its_files(self):
        import html.parser
        ents, missing = D.entries(self.cfg, [("b1", "low", self.rows)], "low", self.pdf)
        page = D.index_html(self.cfg, "low", ents, missing, "2026-12-19", self.pdf)
        out = os.path.join(tempfile.mkdtemp(), "review.zip")
        D.write(out, ents, D.readme(self.cfg, "low", ents, missing, "2026-12-19"), D.manifest(ents), page, D.contents_html(self.cfg, "low", ents, missing, "2026-12-19", self.pdf))
        with zipfile.ZipFile(out) as z:
            names = z.namelist(); self.assertEqual(names[:2], ["index.html", "contents.html"]); self.assertEqual(z.read("index.html").decode(), page)
        # every link is a relative path to a file in the archive (the folder works wherever it is unzipped, offline)
        links, external = [], []
        class P(html.parser.HTMLParser):
            def handle_starttag(self, tag, attrs):
                a = dict(attrs)
                if tag == "a": links.append(a["href"])
                if tag in ("script", "link", "img") and (a.get("src") or a.get("href")): external.append(a)
        P().feed(page)
        self.assertEqual(external, [])                               # nothing fetched from outside the file: it works offline
        import urllib.parse
        self.assertTrue(links and all(not l.startswith(("/", "http", "file:")) for l in links))
        self.assertEqual(sorted(set(urllib.parse.unquote(l) for l in links)), sorted(set(names[4:]) | {"contents.html"}))   # every file in the archive is linked (after the two pages, README, MANIFEST)
        # the row: author, title (escaped), edition and year, words with a thousands separator, pages and date from the PDF index,
        # the book and its cover, the volume by its label with its cover, the TEI files, the report, the quality statement
        row = page[page.index("<tbody>"):page.index("</tbody>")]
        for cell in ("<td>A</td>", "<td>One &amp; Only</td>", "<td>Opera, ed. B. Editor, Leipzig, 1850</td>", "<td>12,345</td>", "<td>900</td>", "<td>2026-12-15</td>",
                     '<a href="pdf/tlg9001.tlg001.test-grc1+kit-eng1.pdf">book</a> <a href="pdf/tlg9001.tlg001.test-grc1+kit-eng1.cover.pdf">cover</a>',
                     '<a href="pdf/tlg9001.tlg001.test-grc1+kit-eng1.vol1.pdf">1 of 2: Books 1–8</a> (450 pp.) <a href="pdf/tlg9001.tlg001.test-grc1+kit-eng1.vol1.cover.pdf">cover</a>',
                     '<a href="tei/first1k/data/tlg9001/tlg001/tlg9001.tlg001.kit-eng1.xml">English</a> <a href="tei/first1k/data/tlg9001/tlg001/tlg9001.tlg001.test-grc1.xml">Greek</a> <a href="tei/first1k/data/tlg9001/tlg001/__cts__.xml">catalogue</a>',
                     '<a href="pdf/tlg9001.tlg001.test-grc1+kit-eng1.json">report</a>',
                     "<td><details><summary>Quality: not reviewed.</summary>1 source word.</details></td>"):   # first sentence open, the rest folded
            self.assertIn(cell, row, cell)
        self.assertEqual(row.count("<tr>"), 2)                       # one row per work, the work without a translation too
        self.assertIn("translation file: urn:cts:greekLit:tlg9001.tlg002 (A, Two)", page)
        self.assertIn("not a verdict", page); self.assertIn("no published translation was an input", page)
        # no PDF index: the table still stands, its figures blank, the edition from the catalogue with its year
        os.remove(f"{self.pdf}/INDEX.csv")
        ents, missing = D.entries(self.cfg, [("b1", "low", self.rows)], "low", self.pdf)
        page = D.index_html(self.cfg, "low", ents, missing, "2026-12-19", self.pdf)
        self.assertIn('<a href="pdf/tlg9001.tlg001.test-grc1+kit-eng1.vol1.pdf">tlg9001.tlg001.test-grc1+kit-eng1.vol1.pdf</a>', page)
        self.assertIn("<td>Opera, ed. B. Editor, Leipzig (1850)</td>", page); self.assertIn("<td></td><td></td>", page)

    def test_a_work_whose_greek_comes_in_several_edition_files_lists_a_book_per_file(self):
        """The viewer builds one book per source edition the translation names (collect.editions_for), each
        report and index row carrying the range it holds (`covers`); the index page lists them under the one
        work by that range, with each book's print edition, and sums their pages."""
        d = f"{self.repo}/data/tlg9001/tlg001"; open(f"{d}/tlg9001.tlg001.test-grc2.xml", "w").write("<x/>")
        for f in ("tlg9001.tlg001.test-grc2+kit-eng1.pdf", "tlg9001.tlg001.test-grc2+kit-eng1.cover.pdf", "tlg9001.tlg001.test-grc2+kit-eng1.json"):
            open(f"{self.pdf}/{f}", "w").write(f)
        open(f"{self.pdf}/INDEX.csv", "w").write(
            "file,author,work,pages,quality,date,source,volume,cover,covers\n"
            "tlg9001.tlg001.test-grc2+kit-eng1.pdf,A,One,300,\"Quality: not reviewed. 1 source word.\",2026-12-15,\"Opera II, ed. C. Editor, Berlin, 1900\",,,Books 6–8\n"
            "tlg9001.tlg001.test-grc1+kit-eng1.pdf,A,One,900,\"Quality: not reviewed. 1 source word.\",2026-12-15,\"Opera, ed. B. Editor, Leipzig, 1850\",,,Books 1–5\n"
            "tlg9001.tlg001.test-grc1+kit-eng1.vol1.pdf,A,One,450,\"Quality: not reviewed. 1 source word.\",2026-12-15,\"Opera, ed. B. Editor, Leipzig, 1850\",1 of 2: Books 1–3,tlg9001.tlg001.test-grc1+kit-eng1.vol1.cover.pdf,Books 1–5\n")
        rows = [{**self.rows[0], "files": "tlg9001.tlg001.test-grc1.xml:100:abc;tlg9001.tlg001.test-grc2.xml:30:def"}]
        ents, missing = D.entries(self.cfg, [("b1", "low", rows)], "low", self.pdf)
        self.assertEqual(missing, [])
        page = D.index_html(self.cfg, "low", ents, missing, "2026-12-19", self.pdf)
        row = page[page.index("<tbody>"):page.index("</tbody>")]
        self.assertEqual(row.count("<tr>"), 1)                                           # one work, one row
        for cell in ("<td>Opera, ed. B. Editor, Leipzig, 1850<br>Opera II, ed. C. Editor, Berlin, 1900</td>", "<td>1200</td>",
                     '<a href="pdf/tlg9001.tlg001.test-grc1+kit-eng1.pdf">Books 1–5</a> (900 pp.) <a href="pdf/tlg9001.tlg001.test-grc1+kit-eng1.cover.pdf">cover</a><br>'
                     '<a href="pdf/tlg9001.tlg001.test-grc2+kit-eng1.pdf">Books 6–8</a> (300 pp.) <a href="pdf/tlg9001.tlg001.test-grc2+kit-eng1.cover.pdf">cover</a>',
                     'Books 1–5: <a href="pdf/tlg9001.tlg001.test-grc1+kit-eng1.vol1.pdf">1 of 2: Books 1–3</a> (450 pp.)',
                     '<a href="pdf/tlg9001.tlg001.test-grc1+kit-eng1.json">Books 1–5</a> <a href="pdf/tlg9001.tlg001.test-grc2+kit-eng1.json">Books 6–8</a>',
                     '<a href="tei/first1k/data/tlg9001/tlg001/tlg9001.tlg001.test-grc1.xml">Greek</a> <a href="tei/first1k/data/tlg9001/tlg001/tlg9001.tlg001.test-grc2.xml">Greek</a>'):
            self.assertIn(cell, row, cell)

    def test_the_contents_page_groups_the_same_works_by_kind_of_text(self):
        import urllib.parse
        self.rows[0]["genre"] = "verse"; self.rows[1]["genre"] = "prose"
        ents, missing = D.entries(self.cfg, [("b1", "low", self.rows)], "low", self.pdf)
        index = D.index_html(self.cfg, "low", ents, missing, "2026-12-20", self.pdf)
        page = D.contents_html(self.cfg, "low", ents, missing, "2026-12-20", self.pdf)
        links = lambda pg: sorted(set(urllib.parse.unquote(a) for a in re.findall(r'href="([^"#]+)"', pg)))
        self.assertEqual([l for l in links(page) if l != "index.html"],        # the same files, linked the same way (the pages link each
                         [l for l in links(index) if l != "contents.html" and not l.startswith("pdf/INDEX") and not l.startswith("pdf/README")])   # other; the folder's own index only from index.html)
        self.assertNotIn("http", page.replace("http-equiv", ""))               # offline
        # groups in the catalogue's order (prose before verse), each heading with its count and words, each work under its own kind
        prose, verse = page.index('<h2 id="g-prose">Prose (1 work(s), 0 Greek words)</h2>'), page.index('<h2 id="g-verse">Verse (1 work(s), 12,345 Greek words)</h2>')
        self.assertLess(prose, verse); self.assertLess(prose, page.index("<td>Two</td>")); self.assertLess(verse, page.index("<td>One &amp; Only</td>"))
        self.assertLess(page.index("<td>Two</td>"), verse)
        self.assertIn('<li><a href="#g-prose">Prose</a>: 1 work(s), 0 Greek words</li><li><a href="#g-verse">Verse</a>: 1 work(s), 12,345 Greek words</li>', page)
        self.assertEqual(page.count("<tr>"), index.count("<tr>") + 1)          # the same rows, under two headings instead of in one table
        # a work without a genre tag goes under "Other", after the known kinds; the archive carries the page beside index.html
        self.rows[1]["genre"] = ""
        ents, missing = D.entries(self.cfg, [("b1", "low", self.rows)], "low", self.pdf)
        page = D.contents_html(self.cfg, "low", ents, missing, "2026-12-20", self.pdf)
        self.assertLess(page.index('<h2 id="g-verse">'), page.index('<h2 id="g-other">Other (1 work(s)'))
        out = os.path.join(tempfile.mkdtemp(), "review.zip")
        D.write(out, ents, D.readme(self.cfg, "low", ents, missing, "2026-12-20"), D.manifest(ents), index, page)
        with zipfile.ZipFile(out) as z: self.assertEqual(z.namelist()[:2], ["index.html", "contents.html"]); self.assertEqual(z.read("contents.html").decode(), page)
        self.assertIn("`contents.html`", D.readme(self.cfg, "low", ents, missing, "2026-12-20"))


if __name__ == "__main__":
    unittest.main()
