"""Offline tests for runqueue.py: catalogue order, work generation, input checks, gate,
step retry policy and one whole batch through a fake runner."""
import hashlib, json, os, shutil, sys, tempfile, time, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import runqueue as Q

GREEK = ("καὶ τοῦτο μὲν οὕτως ἔχει περὶ τῶν ἀνθρώπων ὅσοι τὴν ἀρετὴν ἀσκοῦσιν ἐν τῷ βίῳ " * 6).strip()

def row(urn="urn:cts:greekLit:tlg9999.tlg001", batch="tlg9999", wave="1", rank="1", status="", genre="prose",
        words="300", files="tlg9999.tlg001.perseus-grc2.xml:300:000000000000", author="Nobody", title="Nothing", repo="perseus"):
    return {"urn": urn, "repo": repo, "textgroup": urn.split(":")[-1].split(".")[0], "author": author, "title": title,
            "genre": genre, "greek_words": words, "files": files, "wave": wave, "batch": batch, "rank": rank,
            "status": status, "reason": ""}

NUM = ["πρῶτον", "δεύτερον", "τρίτον"]

def units(n=2, words=GREEK, cite=True, dup=False):
    us = []
    for i in range(n):
        txt = words if dup else f"{NUM[i]} {words}"          # units differ unless dup
        us.append({"id": f"U{i:03d}", "source": f"urn:x:{i}", "title": None,
                   "blocks": [["p", txt, f"{i + 1}.1"] if cite else ["p", txt]]})
    return us

def greek_words(us): return sum(len(Q.GREEK_WORD.findall(b[1])) for u in us for b in u["blocks"])

def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f: json.dump(obj, f)

def cfg(**over):
    c = json.loads(json.dumps(Q.DEFAULT_CONFIG)); c.update(over); c["_path"] = "/nonexistent"; return c


class TestCatalog(unittest.TestCase):
    def test_order_and_skips(self):
        rows = [row(batch="b_done", status="done"), row(batch="b_w2", wave="2", rank="1"),
                row(batch="b_w1r2", wave="1", rank="2"), row(batch="b_w1r1", wave="1", rank="1"),
                row(batch="b_trial", wave="1", rank="0", status="trial"), row(batch="deferred", wave=""),
                row(batch="b_q", status="quarantine"), row(batch="b_stale", status="stale"),
                row(urn="urn:cts:greekLit:tlg9999.tlg002", batch="b_w1r1", wave="1", rank="1")]
        todo = Q.pending_batches(rows)                     # high pass, development: trial/done at high are finished
        self.assertEqual([b for b, _ in todo], ["b_w1r1", "b_w1r2", "b_w2"])
        self.assertEqual(len(dict(todo)["b_w1r1"]), 2)
        todo = Q.pending_batches(rows, "high", "production")   # a development trial is redone for release
        self.assertEqual([b for b, _ in todo], ["b_trial", "b_w1r1", "b_w1r2", "b_w2"])

    def test_passes_by_effort(self):
        rows = [row(batch="low_done", status="trial", rank="1"), row(batch="med_done", status="trial", rank="2"),
                row(batch="new", rank="3"), row(batch="old_high", status="done", rank="4")]
        rows[0]["effort"] = "low"; rows[1]["effort"] = "medium"; rows[0]["hours"] = "0.5"; rows[1]["hours"] = "2"
        self.assertEqual([b for b, _ in Q.pending_batches(rows, "low")], ["new"])
        self.assertEqual([b for b, _ in Q.pending_batches(rows, "medium")], ["low_done", "new"])
        self.assertEqual([b for b, _ in Q.pending_batches(rows, "high")], ["low_done", "med_done", "new"])
        self.assertEqual(Q.finished_level(rows[3:]), "high")   # rows finished before the column existed were full runs
        m = Q.measured_pace(rows, cfg()); self.assertEqual(m["low"], 600); self.assertEqual(m["medium"], 150); self.assertIsNone(m["high"])
        c = cfg(passes=["low", "medium", "high"]); c["queue_md"] = tempfile.mkdtemp() + "/QUEUE.md"
        pc, src = Q.pace(c, rows); self.assertEqual(src, {"low": "measured", "medium": "measured", "high": "planning"})
        p, hours = Q.estimate(c, rows)
        txt = open(p).read(); self.assertIn("### pass low: 1 batch(es)", txt); self.assertIn("### pass high: 3 batch(es)", txt)
        self.assertAlmostEqual(hours, 300 / 600 + 600 / 150 + 900 / c["pace_words_per_hour"]["high"])
        with self.assertRaises(SystemExit): Q.level("max")

    def test_work_dir_and_effort_raise(self):
        c = cfg(works_dir=tempfile.mkdtemp())
        self.assertTrue(Q.work_dir("b", "low", c).endswith("b-low")); self.assertTrue(Q.work_dir("b", "medium", c).endswith("/b"))
        self.assertEqual(Q.work_dir("b", "high", c), Q.work_dir("b", "medium", c))
        d, e = Q.ensure_work("tlg9999", [row()], c, lambda m: None, "medium"); self.assertEqual(e, "medium")
        self.assertEqual(json.load(open(f"{d}/work.json"))["effort"], "medium")
        d, e = Q.ensure_work("tlg9999", [row()], c, lambda m: None, "high"); self.assertEqual(e, "high")      # raised in place
        self.assertEqual(json.load(open(f"{d}/work.json"))["ollama_options"], {"num_predict": 8192})
        d2, e = Q.ensure_work("tlg9999", [row()], c, lambda m: None, "medium"); self.assertEqual(e, "medium")  # never lowered: a medium run after high gets its own directory
        self.assertTrue(d2.endswith("-medium")); self.assertNotEqual(d, d2)
        self.assertEqual(json.load(open(f"{d}/work.json"))["effort"], "high"); self.assertEqual(json.load(open(f"{d2}/work.json"))["effort"], "medium")

    def test_tsv_round_trip_and_status(self):
        d = tempfile.mkdtemp(); p = f"{d}/c.tsv"
        rows = [row(), row(urn="urn:cts:greekLit:tlg9999.tlg002", batch="other")]
        Q.write_catalog(rows, p)
        back = Q.read_catalog(p)
        self.assertEqual(back[0]["urn"], rows[0]["urn"]); self.assertEqual(list(back[0].keys()), list(rows[0].keys()) + ["effort", "hours"])
        Q.write_catalog(back, p); self.assertEqual(list(Q.read_catalog(p)[0].keys()), list(back[0].keys()))   # columns persist
        Q.set_status(back, "other", "quarantine", "input checks:\tLatin\nmore")
        self.assertEqual(back[1]["status"], "quarantine"); self.assertNotIn("\t", back[1]["reason"]); self.assertEqual(back[0]["status"], "")


class TestWorkConfig(unittest.TestCase):
    def test_single_and_corpus(self):
        c = cfg(); c["repos"]["perseus"] = "/tmp/clone"
        w = Q.work_config("tlg9999", [row()], c)
        self.assertEqual((w["source_lang"], w["title"], w["mode"]), ("grc", "Nothing", "development"))
        self.assertEqual(w["source"]["urns"], ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc2"]); self.assertNotIn("register", w)
        self.assertEqual(w["chunk"]["target_words"], 300); self.assertEqual(w["cite_marks"], ["⟦", "⟧"])
        w2 = Q.work_config("tlg9999", [row(genre="verse"), row(urn="urn:cts:greekLit:tlg9999.tlg002", genre="verse")], c)
        self.assertEqual(w2["title"], "2 works"); self.assertIn("one {TGT} line", w2["register"])
        self.assertEqual(w2["queue"]["catalog_words"], 600)
        self.assertNotIn("entries", w); self.assertTrue(Q.work_config("tlg9999", [row(genre="entries")], c)["entries"])   # scholia and lexica: kit.py entry_rules
        self.assertNotIn("models", w)                                        # the kit's defaults unless the config names models
        c["models"] = {"drafters": {"a": "other:1b"}, "synth": "other:1b", "reviewers": {}}
        self.assertEqual(Q.work_config("tlg9999", [row()], c)["models"], c["models"])

    def test_a_resumed_work_not_yet_chunked_takes_its_source_afresh(self):
        """A requeue after a fetch fix (Eusebius: fetch by edition file, not by work) must fetch
        the catalogue's current source; once chunked, the source keeps its editions (an edition of a work
        it already names is not appended; a work it lacks is, see TestTaggedForeignWordsAndSplitBatches)."""
        base = tempfile.mkdtemp(); c = cfg(works_dir=f"{base}/works"); c["repos"]["perseus"] = "/tmp/clone"
        d = f"{base}/works/tlg9999-low"; os.makedirs(d)
        stale = Q.work_config("tlg9999", [row()], c, "low"); stale["source"]["urns"] = ["urn:cts:greekLit:tlg9999.tlg001"]
        stale["source"]["files"] = [{"path": "x", "sha256": "y"}]
        Q.write_json(f"{d}/work.json", stale)
        Q.ensure_work("tlg9999", [row()], c, lambda m: None, "low")
        self.assertEqual(Q.read_json(f"{d}/work.json")["source"]["urns"], ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc2"])
        self.assertNotIn("files", Q.read_json(f"{d}/work.json")["source"])
        back = Q.read_json(f"{d}/work.json"); back["source"]["urns"] = ["urn:cts:greekLit:tlg9999.tlg001"]; Q.write_json(f"{d}/work.json", back)
        Q.write_json(f"{d}/chunks.json", {"chunks": []})
        Q.ensure_work("tlg9999", [row()], c, lambda m: None, "low")
        self.assertEqual(Q.read_json(f"{d}/work.json")["source"]["urns"], ["urn:cts:greekLit:tlg9999.tlg001"])

    def test_a_resumed_work_takes_the_genre_rules_from_the_catalogue(self):
        """`register` and `entries` come from the catalogue's genre; a rule added after a work was made (the
        entry rules of 2026-12-09, kit.py entry_rules) must reach the work's next run, and a genre
        corrected in the catalogue takes its old rule away."""
        base = tempfile.mkdtemp(); c = cfg(works_dir=f"{base}/works"); c["repos"]["first1k"] = "/tmp/clone"
        d = Q.work_dir("tlg9999", "high", c); os.makedirs(d)
        old = Q.work_config("tlg9999", [row(repo="first1k")], c, "high"); Q.write_json(f"{d}/work.json", old); Q.write_json(f"{d}/chunks.json", [])
        Q.ensure_work("tlg9999", [row(repo="first1k", genre="entries")], c, lambda m: None, "high")
        self.assertTrue(Q.read_json(f"{d}/work.json")["entries"])
        Q.ensure_work("tlg9999", [row(repo="first1k", genre="verse")], c, lambda m: None, "high")
        back = Q.read_json(f"{d}/work.json"); self.assertNotIn("entries", back); self.assertIn("one {TGT} line", back["register"])

    def test_fetch_takes_the_catalogues_edition_files(self):
        """The catalogue keeps the longer of two alternative edition files (Eusebius tlg009 has
        `1st1K-grc1` and `opp-grc1`); fetch must take that file alone, or the work is delivered twice."""
        self.assertEqual(Q.edition_urns(row(files="tlg9999.tlg001.1st1K-grc1.xml:41375:588499d6803d")),
                         ["urn:cts:greekLit:tlg9999.tlg001.1st1K-grc1"])
        volumes = row(files="tlg9999.tlg001.perseus-grc1.xml:100:aaaa;tlg9999.tlg001.perseus-grc2.xml:200:bbbb")
        self.assertEqual(Q.edition_urns(volumes), ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc1", "urn:cts:greekLit:tlg9999.tlg001.perseus-grc2"])
        self.assertEqual(Q.edition_urns(row(files="")), ["urn:cts:greekLit:tlg9999.tlg001"])
        self.assertEqual(Q.edition_urns(row(files="tlg0001.tlg002.perseus-grc1.xml:1:x")), ["urn:cts:greekLit:tlg9999.tlg001"])   # another work's file: not trusted
        c = cfg(); c["repos"]["perseus"] = "/tmp/clone"
        w = Q.work_config("tlg9999", [row(), volumes], c)
        self.assertEqual(w["source"]["urns"], ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc2", "urn:cts:greekLit:tlg9999.tlg001.perseus-grc1",
                                               "urn:cts:greekLit:tlg9999.tlg001.perseus-grc2"])


class TestExportedUrns(unittest.TestCase):
    def test_namespace_comes_from_the_source(self):
        """The viewer check asks for the translation URNs; the file name carries no namespace, so it is the
        source's: `greekLit` for Perseus and First1K, `pta` for the Patristic Text Archive."""
        d = tempfile.mkdtemp(); os.makedirs(f"{d}/export")
        for f in ("pta9001.pta001.kit-eng1.xml", "pta9001.pta001.__cts__.xml"): open(f"{d}/export/{f}", "w").write("<x/>")
        Q.write_json(f"{d}/work.json", {"source": {"urns": ["urn:cts:pta:pta9001.pta001.pta-grc1"]}})
        self.assertEqual(Q.exported_urns(d), ["urn:cts:pta:pta9001.pta001.kit-eng1"])
        os.remove(f"{d}/work.json")
        self.assertEqual(Q.exported_urns(d), ["urn:cts:greekLit:pta9001.pta001.kit-eng1"])


class TestInputChecks(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(Q.input_checks(units(), [row(words=str(greek_words(units())))], cfg()), [])

    def test_reasons(self):
        c = cfg()
        bad = Q.input_checks(units(words=GREEK + " " + "lorem ipsum dolor sit amet " * 3), [row(words=str(greek_words(units())))], c)
        self.assertTrue(any("Latin-script" in r for r in bad), bad)
        # a commentary's line addresses (a number group with a period before a Greek word, at a block's start or after a sentence) are not digit leaks
        addressed = GREEK + " 174. πάῤ ἔμοιγε] ὀξυτονητέον. 175. *οἵ κέ με] περισσός. 4, 5. ὅτι ἀθετεῖ. 12—16. *οὐ καλῶς. 29, 30, 31. ἀθετοῦνται. 189. στήθεσσιν] νῦν. διατμήξας] διαχωρίσας 4. οἱ ἄλλοι] οἱ Ἕλληνες 7. πρόσθε] αὐτῶν"
        self.assertEqual([r for r in Q.input_checks(units(words=addressed), [row(words=str(greek_words(units(words=addressed))))], c) if "digit" in r], [])
        bad = Q.input_checks(units(words=GREEK + " 12 34 56 78"), [row(words=str(greek_words(units())))], c)
        self.assertTrue(any("digit" in r for r in bad), bad)
        bad = Q.input_checks(units(words=GREEK + " om. codd. del."), [row(words=str(greek_words(units())))], c)
        self.assertTrue(any("3 apparatus" in r for r in bad), bad)
        # one stray editor's note in the text (Eusebius: "(COd. V ξά)") is not a leaking apparatus
        bad = Q.input_checks(units(words=GREEK + " (COd. V ξά) om."), [row(words=str(greek_words(units())))], c)
        self.assertFalse(any("apparatus" in r for r in bad), bad)
        bad = Q.input_checks(units(words=GREEK + " A ἀρετὴ B ἀρετὴ C ἀρετὴ D ἀρετὴ E ἀρετὴ"), [row(words=str(greek_words(units())))], c)
        self.assertTrue(any("Latin capitals" in r for r in bad), bad)
        bad = Q.input_checks(units(words="καὶ τοῦτο"), [row(words="6")], c)
        self.assertTrue(any("urn:x: only 6 Greek words" in r for r in bad), bad)      # per edition (both units cite urn:x); the catalogue does not know urn:x
        # a work the catalogue counts as short too is a short work (an epigram, an epitaph), not a broken fetch: it runs
        self.assertEqual([r for r in Q.input_checks(units(words="καὶ τοῦτο"), [row(urn="urn:x", words="6")], c) if "only" in r], [])
        bad = Q.input_checks(units(words="καὶ τοῦτο"), [row(urn="urn:x", words="60")], c)                 # the fetch fell short of the catalogue
        self.assertTrue(any("urn:x: only 6 Greek words" in r for r in bad), bad)
        self.assertTrue(Q.genuinely_short(37, 37, 0.02) and Q.genuinely_short(49, 50, 0.02))
        self.assertFalse(Q.genuinely_short(6, 60, 0.02) or Q.genuinely_short(6, None, 0.02) or Q.genuinely_short(6, 0, 0.02))
        # a short last unit of a long work is the work's tail, not a failed fetch: the minimum applies per edition
        tail = units() + [{"id": "U002", "source": "urn:x:0", "title": None, "blocks": [["p", "καὶ τοῦτο μὲν", "3.1"]]}]
        self.assertEqual([r for r in Q.input_checks(tail, [row(words=str(greek_words(tail)))], c) if "only" in r], [])
        bad = Q.input_checks(units(n=2, dup=True), [row(words=str(greek_words(units())))], c)
        self.assertTrue(any("duplicate" in r for r in bad), bad)
        bad = Q.input_checks(units(), [row(words="500")], c)
        self.assertTrue(any("differs from the catalogue" in r for r in bad), bad)
        bad = Q.input_checks(units(cite=False), [row(words=str(greek_words(units())))], c)
        self.assertTrue(any("citation" in r for r in bad), bad)
        self.assertEqual(Q.input_checks([], [row(words="0")], c), ["no units"])


EVAL = """# Evaluation

## Per-chunk consensus (sum of all judges' verdicts per chunk)

- vs a: win 52 · tie 8 · loss 4 (win rate 81%, loss rate 6%; sign test p = 0.000)
- vs b: win 61 · tie 3 · loss 0 (win rate 95%, loss rate 0%; sign test p = 0.000)
- vs c: win 30 · tie 5 · loss 29 (win rate 47%, loss rate 45%; sign test p = 1.000 — not significant)
"""
QR = """# Quality report

Chunks: 8 · translated: 8 · passed review: 6 · still flagged: 2 · unreviewed: 0 · marked uncertain in the book: 1

## Passages still flagged (2)

Open issues by reviewer agreement: 3/3: 1, 2/3: 0, 1/3: 3

### U000.001 (polish) — x
- AUTOMATIC | English shorter than the bound
"""

class TestGate(unittest.TestCase):
    READING = {"source_words": 1847, "all_reviewers": {"first": 0, "second": 0}, "agreed": {"second": 1}, "passed": {"second": 5}}
    def gate_cfg(self): return cfg(gate={"open_33_per_1000_words": 0.5, "p_max": 0.05, "basis": "independent", "reference": "x"})

    def test_parse_and_gate(self):
        """The gate judges the independent reading of the final text, never the counts at which the repair loop stopped."""
        ev = Q.parse_eval(EVAL); q = Q.parse_quality(QR)
        self.assertEqual(ev["a"], (52, 8, 4, 0.0)); self.assertEqual(q["passed"], 6); self.assertEqual(q["open33"], 1); self.assertEqual(q["hard_chunks"], 1)
        bad = {**self.READING, "all_reviewers": {"first": 0, "second": 1}}      # 1 in 1,847 words = 0.541 > 0.5
        ok, why = Q.gate(ev, q, 1847, self.gate_cfg(), reading=bad)
        self.assertFalse(ok); self.assertTrue(any("vs draft c" in r for r in why)); self.assertTrue(any("3/3 issues 0.541" in r and "independent reading" in r for r in why))
        ev["c"] = (50, 10, 4, 0.0)
        self.assertFalse(Q.gate(ev, q, 1847, self.gate_cfg(), reading=bad)[0])
        self.assertEqual(Q.gate(ev, q, 1847, self.gate_cfg(), reading=self.READING), (True, []))   # the loop's open33 = 1 does not count
        self.assertFalse(Q.gate({}, q, 1847, self.gate_cfg(), reading=self.READING)[0])
        self.assertEqual(Q.gate({}, {}, 0, cfg(), "low"), (True, []))

    def test_a_missing_reading_or_reference_fails_the_gate_and_every_reason_is_recognised(self):
        ev = Q.parse_eval(EVAL); ev["c"] = (50, 10, 4, 0.0)
        ok, why = Q.gate(ev, {}, 1847, self.gate_cfg())
        self.assertFalse(ok); self.assertEqual(why, ["no independent reading of the final text (kit.py retest)"])
        loop = cfg(gate={"open_33_per_1000_words": 0.053, "p_max": 0.05, "basis": "repair", "reference": "a repair loop's count"})
        ok, why2 = Q.gate(ev, {}, 1847, loop, reading=self.READING)             # a reference that is the loop's count: not like for like
        self.assertFalse(ok); self.assertIn("reference is not an independent reading", why2[0])
        ok, why3 = Q.gate(ev, {}, 1847, self.gate_cfg(), reading={**self.READING, "source_words": 0})
        self.assertFalse(ok); self.assertTrue(any("word count" in r for r in why3))
        for r in why + why2 + why3 + ["open 3/3 issues 0.541 per 1,000 words in the independent reading (reference 0.5)", "vs draft c: 1/2/3, p = 0.5"]:
            self.assertTrue(Q.GATE_REASON.search(r), r)                          # every reason gate() writes is one samples_md recognises as a FAIL

    def test_agreement_counts_the_line_leaves_out_are_zero(self):
        empty = Q.parse_quality(QR.replace("3/3: 1, 2/3: 0, 1/3: 3", ""))         # no open reviewer issue at all
        self.assertEqual((empty["open33"], empty["open23"], empty["open13"]), (0, 0, 0))
        partial = Q.parse_quality(QR.replace("3/3: 1, 2/3: 0, 1/3: 3", "3/3: 2, 1/3: 1"))
        self.assertEqual((partial["open33"], partial["open23"], partial["open13"]), (2, 0, 1))
        absent = Q.parse_quality("\n".join(l for l in QR.splitlines() if not l.startswith("Open issues by reviewer agreement")))
        self.assertIsNone(absent.get("open33"))

    def test_hard_check_chunks_are_those_whose_own_section_has_an_automatic_line(self):
        two = QR.replace("### U000.001 (polish) — x\n- AUTOMATIC | English shorter than the bound",
                         "### U000.000 (round 1) — x\n- 2/3 | a reviewer's objection\n\n### U000.001 (polish) — x\n- AUTOMATIC | English shorter than the bound")
        self.assertEqual(Q.parse_quality(two)["hard_chunks"], 1)              # the first section has no AUTOMATIC line of its own
        self.assertEqual(Q.parse_quality(QR.replace("- AUTOMATIC", "- 3/3"))["hard_chunks"], 0)


class TestSteps(unittest.TestCase):
    def setUp(self):
        self.alive = Q.ollama_alive; Q.ollama_alive = lambda: True
    def tearDown(self): Q.ollama_alive = self.alive

    def test_retry_then_quarantine(self):
        d = tempfile.mkdtemp(); calls = []
        def runner(cmd, out): calls.append(cmd); out.write("boom\n"); return 1
        with self.assertRaises(Q.BatchFailed) as cm: Q.run_step("fetch", ["x"], d, lambda m: None, runner)
        self.assertEqual(len(calls), 2); self.assertIn("boom", str(cm.exception))
        Q.ollama_alive = lambda: False
        with self.assertRaises(Q.OllamaDown): Q.run_step("fetch", ["x"], d, lambda m: None, runner)

    def test_whole_batch(self):
        base = tempfile.mkdtemp(); clone = f"{base}/clone"; os.makedirs(f"{clone}/data/tlg9999/tlg001")
        xml = "<TEI/>"; open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.perseus-grc2.xml", "w").write(xml)
        sha12 = hashlib.sha256(xml.encode()).hexdigest()[:12]
        c = cfg(works_dir=f"{base}/works", queue_md=f"{base}/QUEUE.md", catalog=f"{base}/c.tsv")
        c["repos"]["perseus"] = clone; c["viewer"]["enabled"] = False
        rows = [row(words=str(greek_words(units())), files=f"tlg9999.tlg001.perseus-grc2.xml:120:{sha12}")]
        Q.write_catalog(rows, c["catalog"])
        work = f"{base}/works/tlg9999"
        def runner(cmd, out):
            step = cmd[2]                      # python3 <script> <cmd> --work ...
            if step == "fetch": dump(f"{work}/src/units.json", units())
            if step == "chunk": dump(f"{work}/chunks.json", [{"id": "U000.000", "words": greek_words(units())}])
            if step == "eval":
                os.makedirs(f"{work}/out", exist_ok=True); open(f"{work}/out/EVAL.md", "w").write(EVAL); open(f"{work}/out/QUALITY_REPORT.md", "w").write(QR)
                self.assertEqual(cmd[-1], "8")
            if step == "export": os.makedirs(f"{work}/export", exist_ok=True); open(f"{work}/export/tlg9999.tlg001.kit-eng1.xml", "w").write("<TEI/>")
            return 0
        status, note, effort, hours, split, _ = Q.run_batch("tlg9999", rows, c, lambda m: None, runner)
        self.assertEqual(status, "trial", note); self.assertIn("vs draft c", note); self.assertEqual(split, {}); self.assertEqual(effort, "high")
        self.assertTrue(os.path.exists(f"{work}/work.json")); self.assertEqual(json.load(open(f"{work}/work.json"))["queue"]["batch"], "tlg9999")
        res = open(f"{work}/RESULTS.md").read()
        self.assertIn("Quality gate: FAIL", res); self.assertIn("tlg9999.tlg001.kit-eng1", res); self.assertIn("1 file(s) into", res)
        qmd = open(c["queue_md"]).read(); self.assertIn(f"| tlg9999 | development | high | {greek_words(units())} |", qmd)
        # gate failure with on_gate_fail = skip: nothing exported
        c["export"]["on_gate_fail"] = "skip"; import shutil; shutil.rmtree(f"{work}/export")
        status, note, *_ = Q.run_batch("tlg9999", rows, c, lambda m: None, runner)
        self.assertIn("not exported", open(f"{work}/RESULTS.md").read())
        # a low pass: its own directory, no glossary or eval step, no gate, exported
        steps = []
        def low_runner(cmd, out):
            steps.append(cmd[2]); wl = f"{base}/works/tlg9999-low"
            if cmd[2] == "fetch": dump(f"{wl}/src/units.json", units())
            if cmd[2] == "chunk": dump(f"{wl}/chunks.json", [{"id": "U000.000", "words": greek_words(units())}])
            if cmd[2] == "all": os.makedirs(f"{wl}/out", exist_ok=True); open(f"{wl}/out/QUALITY_REPORT.md", "w").write(QR)
            if cmd[2] == "export": os.makedirs(f"{wl}/export", exist_ok=True); open(f"{wl}/export/tlg9999.tlg001.kit-eng1.xml", "w").write("<TEI/>")
            return 0
        c["export"]["on_gate_fail"] = "skip"
        status, note, effort, hours, _, _ = Q.run_batch("tlg9999", rows, c, lambda m: None, low_runner, "low")
        self.assertEqual((status, note, effort), ("trial", "", "low")); self.assertEqual(steps, ["fetch", "chunk", "all", "export"])
        res = open(f"{base}/works/tlg9999-low/RESULTS.md").read(); self.assertIn("not applicable at effort low", res); self.assertIn("1 file(s) into", res)
        self.assertIn("| open issues agreed by 3 reviewers | n/a (no reviewers at effort low) |", res); self.assertNotIn("| ? |", res)
        self.assertIn("| low |", open(c["queue_md"]).read())
        # a changed edition file quarantines before anything runs
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.perseus-grc2.xml", "w").write("<TEI>changed</TEI>")
        status, note, *_ = Q.run_batch("tlg9999", rows, c, lambda m: None, runner)
        self.assertEqual(status, "quarantine"); self.assertIn("changed", note)

    def test_a_translation_the_viewer_does_not_list_quarantines_the_batch(self):
        """The exporter wrote the file and the refresh ran, but the library does not list the URN (a file
        the viewer's parser rejects, a group directory without its inventory): the batch is quarantined
        with the viewer's note, the file stays in the clone, and a requeue re-exports it."""
        from unittest import mock
        base = tempfile.mkdtemp(); clone = f"{base}/clone"; os.makedirs(f"{clone}/data/tlg9999/tlg001")
        xml = "<TEI/>"; open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.perseus-grc2.xml", "w").write(xml)
        c = cfg(works_dir=f"{base}/works", queue_md=f"{base}/QUEUE.md", catalog=f"{base}/c.tsv")
        c["repos"]["perseus"] = clone; c["viewer"]["enabled"] = True
        rows = [row(words=str(greek_words(units())), files=f"tlg9999.tlg001.perseus-grc2.xml:120:{hashlib.sha256(xml.encode()).hexdigest()[:12]}")]
        Q.write_catalog(rows, c["catalog"]); wl = f"{base}/works/tlg9999-low"
        def runner(cmd, out):
            if cmd[2] == "fetch": dump(f"{wl}/src/units.json", units())
            if cmd[2] == "chunk": dump(f"{wl}/chunks.json", [{"id": "U000.000", "words": greek_words(units())}])
            if cmd[2] == "all": os.makedirs(f"{wl}/out", exist_ok=True); open(f"{wl}/out/QUALITY_REPORT.md", "w").write(QR)
            if cmd[2] == "export": os.makedirs(f"{wl}/export", exist_ok=True); open(f"{wl}/export/tlg9999.tlg001.kit-eng1.xml", "w").write("<TEI/>")
            return 0
        urn = "urn:cts:greekLit:tlg9999.tlg001.kit-eng1"
        with mock.patch.object(Q, "viewer_refresh", return_value=f"refreshed (ok); missing from the library: ['{urn}']") as vr:
            status, note, effort, *_ = Q.run_batch("tlg9999", rows, c, lambda m: None, runner, "low")
        self.assertEqual(vr.call_args[0][0], [urn])
        self.assertEqual((status, effort), ("quarantine", "low")); self.assertIn("viewer dropped", note); self.assertIn(urn, note)
        self.assertIn("missing from the library", open(f"{wl}/RESULTS.md").read())
        self.assertIn("| quarantine |", open(c["queue_md"]).read())
        with mock.patch.object(Q, "viewer_refresh", return_value="refreshed (ok); 1 URN(s) in the library"):
            status, note, *_ = Q.run_batch("tlg9999", rows, c, lambda m: None, runner, "low")
        self.assertEqual((status, note), ("trial", ""))

    def test_input_check_quarantine(self):
        base = tempfile.mkdtemp(); clone = f"{base}/clone"; os.makedirs(f"{clone}/data/tlg9999/tlg001")
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.perseus-grc2.xml", "w").write("x")
        sha12 = hashlib.sha256(b"x").hexdigest()[:12]
        c = cfg(works_dir=f"{base}/works", queue_md=f"{base}/QUEUE.md"); c["repos"]["perseus"] = clone
        rows = [row(words=str(greek_words(units())), files=f"tlg9999.tlg001.perseus-grc2.xml:120:{sha12}")]
        work = f"{base}/works/tlg9999"
        def runner(cmd, out):
            dump(f"{work}/src/units.json", units(words=GREEK + " om. codd. del.")); return 0
        status, note, *_ = Q.run_batch("tlg9999", rows, c, lambda m: None, runner)
        self.assertEqual(status, "quarantine"); self.assertIn("apparatus", note)


class TestPreflight(unittest.TestCase):
    def test_ollama_down_fails(self):
        host = Q.K.HOST; Q.K.HOST = "http://127.0.0.1:9"
        try: fails, warns = Q.preflight(cfg())
        finally: Q.K.HOST = host
        self.assertTrue(fails and "Ollama not answering" in fails[0])

    def test_config_defaults_and_merge(self):
        d = tempfile.mkdtemp(); p = f"{d}/q.json"
        c = Q.load_config(p); self.assertEqual(c["mode"], "development"); self.assertTrue(os.path.exists(p))
        json.dump({"works_dir": f"{d}/new_set/works"}, open(p, "w"))
        c = Q.load_config(p); self.assertTrue(os.path.isdir(f"{d}/new_set/works"))        # created: the preflight measures its disk before any work exists
        json.dump({"mode": "production", "viewer": {"enabled": False}}, open(p, "w"))
        c = Q.load_config(p); self.assertEqual((c["mode"], c["viewer"]["enabled"], c["viewer"]["container"]), ("production", False, "scaife-viewer"))

if __name__ == "__main__":
    unittest.main()


class TestQueueEta(unittest.TestCase):
    def test_queue_eta_line(self):
        rows = [row(words="3500"), row(urn="urn:cts:greekLit:tlg9998.tlg001", batch="tlg9998", rank="2", words="100000")]
        cfg = {**Q.DEFAULT_CONFIG, "passes": ["low", "medium"], "mode": "development"}
        line = Q.queue_eta(cfg, rows, "medium", rows[:1])
        self.assertIn("this batch about 1.0 h at 3,500 words/h (planning pace)", line)
        self.assertIn("all passes", line); self.assertIn("days", line)     # low and medium of both batches: 1.0 + 29.6 h, plus a day at low


class SampleAndDeadline(unittest.TestCase):
    """Sampled passes run work-major after the full passes, keep their own state, export under a
    per-level label, and the deadline starts nothing that would finish after it."""
    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.c = cfg(passes=["low"], sample_passes=["medium", "high"], works_dir=f"{self.base}/works", queue_md=f"{self.base}/QUEUE.md", catalog=f"{self.base}/c.tsv",
                     sample=[{"name": "s1", "urns": ["urn:cts:greekLit:tlg9999.tlg001"]}, {"name": "s2", "urns": ["urn:cts:greekLit:tlg9998.tlg002"]}])
        self.rows = [row(status="trial", words="3500"), row(urn="urn:cts:greekLit:tlg9998.tlg001", batch="tlg9998", rank="2", words="300000"),
                     row(urn="urn:cts:greekLit:tlg9998.tlg002", batch="tlg9998", rank="2", words="1900")]
        for r in self.rows: r["effort"] = "low" if r["status"] else ""; r["hours"] = ""

    def test_candidates_are_full_passes_then_samples_work_major(self):
        items = [(e, n, k) for e, n, _, k in Q.candidates(self.c, self.rows, {})]
        self.assertEqual(items, [("low", "tlg9998", "batch"), ("medium", "s1", "sample"), ("high", "s1", "sample"), ("medium", "s2", "sample"), ("high", "s2", "sample")])
        state = {"s1": {"medium": {"status": "trial"}, "high": {"status": "quarantine"}}}
        self.assertEqual([(e, n) for e, n, _ in Q.pending_samples(self.c, self.rows, state)], [("medium", "s2"), ("high", "s2")])
        self.rows[2]["status"] = "quarantine"                         # a quarantined row keeps its sample out until requeue
        self.assertEqual([(e, n) for e, n, _ in Q.pending_samples(self.c, self.rows, {})], [("medium", "s1"), ("high", "s1")])

    def test_deadline_skips_what_does_not_fit_and_stops_when_nothing_fits(self):
        now = time.mktime(time.strptime("2026-11-20 12:00", "%Y-%m-%d %H:%M"))
        self.c["deadline"] = "2026-11-20T15:00"                          # 3 h left
        picked, skipped = Q.pick(self.c, self.rows, {}, now)
        self.assertEqual((picked[0], picked[1]), ("medium", "s1"))        # the low batch (301,900 words, 3.02 h) does not fit; s1 medium (3,500 words, 1 h) does
        self.assertEqual(skipped[0][:2], ("tlg9998", "low")); self.assertAlmostEqual(skipped[0][2], 3.019)
        self.c["deadline"] = "2026-11-20T12:30"
        picked, skipped = Q.pick(self.c, self.rows, {}, now)
        self.assertIsNone(picked); self.assertEqual(len(skipped), 5)
        self.c["deadline"] = None
        self.assertEqual(Q.pick(self.c, self.rows, {}, now)[0][1], "tlg9998")
        self.c["deadline"] = "someday"
        with self.assertRaises(SystemExit): Q.deadline_epoch(self.c)

    def test_a_redo_is_not_held_to_the_deadline(self):
        """A batch or sample level set back with `requeue --redo` brings a served file up to date; the deadline,
        which chooses among new work, does not skip it (the 136 low rows left unstarted on 2026-11-30)."""
        now = time.mktime(time.strptime("2026-11-21 12:00", "%Y-%m-%d %H:%M"))
        self.c["deadline"] = "2026-11-20"                                 # a day past
        self.assertIsNone(Q.pick(self.c, self.rows, {}, now)[0])
        for r in self.rows[1:]: r["reason"] = Q.REDO_REASON                # as requeue --redo leaves pending rows
        picked, skipped = Q.pick(self.c, self.rows, {}, now)
        self.assertEqual((picked[0], picked[1]), ("low", "tlg9998")); self.assertEqual(skipped, [])
        for r in self.rows[1:]: r["reason"] = ""
        state = {"s1": {"medium": {"status": "redo", "hours": 1.0}}}
        picked, skipped = Q.pick(self.c, self.rows, state, now)
        self.assertEqual((picked[0], picked[1]), ("medium", "s1"))         # the redo level runs, the rest is skipped
        self.assertEqual([n for n, e, h in skipped], ["tlg9998"])

    BOOKS = ('<?xml version="1.0" encoding="UTF-8"?><TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>T</title></titleStmt>'
             '<sourceDesc><bibl>Ed.</bibl></sourceDesc></fileDesc><encodingDesc><refsDecl n="CTS">'
             '<cRefPattern n="chapter" matchPattern="(\\w+).(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n=\'$1\']/tei:div[@n=\'$2\'])"/>'
             '<cRefPattern n="book" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n=\'$1\'])"/>'
             '</refsDecl></encodingDesc></teiHeader><text><body><div type="edition" n="urn:cts:greekLit:tlg9999.tlg001.test-grc1" xml:lang="grc">'
             '<div type="textpart" subtype="book" n="1"><div type="textpart" subtype="chapter" n="1"><p>%s</p></div><div type="textpart" subtype="chapter" n="2"><p>%s</p></div></div>'
             '<div type="textpart" subtype="book" n="2"><div type="textpart" subtype="chapter" n="1"><p>%s</p></div></div>'
             '</div></body></text></TEI>')

    def split_setup(self, **entry):
        repo = tempfile.mkdtemp(); wd = f"{repo}/data/tlg9999/tlg001"; os.makedirs(wd)
        open(f"{wd}/tlg9999.tlg001.test-grc1.xml", "w").write(self.BOOKS % (GREEK, GREEK, " ".join(GREEK.split()[:30])))
        self.c["repos"]["perseus"] = repo
        self.c["sample"] = [{"name": "s3", "urns": ["urn:cts:greekLit:tlg9999.tlg001"], "split_level": 1, **entry}]
        rows = [row(status="trial", words=str(2 * len(GREEK.split()) + 30), files="tlg9999.tlg001.test-grc1.xml:1:0")]
        rows[0]["effort"] = "low"; rows[0]["hours"] = ""
        return rows

    def test_a_split_entry_runs_one_part_per_book_with_its_own_words_and_range(self):
        rows = self.split_setup(levels=["high"])
        items = Q.sample_items(self.c["sample"][0], rows, self.c)
        self.assertEqual([n for n, _ in items], ["s3-1", "s3-2"])
        self.assertEqual([int(rs[0]["greek_words"]) for _, rs in items], [2 * len(GREEK.split()), 30])
        self.assertEqual([(e, n) for e, n, _ in Q.pending_samples(self.c, rows, {})], [("high", "s3-1"), ("high", "s3-2")])   # levels override sample_passes
        w = Q.work_config("s3-2", items[1][1], self.c, "high")
        self.assertEqual(w["source"]["range"], "2"); self.assertEqual(w["queue"]["catalog_words"], 30)
        self.assertNotIn("range", Q.work_config("s1", rows, self.c, "high")["source"])
        state = {"s3-1": {"high": {"status": "trial", "hours": 1, "gate": "pass", "finished": "x"}}}
        self.assertEqual([n for _, n, _ in Q.pending_samples(self.c, rows, state)], ["s3-2"])
        Q.write_sample_state(self.c, state); txt = open(Q.samples_md(self.c, rows)).read()
        self.assertIn("| s3-1 |", txt); self.assertIn("| s3-2 |", txt)

    def test_not_before_items_wait_for_their_time_and_are_exempt_from_the_deadline(self):
        now = time.mktime(time.strptime("2026-11-19 23:00", "%Y-%m-%d %H:%M"))   # 1 h before the deadline
        self.c["deadline"] = "2026-11-20"
        self.c["sample"].append({"name": "s3", "urns": ["urn:cts:greekLit:tlg9998.tlg001"], "levels": ["high"], "not_before": "2026-11-20"})
        state = {n: {e: {"status": "trial"} for e in ("medium", "high")} for n in ("s1", "s2")}
        rows = [r for r in self.rows]; rows[0]["status"] = "trial"; rows[0]["effort"] = "low"
        picked, skipped = Q.pick(self.c, rows, state, now)
        self.assertIsNone(picked)                                           # the low batch (301,900 words, 3 h) does not fit; s3 is not due
        self.assertEqual([b for b, _, _ in skipped], ["tlg9998"])
        self.assertEqual(time.localtime(Q.waiting_until(self.c, rows, state, now)).tm_mday, 20)
        later = now + 25 * 3600                                             # 2026-11-21 00:00, past the deadline: s3 runs all the same
        picked, skipped = Q.pick(self.c, rows, state, later)
        self.assertEqual((picked[0], picked[1]), ("high", "s3")); self.assertIsNone(Q.waiting_until(self.c, rows, state, later))
        txt = open(Q.samples_md(self.c, rows)).read()
        self.assertIn("exempt (not_before)", txt)
        with self.assertRaises(SystemExit): Q.when_epoch("tomorrow", "not_before")

    def test_the_queue_waits_for_not_before_items_instead_of_exiting(self):
        self.c["deadline"] = "2026-11-20"; self.c["catalog"] = f"{self.base}/c.tsv"
        self.c["sample"] = [{"name": "s3", "urns": ["urn:cts:greekLit:tlg9999.tlg001"], "levels": ["high"], "not_before": "2999-01-01"}]
        Q.write_catalog([{**self.rows[0], "status": "trial", "effort": "low"}], self.c["catalog"])
        calls = {"n": 0}
        def stop(cfg): calls["n"] += 1; return calls["n"] > 1                 # the loop top passes once; the wait sees STOP and ends
        saved = (Q.stop_requested, Q.preflight, Q.time.sleep)
        Q.stop_requested, Q.preflight, Q.time.sleep = stop, lambda cfg, timing=False: ([], []), lambda s: None
        try: rc = Q.run_queue(self.c, once=True)
        finally: Q.stop_requested, Q.preflight, Q.time.sleep = saved
        self.assertEqual(rc, 0); self.assertIn("waiting until 2999-01-01 00:00 for the not_before item(s)", open(self.c["queue_md"]).read())

    def test_sample_order_first_puts_the_sampled_passes_before_the_full_passes(self):
        kinds = [k for e, n, rs, k in Q.candidates(self.c, self.rows, {})]
        self.assertEqual(kinds[0], "batch"); self.assertIn("sample", kinds)
        self.c["sample_order"] = "first"
        kinds = [k for e, n, rs, k in Q.candidates(self.c, self.rows, {})]
        self.assertEqual(kinds[0], "sample"); self.assertEqual(kinds[-1], "batch"); self.assertEqual(sorted(kinds), sorted([k for e, n, rs, k in Q.candidates(cfg(**{k: v for k, v in self.c.items() if k != "sample_order"}), self.rows, {})]))

    def test_stop_after_ends_the_queue_after_the_last_run_of_the_named_item(self):
        state = {}
        # a plain batch name: hit when that batch finishes
        c = cfg(stop_after=["tlg9998"]); self.assertEqual(Q.stop_after_hit(c, "tlg9998", self.rows, state), "tlg9998")
        self.assertIsNone(Q.stop_after_hit(c, "tlg9999", self.rows, state))
        # a split sample runs part by part: hit only when no part of it is pending any more
        c = cfg(stop_after=["s1"], sample_passes=["high"], sample=[{"name": "s1", "urns": ["urn:cts:greekLit:tlg9999.tlg001"], "levels": ["high"]}])
        self.assertIsNone(Q.stop_after_hit(c, "s1-1", self.rows, state))                           # s1 itself still pending
        state = {"s1": {"high": {"status": "trial"}}}
        self.assertEqual(Q.stop_after_hit(c, "s1-2", self.rows, state), "s1")
        state = {"s1": {"high": {"status": "quarantine"}}}                                        # a quarantined part counts as finished, and is named
        self.assertEqual(Q.stop_after_hit(c, "s1-2", self.rows, state), "s1"); self.assertEqual(Q.quarantined_parts(c, "s1", self.rows, state), ["s1 (high)"])
        self.assertIsNone(Q.stop_after_hit(cfg(), "s1-2", self.rows, state))                      # nothing configured
        # one part of a split sample names where to stop: after that part, whatever is still pending
        c = cfg(stop_after=["s1-1"], sample_passes=["high"], sample=[{"name": "s1", "urns": ["urn:cts:greekLit:tlg9999.tlg001"], "levels": ["high"], "split_level": 1}])
        self.assertEqual(Q.stop_after_hit(c, "s1-1", self.rows, {}), "s1-1"); self.assertIsNone(Q.stop_after_hit(c, "s1-2", self.rows, {}))
        # a whole full pass: hit when a batch of it ends and no batch of it is pending (the samples may still be)
        c = cfg(stop_after=["pass:low"], passes=["low"]); rows = [row(batch="b1", status="done"), row(batch="b2", urn="urn:cts:greekLit:tlg9998.tlg001")]
        self.assertIsNone(Q.stop_after_hit(c, "b1", rows, {}, "low"))                                   # b2 still pending
        rows[1]["status"] = "trial"; rows[1]["effort"] = "low"
        self.assertEqual(Q.stop_after_hit(c, "b2", rows, {}, "low"), "pass:low"); self.assertIsNone(Q.stop_after_hit(c, "b2", rows, {}, "high"))
        # in the loop: the finished item ends the queue with rc 0 and a QUEUE.md note
        self.c["stop_after"] = ["tlg9998"]; self.c["deadline"] = None
        Q.write_catalog(self.rows, self.c["catalog"])
        saved = (Q.preflight, Q.run_batch, Q.pick)
        Q.preflight = lambda cfg, timing=False: ([], [])
        Q.run_batch = lambda batch, rows, cfg, log, runner, effort: ("trial", "", effort, 0.1, {}, {})
        Q.pick = lambda cfg, rows, state, now=None: (("low", "tlg9998", [r for r in rows if r["batch"] == "tlg9998"], "batch"), [])
        try: rc = Q.run_queue(self.c, once=False)
        finally: Q.preflight, Q.run_batch, Q.pick = saved
        self.assertEqual(rc, 0); self.assertIn("stopped after tlg9998 (stop_after)", open(self.c["queue_md"]).read())

    def test_a_queue_with_nothing_pending_leaves_a_done_note_for_the_hand_over(self):
        self.c["deadline"] = None
        Q.write_catalog(self.rows, self.c["catalog"])
        saved = (Q.preflight, Q.pick, Q.waiting_until)
        Q.preflight = lambda cfg, timing=False: ([], [])
        Q.pick = lambda cfg, rows, state, now=None: (None, [])
        Q.waiting_until = lambda cfg, rows, state, now=None: None
        try: rc = Q.run_queue(self.c, once=False)
        finally: Q.preflight, Q.pick, Q.waiting_until = saved
        self.assertEqual(rc, 0); self.assertIn("nothing pending in any pass; the queue is done", open(self.c["queue_md"]).read())

    def test_the_refresh_is_pending_when_the_viewer_serves_another_corpus_set(self):
        c = cfg(); c["viewer"]["index"] = "scaife-viewer-oga"
        saved = (Q.docker_ok, Q.served_index, Q.subprocess.run)
        Q.docker_ok = lambda container: True; Q.served_index = lambda container: "scaife-viewer"
        Q.subprocess.run = lambda *a, **k: self.fail("no docker command may run when the served set differs")
        try: note = Q.viewer_refresh(["urn:cts:greekLit:tlg9999.tlg001.kit-eng1"], c, lambda m: None)
        finally: Q.docker_ok, Q.served_index, Q.subprocess.run = saved
        self.assertTrue(note.startswith("pending (the viewer serves index scaife-viewer, this queue's set is scaife-viewer-oga"))
        self.assertNotIn("missing from the library", note)       # run_batch quarantines only on that phrase
        # an unknown served index (no such variable in the container) is pending too: nothing is restarted or re-indexed
        saved2 = (Q.docker_ok, Q.served_index, Q.subprocess.run)
        Q.docker_ok, Q.served_index = lambda container: True, lambda container: None
        Q.subprocess.run = lambda *a, **k: self.fail("no docker command may run when the served set is unknown")
        try: note = Q.viewer_refresh([], c, lambda m: None)
        finally: Q.docker_ok, Q.served_index, Q.subprocess.run = saved2
        self.assertTrue(note.startswith("pending (the viewer serves index unknown"), note)
        # without viewer.index the served set is not asked about at all
        c["viewer"]["index"] = None
        saved3 = (Q.docker_ok, Q.served_index, Q.subprocess.run, Q.time.sleep, Q.urllib.request.urlopen)
        def boom(*a, **k): raise OSError("no viewer in the test")
        Q.docker_ok, Q.served_index = lambda container: True, lambda container: self.fail("served_index must not be called")
        Q.subprocess.run = lambda *a, **k: type("R", (), {"returncode": 1, "stderr": "", "stdout": ""})()
        Q.time.sleep, Q.urllib.request.urlopen = lambda s: None, boom
        try: note = Q.viewer_refresh([], c, lambda m: None)
        finally: Q.docker_ok, Q.served_index, Q.subprocess.run, Q.time.sleep, Q.urllib.request.urlopen = saved3
        self.assertTrue(note.startswith("refreshed ("), note)
        # served_index reads the container's environment
        class R: stdout = "FOO=1\nOPENSEARCH_INDEX_NAME=scaife-viewer-oga\n"
        Q.subprocess.run = lambda *a, **k: R()
        try: self.assertEqual(Q.served_index("scaife-viewer"), "scaife-viewer-oga")
        finally: Q.subprocess.run = saved[2]

    def test_books_the_budget_left_deferred_launch_the_backlog_build_beside_the_queue(self):
        d = tempfile.mkdtemp()
        c = cfg(); c["queue_md"] = os.path.join(d, "QUEUE.md"); c["viewer"]["pdf_out"] = "/sv-data/pdf/oga-{effort}"
        c["viewer"]["pdf_backlog"] = ["bash", "~/scaife-local/scripts/pdf-backlog.sh", "{label}", "{out}", "{urns}"]
        a = "urn:cts:greekLit:tlg9999.tlg001.kit-eng1"
        saved = (Q.docker_ok, Q.served_index, Q.subprocess.run, Q.time.sleep, Q.urllib.request.urlopen)
        Q.docker_ok, Q.time.sleep, Q.served_index = lambda container: True, lambda s: None, lambda container: None
        deferred, cmds = [7], []
        class R:
            returncode = 0; stderr = ""
            def __init__(self, cmd):
                self.stdout = (f"x\ncollected into /sv-data/pdf/oga-low: 2 built, 0 failed, 0 skipped, 1 kept, 0 removed, {deferred[0]} deferred\n" if "build_pdfs" in cmd
                               else "2026-12-22 19:00:00 [pdf-backlog] 4 container(s) building /sv-data/pdf/oga-low\n" if any("pdf-backlog.sh" in x for x in cmd) else "")
        class Body:
            def __enter__(self): return self
            def __exit__(self, *x): return False
            def read(self): return a.encode()
        Q.subprocess.run = lambda cmd, **k: (cmds.append(cmd), R(cmd))[1]
        Q.urllib.request.urlopen = lambda url, timeout=0: Body()
        try:
            note = Q.viewer_refresh([a], c, lambda m: None, "low")
            back = [cmd for cmd in cmds if any("pdf-backlog.sh" in x for x in cmd)]
            self.assertEqual(back, [["bash", os.path.expanduser("~/scaife-local/scripts/pdf-backlog.sh"), "kit-eng1", "/sv-data/pdf/oga-low", Q.exported_urns_path(c)]])
            self.assertGreater(cmds.index(back[0]), max(i for i, cmd in enumerate(cmds) if "build_pdfs" in cmd))   # after the budgeted build
            self.assertIn("7 deferred", note); self.assertIn("backlog launched for /sv-data/pdf/oga-low (2026-12-22 19:00:00 [pdf-backlog] 4 container(s)", note)
            cmds.clear(); deferred[0] = 0                                                  # nothing deferred: no backlog
            note = Q.viewer_refresh([a], c, lambda m: None, "low")
            self.assertFalse([cmd for cmd in cmds if any("pdf-backlog.sh" in x for x in cmd)]); self.assertNotIn("backlog", note)
            cmds.clear(); deferred[0] = 3; c["viewer"]["pdf_backlog"] = None               # no launcher configured: the deferred books wait for later refreshes
            note = Q.viewer_refresh([a], c, lambda m: None, "low")
            self.assertFalse([cmd for cmd in cmds if any("pdf-backlog.sh" in x for x in cmd)]); self.assertIn("3 deferred", note)
        finally:
            Q.docker_ok, Q.served_index, Q.subprocess.run, Q.time.sleep, Q.urllib.request.urlopen = saved

    def test_a_pending_refresh_is_remembered_and_rides_along_with_the_next_one_that_runs(self):
        d = tempfile.mkdtemp()
        c = cfg(); c["viewer"]["index"] = "scaife-viewer-oga"; c["queue_md"] = os.path.join(d, "QUEUE.md")
        c["viewer"]["pdf_out"] = "/sv-data/pdf/oga-{effort}"; c["export"]["label_by_effort"] = {"high": "kit-eng1-high"}
        a, b = "urn:cts:greekLit:tlg9999.tlg001.kit-eng1", "urn:cts:greekLit:tlg9998.tlg001.kit-eng1"
        saved = (Q.docker_ok, Q.served_index, Q.subprocess.run, Q.time.sleep, Q.urllib.request.urlopen)
        Q.docker_ok, Q.time.sleep = lambda container: True, lambda s: None
        try:
            # the viewer serves the other set: pending, and the edition is written down with its level
            Q.served_index = lambda container: "scaife-viewer"
            Q.subprocess.run = lambda *x, **k: self.fail("no docker command may run when the served set differs")
            note = Q.viewer_refresh([a], c, lambda m: None, "low")
            self.assertTrue(note.startswith("pending ("), note)
            self.assertEqual(json.load(open(os.path.join(d, "viewer_pending.json"))), {a: "low"})
            # the set is served when the next edition is exported: both are indexed, the PDFs of the low set are
            # brought up to date with the exact label, and the pending file is emptied once the library lists them
            Q.served_index = lambda container: "scaife-viewer-oga"
            cmds = []
            class R:
                returncode = 0; stderr = ""
                def __init__(self, cmd): self.stdout = "x\ncollected into /sv-data/pdf/oga-low: 1 built, 0 failed, 0 skipped, 1 kept, 0 removed\n" if "build_pdfs" in cmd else ""
            stdins = []
            def fake_run(cmd, **k): cmds.append(cmd); stdins.append(k.get("input")); return R(cmd)
            with open(c["queue_md"], "w") as f:                      # an earlier batch's row: its edition belongs to the set too
                f.write("| 2026-12-09 18:02 | tlg0562 | development | low | 29232 | 0.2 | 0/112 | 0 | n/a | trial | 1 file(s) into /x "
                        "(urn:cts:greekLit:tlg0562.tlg001.kit-eng1); awaiting the user's commit | refreshed (ok); 1 URN(s) in the library |\n")
            class Body:
                def __enter__(self): return self
                def __exit__(self, *x): return False
                def read(self): return f"{a} {b}".encode()
            Q.subprocess.run, Q.urllib.request.urlopen = fake_run, lambda url, timeout=0: Body()
            logs = []
            note = Q.viewer_refresh([b], c, logs.append, "low")
            self.assertIn("2 URN(s) in the library", note); self.assertIn("PDFs /sv-data/pdf/oga-low: 1 built, 0 failed, 0 skipped, 1 kept, 0 removed", note)
            self.assertNotIn("missing from the library", note)
            prefixes = [cmd[cmd.index("--urn-prefix") + 1] for cmd in cmds if "--urn-prefix" in cmd]
            self.assertEqual(prefixes, [b, a])
            builds = [cmd for cmd in cmds if "build_pdfs" in cmd]
            self.assertEqual(len(builds), 1)
            self.assertEqual(open(os.path.join(d, "exported_urns.txt")).read(), stdins[-1])   # the set, written for a backlog build beside the queue
            self.assertEqual(builds[0][-12:], ["build_pdfs", "--all-kit", "--label", "kit-eng1", "--exact", "--urns", "-", "--update", "--out", "/sv-data/pdf/oga-low",
                                               "--budget", "180"])                       # the step holds the queue: a time budget, the rest deferred
            self.assertEqual(builds[0][:5], ["docker", "exec", "-i", "-u", "scaife"])
            fed = [s for cmd, s in zip(cmds, stdins) if "build_pdfs" in cmd][0]
            self.assertEqual(fed.split(), sorted([a, b, "urn:cts:greekLit:tlg0562.tlg001.kit-eng1"]))     # the queue's editions, the batch in hand included
            self.assertTrue(any(a in m and "ride along" in m for m in logs))
            self.assertEqual(json.load(open(os.path.join(d, "viewer_pending.json"))), {})
            # an edition the library still lacks after the refresh stays owed
            class Partial(Body):
                def read(self): return a.encode()
            Q.urllib.request.urlopen = lambda url, timeout=0: Partial()
            note = Q.viewer_refresh([b], c, lambda m: None, "high")
            self.assertIn(f"missing from the library: ['{b}']", note)
            self.assertEqual(json.load(open(os.path.join(d, "viewer_pending.json"))), {b: "high"})
            # a refresh without a level (re-exports) brings every label's set up to date, each label once
            cmds.clear(); Q.urllib.request.urlopen = lambda url, timeout=0: Body()
            Q.viewer_refresh([a], c, lambda m: None)
            outs = [cmd[cmd.index("--out") + 1] for cmd in cmds if "build_pdfs" in cmd]
            self.assertEqual(outs, ["/sv-data/pdf/oga-low", "/sv-data/pdf/oga-high"])      # low and medium share the label kit-eng1
            # without pdf_out no PDF command runs
            cmds.clear(); c["viewer"]["pdf_out"] = None
            note = Q.viewer_refresh([a], c, lambda m: None, "low")
            self.assertFalse([cmd for cmd in cmds if "build_pdfs" in cmd]); self.assertNotIn("PDFs", note)
        finally:
            Q.docker_ok, Q.served_index, Q.subprocess.run, Q.time.sleep, Q.urllib.request.urlopen = saved
            shutil.rmtree(d)

    def test_pending_refreshes_are_seeded_from_the_queue_log_when_the_file_is_absent(self):
        d = tempfile.mkdtemp()
        c = cfg(); c["queue_md"] = os.path.join(d, "QUEUE.md")
        try:
            self.assertEqual(Q.pending_refresh(c), {})                      # no log yet
            with open(c["queue_md"], "w") as f:
                f.write("| date | batch | mode | level | words | hours | agreed | eval | q | status | export | viewer |\n|---|\n"
                        "| 2026-12-09 18:02 | tlg0562 | development | low | 29232 | 0.2 | 0/112 | 0 | n/a | trial | 1 file(s) into /x "
                        "(urn:cts:greekLit:tlg0562.tlg001.kit-eng1); awaiting the user's commit | pending (the viewer serves index scaife-viewer, this queue's set is scaife-viewer-oga) |\n"
                        "| 2026-12-09 19:00 | tlg0554 | development | low | 48000 | 0.5 | 0/1 | 0 | n/a | trial | 1 file(s) into /x "
                        "(urn:cts:greekLit:tlg0554.tlg001.kit-eng1) | refreshed (ok); 1 URN(s) in the library |\n")
            self.assertEqual(Q.pending_refresh(c), {"urn:cts:greekLit:tlg0562.tlg001.kit-eng1": "low"})
            Q.write_json(Q.pending_path(c), {})
            self.assertEqual(Q.pending_refresh(c), {})                      # the file, once written, is the record
        finally:
            shutil.rmtree(d)

    def test_worst_hours_uses_the_slower_pace(self):
        rows = self.rows + [row(urn="urn:cts:greekLit:tlg9997.tlg001", batch="tlg9997", rank="3", status="trial", words="200000")]
        rows[-1]["effort"] = "low"; rows[-1]["hours"] = "1.0"            # measured low pace 200,000 words/h, planning 100,000
        self.assertAlmostEqual(Q.worst_hours(self.c, rows, "low", [row(words="100000")]), 1.0)
        rows[-1]["hours"] = "4.0"                                         # measured 50,000 words/h is slower than planning
        self.assertAlmostEqual(Q.worst_hours(self.c, rows, "low", [row(words="100000")]), 2.0)

    def test_worst_hours_takes_the_slowest_finished_run_not_the_average(self):
        rows = self.rows + [row(urn="urn:cts:greekLit:tlg9997.tlg001", batch="tlg9997", rank="3", status="trial", words="900000"),
                            row(urn="urn:cts:greekLit:tlg9996.tlg001", batch="tlg9996", rank="4", status="trial", words="50000")]
        for r in rows[-2:]: r["effort"] = "low"; r["hours"] = "1.0"     # 900,000 and 50,000 words/h: average 475,000, planning 100,000, slowest 50,000
        self.assertAlmostEqual(Q.slowest_pace(rows, self.c)["low"], 50000.0)
        self.assertAlmostEqual(Q.worst_hours(self.c, rows, "low", [row(words="100000")]), 2.0)
        rows[-1]["hours"] = "0.5"                                        # a run under an hour measures fixed costs, not a pace: left out
        self.assertAlmostEqual(Q.slowest_pace(rows, self.c)["low"], 900000.0)

    def test_export_label_by_effort(self):
        self.assertEqual(Q.export_label(self.c, "medium"), "kit-eng1")
        self.c["export"]["label_by_effort"] = {"medium": "kit-eng1-medium", "high": "kit-eng1-high"}
        self.assertEqual(Q.export_label(self.c, "low"), "kit-eng1"); self.assertEqual(Q.export_label(self.c, "high"), "kit-eng1-high")

    def test_requeue_clears_a_quarantined_sample_and_stop_file_is_consumed(self):
        Q.write_catalog(self.rows, self.c["catalog"])
        Q.write_sample_state(self.c, {"s1": {"medium": {"status": "trial"}, "high": {"status": "quarantine"}}})
        self.assertEqual(Q.requeue(self.c, ["s1"]), 1)
        self.assertEqual(Q.read_sample_state(self.c), {"s1": {"medium": {"status": "trial"}}})
        self.assertFalse(Q.stop_requested(self.c))
        open(Q.stop_file(self.c), "w").write("")
        self.assertTrue(Q.stop_requested(self.c)); self.assertFalse(os.path.exists(Q.stop_file(self.c)))

    def test_requeue_redo_sets_back_a_samples_finished_levels_and_a_passed_level_gets_its_own_directory(self):
        Q.write_catalog(self.rows, self.c["catalog"])
        done = {"s1": {"medium": {"status": "trial", "hours": 2.5}, "high": {"status": "trial", "hours": 3.9}}}
        d = Q.work_dir("s1", "high", self.c); os.makedirs(d, exist_ok=True); Q.write_json(f"{d}/work.json", {"effort": "medium"})
        self.assertEqual(Q.work_dir("s1", "medium", self.c), d)                     # shared while the directory is at medium
        Q.write_json(f"{d}/work.json", {"effort": "high"})
        self.assertEqual(Q.work_dir("s1", "high", self.c), d)
        self.assertEqual(Q.work_dir("s1", "medium", self.c), d + "-medium")         # high resumed from the drafts: medium runs afresh apart
        self.assertEqual(Q.work_dir("s1", "low", self.c), d + "-low")
        Q.write_sample_state(self.c, done)
        self.assertEqual(Q.requeue(self.c, ["s1"]), 0)                            # without --redo a finished level stays
        self.assertEqual(Q.requeue(self.c, ["s1"], redo=True), 2)
        self.assertEqual(Q.requeue(self.c, ["s1"], redo=True), 0)                 # a redo is not finished: nothing more to set back
        st = Q.read_sample_state(self.c)
        self.assertEqual(st["s1"]["high"], {"status": "redo", "hours": 3.9})
        self.assertEqual(st["s1"]["medium"], {"status": "redo", "hours": 2.5})
        self.assertEqual([x[:2] for x in Q.pending_samples(self.c, self.rows, st) if x[1] == "s1"], [("medium", "s1"), ("high", "s1")])
        self.assertIsNone(Q.measured_pace(self.rows, self.c)["high"])             # a run set back is not a measurement
        # --last: the redo level runs after every other pending sample, whatever its place in the list
        Q.write_sample_state(self.c, done); self.assertEqual(Q.requeue(self.c, ["s1"], redo=True, effort="high", last=True), 1)
        st = Q.read_sample_state(self.c); self.assertEqual(st["s1"]["high"], {"status": "redo", "hours": 3.9, "last": True})
        names = [x[:2] for x in Q.pending_samples(self.c, self.rows, st)]
        self.assertEqual(names[-1], ("high", "s1")); self.assertNotEqual(names[0], ("high", "s1")); self.assertEqual(names[0], ("medium", "s2"))
        with self.assertRaises(SystemExit): Q.requeue(self.c, ["s1"], last=True)
        Q.write_sample_state(self.c, done)
        st = Q.record_sample(st, "s1", "high", "trial", "", 0.8, {})
        self.assertEqual(st["s1"]["high"]["hours"], 4.7)                           # the redo's hours add to the kept ones

    def test_requeue_redo_from_a_stage_retires_it_in_the_finished_directory_and_only_the_named_level(self):
        """After a fix to one stage's logic a finished run is set back to before that stage: the kit removes
        the stage's files in the level's work directory (kit.py retire) and the level is run again; the other
        finished levels stay when --effort names one."""
        Q.write_catalog(self.rows, self.c["catalog"])
        Q.write_sample_state(self.c, {"s1": {"medium": {"status": "trial", "hours": 2.5}, "high": {"status": "trial", "hours": 3.9}}})
        d = Q.work_dir("s1", "high", self.c); os.makedirs(d, exist_ok=True); Q.write_json(f"{d}/work.json", {"effort": "high"})
        retired = []
        with self.assertRaises(SystemExit): Q.requeue(self.c, ["s1"], stage="repair", retire=lambda w, s: retired.append((w, s)))   # --stage needs --redo
        self.assertEqual(Q.requeue(self.c, ["s1"], redo=True, stage="repair", effort="high", retire=lambda w, s: retired.append((w, s))), 1)
        self.assertEqual(retired, [(d, "repair")])
        st = Q.read_sample_state(self.c)
        self.assertEqual(st["s1"]["high"], {"status": "redo", "hours": 3.9}); self.assertEqual(st["s1"]["medium"]["status"], "trial")
        # a catalogue batch finished at low: not touched by --effort high; set back and retired without the filter
        self.assertEqual(Q.requeue(self.c, ["tlg9999"], redo=True, stage="repair", effort="high", retire=lambda w, s: retired.append((w, s))), 0)
        dl = Q.work_dir("tlg9999", "low", self.c); os.makedirs(dl, exist_ok=True); Q.write_json(f"{dl}/work.json", {"effort": "low"})
        self.assertEqual(Q.requeue(self.c, ["tlg9999"], redo=True, stage="repair", retire=lambda w, s: retired.append((w, s))), 1)
        self.assertEqual(retired[-1], (dl, "repair"))
        self.assertEqual(next(r for r in Q.read_catalog(self.c["catalog"]) if r["batch"] == "tlg9999")["status"], "")

    def test_the_gate_reference_travels_in_work_json_and_finished_runs_are_re_exported_in_place(self):
        """The exporter scores a run against the queue's reference, which work_config writes and ensure_work
        adds to a work made before it existed; `reexport` reassembles and re-exports every finished run
        (or the named ones at one level) without a model run, then refreshes the viewer once."""
        self.assertEqual(Q.work_config("s1", self.rows[:1], self.c)["queue"]["gate"], self.c["gate"])
        Q.write_catalog(self.rows, self.c["catalog"])
        d = Q.work_dir("s1", "high", self.c); os.makedirs(d, exist_ok=True)
        Q.write_json(f"{d}/work.json", {**Q.work_config("s1", self.rows[:1], self.c), "queue": {"batch": "s1"}}); Q.write_json(f"{d}/chunks.json", [])
        Q.ensure_work("s1", self.rows[:1], self.c, lambda m: None, "high")
        self.assertEqual(Q.read_json(f"{d}/work.json")["queue"]["gate"], self.c["gate"])
        Q.write_sample_state(self.c, {"s1": {"medium": {"status": "trial"}, "high": {"status": "trial"}}, "s2": {"high": {"status": "quarantine"}}})
        dl = Q.work_dir("tlg9999", "low", self.c); os.makedirs(dl, exist_ok=True); Q.write_json(f"{dl}/work.json", {}); Q.write_json(f"{dl}/chunks.json", [])
        runs = [(n, e) for n, e, _ in Q.finished_runs(self.c, self.rows)]
        self.assertEqual(runs, [("tlg9999", "low"), ("s1", "medium"), ("s1", "high")])   # the quarantined level is not finished
        cmds, refreshed = [], []
        def runner(cmd, out):
            cmds.append((cmd[2], cmd[4], cmd[cmd.index("--label") + 1] if "--label" in cmd else None))
            if cmd[2] == "export": os.makedirs(f"{cmd[4]}/export", exist_ok=True); open(f"{cmd[4]}/export/tlg9999.tlg001.{cmd[-1]}.xml", "w").write("<TEI/>")
            return 0
        n = Q.reexport(self.c, effort="high", runner=runner, log=lambda m: None, refresh=lambda urns, cfg, log: refreshed.append(urns) or "ok")
        self.assertEqual(n, 1); self.assertEqual(cmds, [("assemble", d, None), ("export", d, Q.export_label(self.c, "high"))])
        self.assertEqual(refreshed, [[f"urn:cts:greekLit:tlg9999.tlg001.{Q.export_label(self.c, 'high')}"]])
        n = Q.reexport(self.c, runner=runner, log=lambda m: None, refresh=lambda urns, cfg, log: "ok")   # everything finished: the medium level has no directory of its own
        self.assertEqual(n, 2); self.assertEqual([c[0] for c in cmds[2:]], ["assemble", "export", "assemble", "export"])
        self.assertEqual(Q.read_json(f"{dl}/work.json")["queue"]["gate"], self.c["gate"])    # an older work gets the reference before its re-export
        # deferred: no refresh call; the URNs wait in the pending file with their levels for the queue's next refresh
        n = Q.reexport(self.c, runner=runner, log=lambda m: None, refresh=lambda urns, cfg, log: refreshed.append("called") or "ok", defer=True)
        self.assertEqual(n, 2); self.assertNotIn("called", refreshed)
        pend = Q.read_json(Q.pending_path(self.c))
        self.assertEqual(pend, {f"urn:cts:greekLit:tlg9999.tlg001.{Q.export_label(self.c, 'low')}": "low",
                                f"urn:cts:greekLit:tlg9999.tlg001.{Q.export_label(self.c, 'high')}": "high"})

    def test_audit_reads_finished_reviewed_runs_once_regates_them_and_reference_sets_the_gate(self):
        """`audit`: every finished run above low without a reading of its current text gets `kit.py retest`,
        assemble and export, its gate verdict in the sample state is redone on the reading, the viewer is
        refreshed once; a run whose reading is current is left alone unless named; STOP ends it between works.
        `reference` turns the reference run's reading into the gate's rate, basis "independent"."""
        self.c["_path"] = f"{self.base}/queue.json"; Q.write_json(self.c["_path"], {"gate": dict(self.c["gate"])})
        Q.write_catalog(self.rows, self.c["catalog"])
        Q.write_sample_state(self.c, {"s1": {"medium": {"status": "trial", "gate": "pass", "hours": 1.0}, "high": {"status": "trial", "gate": "pass", "hours": 2.0}}})
        dirs = {}
        for e in ("high", "medium"):                                             # high first: the shared directory is high's, medium then gets its own
            d = dirs[e] = Q.work_dir("s1", e, self.c); os.makedirs(f"{d}/out", exist_ok=True)
            Q.write_json(f"{d}/work.json", {**Q.work_config("s1", self.rows[:1], self.c, e), "queue": {"batch": "s1"}})
            Q.write_json(f"{d}/chunks.json", [{"id": "U000.000", "words": 1000}])
            Q.write_json(f"{d}/out/quality.json", {"final_sha": "abc", "reviewers": 3})
        reading = lambda n: {"chunks": 1, "source_words": 1000, "reviewers": 3, "final_sha": "abc", "agreed": {"first": 0, "second": 1, "matched": 0},
                             "all_reviewers": {"first": 0, "second": n, "matched": 0}, "passed": {"first": 1, "second": 0}}
        Q.write_json(f"{dirs['medium']}/out/retest.json", reading(0))           # the medium run already has a reading of its current text
        cmds, refreshed = [], []
        def runner(cmd, out):
            cmds.append((cmd[2], cmd[4]))
            if cmd[2] == "retest": Q.write_json(f"{cmd[4]}/out/retest.json", reading(2))
            if cmd[2] == "export": os.makedirs(f"{cmd[4]}/export", exist_ok=True); open(f"{cmd[4]}/export/tlg9999.tlg001.{cmd[-1]}.xml", "w").write("<TEI/>")
            return 0
        n = Q.audit(self.c, runner=runner, log=lambda m: None, refresh=lambda urns, cfg, log: refreshed.append(urns) or "ok")
        self.assertEqual(n, 1); self.assertEqual(cmds, [("retest", dirs["high"]), ("assemble", dirs["high"]), ("export", dirs["high"])])   # the low batch and the read medium run are left alone
        self.assertEqual(len(refreshed), 1)
        st = Q.read_sample_state(self.c)["s1"]
        self.assertEqual(st["high"]["gate"], "FAIL"); self.assertIn("no draft comparison", st["high"]["note"]); self.assertGreaterEqual(st["high"]["hours"], 2.0)
        self.assertEqual(st["medium"]["gate"], "pass")                             # untouched
        self.assertIn("| independent reading: open issues agreed by all reviewers | 2 |", Q.read_text(f"{dirs['high']}/RESULTS.md"))
        with self.assertRaises(SystemExit): Q.set_reference(self.c, self.base)   # no reading there
        with self.assertRaises(SystemExit): Q.set_reference(self.c, dirs["medium"])   # a zero rate is no reference
        g = Q.set_reference(self.c, dirs["high"])
        self.assertEqual((g["open_33_per_1000_words"], g["basis"]), (2.0, "independent")); self.assertIn(dirs["high"], g["reference"])
        self.assertEqual(Q.read_json(self.c["_path"])["gate"]["basis"], "independent"); self.assertEqual(self.c["gate"]["open_33_per_1000_words"], 2.0)
        self.assertEqual(Q.read_json(f"{dirs['high']}/work.json")["queue"]["gate"], g)   # the reference run scores against itself
        n = Q.audit(self.c, names=["s1"], effort="medium", runner=runner, log=lambda m: None, refresh=lambda urns, cfg, log: "ok")   # named: read again although current
        self.assertEqual(n, 1); self.assertEqual(cmds[3], ("retest", dirs["medium"]))
        self.assertEqual(Q.read_sample_state(self.c)["s1"]["medium"]["gate"], "FAIL")   # 2 per 1,000 against the reference 2.0 passes the rate; EVAL.md is missing
        open(Q.stop_file(self.c), "w").write("")
        self.assertEqual(Q.audit(self.c, names=["s1"], runner=runner, log=lambda m: None, refresh=lambda *a: "ok"), 0)   # STOP: nothing read, the file consumed
        self.assertFalse(os.path.exists(Q.stop_file(self.c)))

    def test_samples_md_is_the_current_state_of_the_matrix(self):
        Q.write_catalog(self.rows, self.c["catalog"])
        st = Q.record_sample({}, "s1", "medium", "trial", "", 1.0, {})
        st = Q.record_sample(st, "s1", "high", "trial", "open 3/3 issues 0.9 per 1,000 words (reference 0.05)", 2.0, {})
        self.assertEqual((st["s1"]["medium"]["gate"], st["s1"]["high"]["gate"]), ("pass", "FAIL"))
        Q.write_sample_state(self.c, st)
        p = Q.samples_md(self.c, self.rows); md = Q.read_text(p)
        self.assertTrue(p.endswith("SAMPLES.md"))
        self.assertIn("| s1 |  | 3,500 | medium | trial | pass | 1.0 | 3,500 |", md)
        self.assertIn("| high | trial | FAIL | 2.0 | 1,750 |", md)
        self.assertIn("| s2 |  | 1,900 | medium | pending |  |  |  |", md)
        for k in ("medium", "high"): del st["s1"][k]["gate"]                       # records written before the gate field: the note decides
        Q.write_sample_state(self.c, st); old = Q.read_text(Q.samples_md(self.c, self.rows))
        self.assertIn("| medium | trial | pass |", old); self.assertIn("| high | trial | FAIL |", old)
        Q.write_sample_state(self.c, st)
        pending = md.split("## Pending")[1]
        self.assertIn("| s2 | medium |", pending); self.assertIn("| s2 | high |", pending); self.assertIn("| yes |", pending); self.assertNotIn("| no:", pending)
        self.c["deadline"] = "2000-01-01"
        self.assertIn("| no: skipped", Q.read_text(Q.samples_md(self.c, self.rows)))

    def test_edited_code_is_noticed_once_it_compiles_and_own_lock_is_not_another_queue(self):
        d = tempfile.mkdtemp(); f = f"{d}/m.py"; open(f, "w").write("x = 1\n")
        stamp = Q.code_stamp([f])
        self.assertEqual(Q.code_changed(stamp), ([], []))                      # untouched
        open(f, "w").write("x = (\n"); os.utime(f, (1, 1))
        self.assertEqual(Q.code_changed(stamp), ([], [f]))                     # a half-saved edit: run on
        open(f, "w").write("x = 2\n"); os.utime(f, (2, 2))
        self.assertEqual(Q.code_changed(stamp), ([f], []))                     # a complete edit: restart in place
        self.assertEqual(sorted(os.path.basename(k) for k in Q.CODE), ["kit.py", "runqueue.py", "util.py"])
        self.c["queue_md"] = f"{d}/QUEUE.md"
        open(f"{d}/queue.lock", "w").write(str(os.getpid()))
        self.assertTrue(Q.lock(self.c).endswith("queue.lock"))                 # our own PID after a restart in place
        open(f"{d}/queue.lock", "w").write(str(os.getppid()))                  # another live process of ours
        with self.assertRaises(SystemExit): Q.lock(self.c)
        os.remove(f"{d}/queue.lock")

    def test_finished_sampled_runs_count_in_the_measured_pace(self):
        """A sampled medium or high run is the only measurement of those levels before any full pass runs
        them: its hours and words replace the planning figure; a quarantined level does not count."""
        rows = [row(batch="a", words="4000", rank="1"), row(urn="urn:cts:greekLit:tlg9999.tlg002", batch="b", words="1000", rank="2")]
        c = cfg(); c["queue_md"] = tempfile.mkdtemp() + "/QUEUE.md"
        c["sample"] = [{"name": "s1", "urns": [rows[0]["urn"]]}, {"name": "s2", "urns": [rows[1]["urn"]]}]
        Q.write_sample_state(c, {"s1": {"medium": {"status": "trial", "hours": 2.0}, "high": {"status": "quarantine", "hours": 1.0}},
                                 "s2": {"medium": {"status": "trial", "hours": 1.0}}})
        m = Q.measured_pace(rows, c)
        self.assertEqual((m["low"], m["medium"], m["high"]), (None, 5000 / 3, None))
        self.assertEqual(Q.pace(c, rows)[1], {"low": "planning", "medium": "measured", "high": "planning"})

    def test_a_finished_levels_reports_are_kept_when_a_higher_level_resumes(self):
        """Medium and high share a work directory and the high run rewrites out/ and RESULTS.md; the
        medium reports are kept under levels/medium/ for the comparison, the shared drafts are not copied."""
        base = tempfile.mkdtemp(); c = cfg(works_dir=f"{base}/works"); rows = [row()]
        d, e = Q.ensure_work("tlg9999", rows, c, lambda m: None, "medium"); self.assertEqual(e, "medium")
        os.makedirs(f"{d}/out"); open(f"{d}/RESULTS.md", "w").write("medium results"); dump(f"{d}/chunks.json", [])
        open(f"{d}/out/QUALITY_REPORT.md", "w").write("q"); open(f"{d}/out/draft_a.md", "w").write("a")
        logs = []
        d2, e2 = Q.ensure_work("tlg9999", rows, c, logs.append, "high")
        self.assertEqual((d2, e2), (d, "high")); self.assertTrue(any("kept in" in m for m in logs))
        self.assertEqual(open(f"{d}/levels/medium/RESULTS.md").read(), "medium results")
        self.assertEqual(sorted(os.listdir(f"{d}/levels/medium/out")), ["QUALITY_REPORT.md"])
        d3, e3 = Q.ensure_work("tlg9999", rows, c, lambda m: None, "high")       # a resume at the same level keeps nothing new
        self.assertEqual(e3, "high"); self.assertEqual(os.listdir(f"{d}/levels"), ["medium"])

    def test_estimate_lists_sampled_passes(self):
        Q.write_catalog(self.rows, self.c["catalog"])
        p, hours = Q.estimate(self.c, self.rows)
        text = open(p).read()
        self.assertIn("sampled passes medium, high: 4 run(s) pending", text); self.assertIn("| s1 | medium | 1 | 3,500 | 1.0 | 1.0 |", text)
        self.assertAlmostEqual(hours, 3.019 + 1.0 + 3500 / 1900 + 1900 / 3500 + 1900 / 1900, places=3)   # the low batch, then s1 and s2 at medium and high
        line = Q.queue_eta({**self.c, "deadline": "2026-11-22"}, self.rows, "low", self.rows[1:2])
        self.assertIn("deadline 2026-11-22", line)


class TestTaggedForeignWordsAndSplitBatches(unittest.TestCase):
    """The Greek Anthology (tlg7000): Perseus writes a Latin ascription (`docAuthor xml:lang="lat"`) above
    every epigram, 6% of the words of a unit; words the encoder tagged as another language are deliberate,
    not a leaking apparatus, so the Latin-share check leaves them out. Porphyry (tlg2034): one edition of
    six carries its apparatus in the text; the batch quarantines that work alone and runs the other five."""

    def test_tagged_foreign_words_are_not_a_latin_leak(self):
        import sources
        self.assertEqual(Q.LATIN_WORD.pattern, sources.LATIN_WORD.pattern)
        latin = " Anonymi Epigrammatici Gregorius Nazianzenus Diogenes Laertius"
        us = units(); us[0]["blocks"] = [["p", GREEK + latin, "1.1"]]
        rows = [row(words=str(greek_words(us)))]
        self.assertTrue(any("Latin-script" in r for r in Q.input_checks(us, rows, cfg())))
        us[0]["blocks"] = [["p", GREEK + latin, "1.1", 6]]                   # the adapter counted them as tagged
        self.assertEqual(Q.input_checks(us, rows, cfg()), [])
        us[0]["blocks"] = [["p", GREEK + latin + " om. codd. del. cod. corr.", "1.1", 6]]   # an apparatus beside them still counts
        self.assertTrue(any("Latin-script" in r or "apparatus" in r for r in Q.input_checks(us, rows, cfg())))
        us[0]["blocks"] = [["p", "Eustathius in Iliadem 4. 17", "2"], ["p", GREEK, "2"]]      # the editor's source reference above a short Life of Homer
        self.assertTrue(any("digit" in r for r in Q.input_checks(us, rows, cfg())))
        us[0]["blocks"] = [["p", "Eustathius in Iliadem 4. 17", "2", 3], ["p", GREEK, "2"]]   # tagged throughout: neither its words nor its digits count
        self.assertEqual(Q.input_checks(us, rows, cfg()), [])

    def test_failing_works_by_unit_and_edition(self):
        rows = [row(urn="urn:cts:greekLit:tlg2034.tlg002"), row(urn="urn:cts:greekLit:tlg2034.tlg015")]
        us = [{"id": "U000", "source": "urn:cts:greekLit:tlg2034.tlg002.1st1K-grc1:1", "blocks": []},
              {"id": "U014", "source": "urn:cts:greekLit:tlg2034.tlg015.1st1K-grc1:1", "blocks": []},
              {"id": "U020", "source": "urn:cts:greekLit:tlg2034.tlg015.1st1K-grc1", "blocks": []}]
        per, general = Q.failing_works(us, rows, ["U014: 3.6% digit runs", "U020: 5.5% digit runs",
                                                 "urn:cts:greekLit:tlg2034.tlg015.1st1K-grc1: only 37 Greek words",
                                                 "Greek word count 100 differs from the catalogue's 200 by more than 2%", "U099: duplicate unit"])
        self.assertEqual(list(per), ["urn:cts:greekLit:tlg2034.tlg015"]); self.assertEqual(len(per["urn:cts:greekLit:tlg2034.tlg015"]), 3)
        self.assertEqual(general, ["Greek word count 100 differs from the catalogue's 200 by more than 2%", "U099: duplicate unit"])

    def test_a_work_runs_without_the_edition_file_that_fails_the_checks(self):
        """A work in two edition files, one failing the input checks (a testimonia file with the editor's Latin,
        found 2026-11-12 on an Aristotle row): the file is left out, its words come off the row's count, the
        work goes on with the other file and the row says so; a work in one file, or failing in both, is
        quarantined whole as before."""
        base = tempfile.mkdtemp(); clone = f"{base}/clone"; os.makedirs(f"{clone}/data/tlg9999/tlg001")
        sha12 = hashlib.sha256(b"x").hexdigest()[:12]
        for lab in ("perseus-grc1", "perseus-grc2"): open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.{lab}.xml", "w").write("x")
        c = cfg(works_dir=f"{base}/works", queue_md=f"{base}/QUEUE.md", catalog=f"{base}/c.tsv"); c["repos"]["perseus"] = clone
        c["viewer"]["enabled"] = False; c["export"]["on_gate_fail"] = "skip"
        n = greek_words(units(n=1))
        rows = [row(words=str(2 * n), files=f"tlg9999.tlg001.perseus-grc1.xml:{n}:{sha12};tlg9999.tlg001.perseus-grc2.xml:{n}:{sha12}")]
        work = f"{base}/works/tlg9999-low"; steps = []
        def runner(cmd, out):
            steps.append(cmd[2])
            if cmd[2] == "fetch":
                urns = json.load(open(f"{work}/work.json"))["source"]["urns"]; us = []
                for i, u in enumerate(urns):
                    bad = " om. codd. del." if u.endswith("grc2") else ""
                    us.append({"id": f"U{i:03d}", "source": f"{u}:1", "title": None, "blocks": [["p", f"{NUM[i]} {GREEK}{bad}", "1"]]})
                dump(f"{work}/src/units.json", us)
            if cmd[2] == "chunk": dump(f"{work}/chunks.json", [{"id": "U000.000", "words": n}])
            if cmd[2] == "all": os.makedirs(f"{work}/out", exist_ok=True); open(f"{work}/out/QUALITY_REPORT.md", "w").write(QR)
            if cmd[2] == "export": os.makedirs(f"{work}/export", exist_ok=True); open(f"{work}/export/tlg9999.tlg001.kit-eng1.xml", "w").write("<TEI/>")
            return 0
        logs = []
        status, note, effort, hours, split, left_out = Q.run_batch("tlg9999", rows, c, logs.append, runner, "low")
        self.assertEqual((status, split), ("trial", {}), note)
        self.assertEqual(list(left_out), ["urn:cts:greekLit:tlg9999.tlg001"])
        self.assertIn("perseus-grc2", left_out["urn:cts:greekLit:tlg9999.tlg001"]); self.assertIn("apparatus", left_out["urn:cts:greekLit:tlg9999.tlg001"])
        self.assertEqual(steps, ["fetch", "fetch", "chunk", "all", "export"])
        wj = json.load(open(f"{work}/work.json"))
        self.assertEqual(wj["source"]["urns"], ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc1"]); self.assertEqual(wj["queue"]["catalog_words"], n)
        self.assertTrue(any("left out" in l for l in logs))
        self.assertEqual(rows[0]["files"].count(";"), 1)                                   # the catalogue row itself keeps both files
        # one file only, or both files failing: the work is quarantined whole
        self.assertEqual(Q.failing_editions([], [row()], {"urn:cts:greekLit:tlg9999.tlg001": ["U000: x"]}), {})
        us = [{"id": "U000", "source": "urn:cts:greekLit:tlg9999.tlg001.perseus-grc1:1"}, {"id": "U001", "source": "urn:cts:greekLit:tlg9999.tlg001.perseus-grc2:1"}]
        self.assertEqual(Q.failing_editions(us, rows, {"urn:cts:greekLit:tlg9999.tlg001": ["U000: x", "U001: y"]}), {})
        self.assertEqual(Q.failing_editions(us, rows, {"urn:cts:greekLit:tlg9999.tlg001": ["U001: y", "urn:cts:greekLit:tlg9999.tlg001.perseus-grc2: only 3 Greek words"]}),
                         {"urn:cts:greekLit:tlg9999.tlg001": (["urn:cts:greekLit:tlg9999.tlg001.perseus-grc2"], ["U001: y", "urn:cts:greekLit:tlg9999.tlg001.perseus-grc2: only 3 Greek words"])})
        r2 = Q.without_editions(rows[0], {"urn:cts:greekLit:tlg9999.tlg001.perseus-grc2"})
        self.assertEqual((r2["greek_words"], r2["files"]), (str(n), f"tlg9999.tlg001.perseus-grc1.xml:{n}:{sha12}"))

    def test_a_work_whose_only_file_fails_the_checks_runs_with_the_catalogues_alternative_edition(self):
        """The catalogue keeps the longest of alternative editions and lists the others (`alternatives`); when
        the one kept fails the input checks (Crusius' Babrius: the editor's Latin commentary in the text,
        2026-12-11) the work runs with the next one instead of being quarantined, the row says which edition
        and why, and the catalogue row keeps its own choice; with no alternative left it is quarantined."""
        base = tempfile.mkdtemp(); clone = f"{base}/clone"; os.makedirs(f"{clone}/data/tlg9999/tlg001")
        sha12 = hashlib.sha256(b"x").hexdigest()[:12]
        for lab in ("perseus-grc1", "perseus-grc2"): open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.{lab}.xml", "w").write("x")
        c = cfg(works_dir=f"{base}/works", queue_md=f"{base}/QUEUE.md", catalog=f"{base}/c.tsv"); c["repos"]["perseus"] = clone
        c["viewer"]["enabled"] = False; c["export"]["on_gate_fail"] = "skip"
        n = greek_words(units(n=1))
        rows = [{**row(words=str(n), files=f"tlg9999.tlg001.perseus-grc2.xml:{n}:{sha12}"), "alternatives": f"tlg9999.tlg001.perseus-grc1.xml:{n}:{sha12}"}]
        work = f"{base}/works/tlg9999-low"; steps = []
        def runner(cmd, out):
            steps.append(cmd[2])
            if cmd[2] == "fetch":
                urns = json.load(open(f"{work}/work.json"))["source"]["urns"]; us = []
                for i, u in enumerate(urns):
                    bad = " om. codd. del." if u.endswith("grc2") else ""
                    us.append({"id": f"U{i:03d}", "source": f"{u}:1", "title": None, "blocks": [["p", f"{NUM[i]} {GREEK}{bad}", "1"]]})
                dump(f"{work}/src/units.json", us)
            if cmd[2] == "chunk": dump(f"{work}/chunks.json", [{"id": "U000.000", "words": n}])
            if cmd[2] == "all": os.makedirs(f"{work}/out", exist_ok=True); open(f"{work}/out/QUALITY_REPORT.md", "w").write(QR)
            if cmd[2] == "export": os.makedirs(f"{work}/export", exist_ok=True); open(f"{work}/export/tlg9999.tlg001.kit-eng1.xml", "w").write("<TEI/>")
            return 0
        logs = []
        status, note, effort, hours, split, left_out = Q.run_batch("tlg9999", rows, c, logs.append, runner, "low")
        self.assertEqual((status, split), ("trial", {}), note)
        why = left_out["urn:cts:greekLit:tlg9999.tlg001"]
        self.assertIn("perseus-grc1 in place of perseus-grc2", why); self.assertIn("apparatus", why)
        self.assertEqual(steps, ["fetch", "fetch", "chunk", "all", "export"])
        wj = json.load(open(f"{work}/work.json"))
        self.assertEqual(wj["source"]["urns"], ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc1"]); self.assertEqual(wj["queue"]["catalog_words"], n)
        self.assertTrue(any("alternative" in l for l in logs))
        self.assertEqual(rows[0]["files"], f"tlg9999.tlg001.perseus-grc2.xml:{n}:{sha12}")          # the catalogue row keeps its choice
        # a redo of the finished work (title, repair) runs with the edition the earlier run took: the row is checked
        # against that edition's count and file, not the catalogue's choice (Babrius, 2026-12-19), and fetches once
        steps.clear()
        status, note, effort, hours, split, left_out = Q.run_batch("tlg9999", rows, c, logs.append, runner, "low")
        self.assertEqual((status, split), ("trial", {}), note)
        self.assertEqual(steps, ["fetch", "chunk", "all", "export"])
        self.assertIn("perseus-grc1 in place of perseus-grc2, taken in an earlier run", left_out["urn:cts:greekLit:tlg9999.tlg001"])
        r1, notes = Q.rows_as_run(rows, ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc1"])
        self.assertEqual((r1[0]["files"], r1[0]["greek_words"], list(notes)), (f"tlg9999.tlg001.perseus-grc1.xml:{n}:{sha12}", str(n), ["urn:cts:greekLit:tlg9999.tlg001"]))
        self.assertEqual(Q.rows_as_run(rows, ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc2"]), (rows, {}))   # the work runs with the catalogue's file
        self.assertEqual(Q.rows_as_run(rows, []), (rows, {}))                                                   # a new work: no edition yet
        self.assertEqual(Q.rows_as_run(rows, ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc3"]), (rows, {}))   # an edition the catalogue lists nowhere: the row as it is
        # the alternatives are taken in order and run out: then the work is quarantined as before
        r = Q.with_alternative({**row(), "alternatives": "tlg9999.tlg001.perseus-grc1.xml:10:a;tlg9999.tlg001.perseus-grc3.xml:5:b"})
        self.assertEqual((r["files"], r["greek_words"], r["alternatives"]), ("tlg9999.tlg001.perseus-grc1.xml:10:a", "10", "tlg9999.tlg001.perseus-grc3.xml:5:b"))
        self.assertEqual(Q.with_alternative(r)["alternatives"], ""); self.assertIsNone(Q.with_alternative(Q.with_alternative(r)))
        self.assertIsNone(Q.with_alternative(row()))
        import shutil; shutil.rmtree(work)
        rows = [{**row(words=str(n), files=f"tlg9999.tlg001.perseus-grc2.xml:{n}:{sha12}"), "alternatives": ""}]
        status, note, *_ = Q.run_batch("tlg9999", rows, c, logs.append, runner, "low")
        self.assertEqual(status, "quarantine"); self.assertIn("input checks", note)

    def test_a_batch_runs_without_the_works_that_fail_the_checks_and_takes_them_back_when_requeued(self):
        base = tempfile.mkdtemp(); clone = f"{base}/clone"; os.makedirs(f"{clone}/data/tlg9999/tlg001"); os.makedirs(f"{clone}/data/tlg9999/tlg002")
        sha12 = hashlib.sha256(b"x").hexdigest()[:12]
        for wk in ("tlg001", "tlg002"): open(f"{clone}/data/tlg9999/{wk}/tlg9999.{wk}.perseus-grc2.xml", "w").write("x")
        c = cfg(works_dir=f"{base}/works", queue_md=f"{base}/QUEUE.md", catalog=f"{base}/c.tsv"); c["repos"]["perseus"] = clone
        c["viewer"]["enabled"] = False; c["export"]["on_gate_fail"] = "skip"
        n = greek_words(units(n=1))
        rows = [row(urn=f"urn:cts:greekLit:tlg9999.{wk}", words=str(n), files=f"tlg9999.{wk}.perseus-grc2.xml:{n}:{sha12}", title=wk) for wk in ("tlg001", "tlg002")]
        Q.write_catalog(rows, c["catalog"])
        work = f"{base}/works/tlg9999-low"; steps = []
        def runner(cmd, out):
            steps.append(cmd[2])
            if cmd[2] == "fetch":                                              # units follow the work's source, one per edition, in its order
                urns = json.load(open(f"{work}/work.json"))["source"]["urns"]; us = []
                for i, u in enumerate(urns):
                    bad = " om. codd. del." if u.startswith("urn:cts:greekLit:tlg9999.tlg002") else ""
                    us.append({"id": f"U{i:03d}", "source": f"{u}:1", "title": None, "blocks": [["p", f"{NUM[i]} {GREEK}{bad}", "1"]]})
                dump(f"{work}/src/units.json", us)
            if cmd[2] == "chunk": dump(f"{work}/chunks.json", [{"id": "U000.000", "words": n}])
            if cmd[2] == "all": os.makedirs(f"{work}/out", exist_ok=True); open(f"{work}/out/QUALITY_REPORT.md", "w").write(QR)
            if cmd[2] == "export": os.makedirs(f"{work}/export", exist_ok=True); open(f"{work}/export/tlg9999.tlg001.kit-eng1.xml", "w").write("<TEI/>")
            return 0
        logs = []
        status, note, effort, hours, split, left_out = Q.run_batch("tlg9999", rows, c, logs.append, runner, "low")
        self.assertEqual((status, effort), ("trial", "low"), note)
        self.assertEqual(list(split), ["urn:cts:greekLit:tlg9999.tlg002"]); self.assertIn("apparatus", split["urn:cts:greekLit:tlg9999.tlg002"])
        self.assertEqual(steps, ["fetch", "fetch", "chunk", "all", "export"])        # fetched again without the failing work
        wj = json.load(open(f"{work}/work.json"))
        self.assertEqual(wj["source"]["urns"], ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc2"]); self.assertEqual(wj["title"], "tlg001"); self.assertEqual(wj["queue"]["catalog_words"], n)
        self.assertTrue(any("quarantined on their own" in l for l in logs))
        # the queue's bookkeeping: the kept work finished, the failing one quarantined; the batch is held until requeued
        Q.set_status(rows, "tlg9999", status, note, effort, hours, urns=[r["urn"] for r in rows if r["urn"] not in split])
        for urn, why in split.items(): Q.set_status(rows, "tlg9999", "quarantine", why, urns=[urn])
        self.assertEqual([r["status"] for r in rows], ["trial", "quarantine"]); self.assertEqual(rows[1]["reason"], split[rows[1]["urn"]]); self.assertEqual(rows[0]["effort"], "low")
        self.assertEqual(Q.pending_batches(rows, "low"), [])
        # requeued (the cause fixed): the batch is pending again for the low pass and the resumed work appends the returning edition
        Q.write_catalog(rows, c["catalog"]); Q.requeue(c, ["tlg9999"]); rows = Q.read_catalog(c["catalog"])
        self.assertEqual([r["status"] for r in rows], ["trial", ""]); self.assertIsNone(Q.finished_level(rows))
        self.assertEqual([b for b, _ in Q.pending_batches(rows, "low")], ["tlg9999"])
        d, e = Q.ensure_work("tlg9999", rows, c, logs.append, "low")
        self.assertEqual(json.load(open(f"{d}/work.json"))["source"]["urns"], ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc2", "urn:cts:greekLit:tlg9999.tlg002.perseus-grc2"])
        self.assertTrue(any("appended to its source" in l for l in logs))
        # the catalogue gives the second work to another batch: the resumed work drops it, so the words it fetches are the words of this batch's rows
        d, e = Q.ensure_work("tlg9999", [rows[0]], c, logs.append, "low")
        self.assertEqual(json.load(open(f"{d}/work.json"))["source"]["urns"], ["urn:cts:greekLit:tlg9999.tlg001.perseus-grc2"])
        self.assertTrue(any("no longer lists for this batch are dropped from its source" in l for l in logs))
        # a batch whose every work fails, or that fails as a whole, is quarantined whole as before
        rows_all_bad = [rows[1]]
        status, note, *_ = Q.run_batch("tlg9999", rows_all_bad, c, lambda m: None, runner, "low")
        self.assertEqual(status, "quarantine"); self.assertIn("apparatus", note)


class FinishedLevelTests(unittest.TestCase):
    def test_a_batch_whose_first_row_is_quarantined_is_finished_at_its_finished_rows_level(self):
        rows = [{"batch": "b", "wave": "8", "rank": "1", "status": "quarantine", "effort": "", "reason": "input checks: U002: 2.2% digit runs", "greek_words": "1"},
                {"batch": "b", "wave": "8", "rank": "1", "status": "trial", "effort": "low", "greek_words": "1"}]
        self.assertEqual(Q.finished_level(rows), "low")      # not "high": the quarantined row carries no level
        self.assertEqual(Q.finished_level(rows[::-1]), "low")
        c = cfg(passes=["low", "medium", "high"]); c["queue_md"] = tempfile.mkdtemp() + "/QUEUE.md"; c["sample"] = []
        self.assertEqual([b for b, e, rs in Q.finished_runs(c, rows, effort="low")], ["b"])
        self.assertEqual([b for b, rs in Q.pending_batches(rows, "medium", "development")], [])   # the quarantined row keeps the batch out of a higher pass until a requeue


class PassReposTests(unittest.TestCase):
    def test_a_pass_limited_to_repositories_runs_their_batches_only(self):
        rows = [{"batch": "p", "wave": "1", "rank": "1", "repo": "perseus", "status": "trial", "effort": "low", "greek_words": "1"},
                {"batch": "f", "wave": "1", "rank": "2", "repo": "first1k", "status": "trial", "effort": "low", "greek_words": "1"},
                {"batch": "n", "wave": "1", "rank": "3", "repo": "pta", "status": "", "effort": "", "greek_words": "1"}]
        self.assertEqual([b for b, _ in Q.pending_batches(rows, "high")], ["p", "f", "n"])
        self.assertEqual([b for b, _ in Q.pending_batches(rows, "high", repos={"perseus"})], ["p"])
        self.assertEqual(Q.pass_repos({"pass_repos": {"high": ["perseus"]}}, "high"), {"perseus"})
        self.assertEqual(Q.pass_repos({"pass_repos": {"high": ["perseus"]}}, "low"), set())
        self.assertEqual(Q.pass_repos({}, "high"), set())

    def test_a_pass_skips_a_batch_whose_works_a_sample_run_finished_at_that_level(self):
        rows = [{"urn": "urn:cts:greekLit:tlg0562.tlg001", "batch": "p", "wave": "1", "rank": "1", "repo": "perseus", "status": "trial", "effort": "low", "greek_words": "10"},
                {"urn": "urn:cts:greekLit:tlg0003.tlg001", "batch": "q", "wave": "1", "rank": "2", "repo": "perseus", "status": "trial", "effort": "low", "greek_words": "10"}]
        c = cfg(passes=["low", "high"]); c["queue_md"] = tempfile.mkdtemp() + "/QUEUE.md"
        c["sample"] = [{"name": "meditations", "urns": ["urn:cts:greekLit:tlg0562.tlg001"], "levels": ["medium", "high"]},
                       {"name": "thucydides", "urns": ["urn:cts:greekLit:tlg0003.tlg001"], "levels": ["medium"]}]
        Q.write_sample_state(c, {"meditations": {"medium": {"status": "trial"}, "high": {"status": "trial"}}, "thucydides": {"medium": {"status": "trial"}}})
        self.assertEqual(Q.sample_finished_urns(c, rows, "high"), {"urn:cts:greekLit:tlg0562.tlg001"})
        self.assertEqual(Q.sample_finished_urns(c, rows, "medium"), {"urn:cts:greekLit:tlg0562.tlg001", "urn:cts:greekLit:tlg0003.tlg001"})
        self.assertEqual([b for b, _ in Q.pending_batches(rows, "high", done=Q.sample_finished_urns(c, rows, "high"))], ["q"])
        Q.write_sample_state(c, {"meditations": {"high": {"status": "quarantine"}}})
        self.assertEqual(Q.sample_finished_urns(c, rows, "high"), set())


if __name__ == "__main__": unittest.main()


class ViewerRefresh(unittest.TestCase):
    """The viewer refresh clears the resolver cache, restarts the container and re-indexes only the
    exported editions (one scoped indexer run per URN); `index_scope: all` runs the unscoped indexer."""
    def refresh(self, urns, **viewer):
        from unittest import mock
        c = cfg(); c["viewer"].update(viewer); calls = []
        def fake_run(cmd, capture_output, text, timeout, input=None):
            calls.append(cmd); return mock.Mock(returncode=0, stdout="", stderr="")
        body = ("\n".join(urns)).encode()
        with mock.patch.object(Q, "docker_ok", return_value=True), mock.patch.object(Q.subprocess, "run", fake_run), \
             mock.patch.object(Q.time, "sleep"), mock.patch.object(Q.urllib.request, "urlopen") as uo:
            uo.return_value.__enter__.return_value.read.return_value = body
            note = Q.viewer_refresh(urns, c, lambda m: None)
        return calls, note

    def test_one_scoped_indexer_run_per_exported_urn(self):
        urns = ["urn:cts:greekLit:tlg9999.tlg001.kit-eng1", "urn:cts:greekLit:tlg9999.tlg002.kit-eng1"]
        calls, note = self.refresh(urns)
        idx = [c for c in calls if "indexer" in c]
        self.assertEqual(len(idx), 2)
        self.assertEqual([c[-2:] for c in idx], [["--urn-prefix", urns[0]], ["--urn-prefix", urns[1]]])
        self.assertEqual(calls[0][-1], cfg()["viewer"]["cache_dir"]); self.assertEqual(calls[1][:2], ["docker", "restart"])
        self.assertIn("2 URN(s) in the library", note)

    def test_editions_seeded_from_the_queue_log_are_owed_once(self):
        """A refresh that finds every seeded edition in the library writes the (empty) pending file, so the
        next refresh does not seed the same editions from QUEUE.md's old rows and re-index them again."""
        from unittest import mock
        d = tempfile.mkdtemp()
        c = cfg(); c["queue_md"] = os.path.join(d, "QUEUE.md")
        a = "urn:cts:greekLit:tlg0562.tlg001.kit-eng1"
        with open(c["queue_md"], "w") as f:
            f.write("| d | b | m | low | w | h | a | e | q | s | 1 file(s) into /x (" + a + ") | pending (the viewer serves index scaife-viewer) |\n")
        self.assertEqual(Q.pending_refresh(c), {a: "low"})
        idx = []
        def fake_run(cmd, capture_output, text, timeout, input=None):
            if "indexer" in cmd: idx.append(cmd[-1])
            return mock.Mock(returncode=0, stdout="", stderr="")
        try:
            for _ in range(2):
                with mock.patch.object(Q, "docker_ok", return_value=True), mock.patch.object(Q.subprocess, "run", fake_run), \
                     mock.patch.object(Q.time, "sleep"), mock.patch.object(Q.urllib.request, "urlopen") as uo:
                    uo.return_value.__enter__.return_value.read.return_value = a.encode()
                    note = Q.viewer_refresh([], c, lambda m: None, "low")
                self.assertIn("in the library", note)
            self.assertEqual(idx, [a])                                            # indexed on the first refresh only
            self.assertEqual(json.load(open(Q.pending_path(c))), {})
        finally: shutil.rmtree(d)

    def test_scope_all_runs_the_unscoped_indexer(self):
        calls, note = self.refresh(["urn:cts:greekLit:tlg9999.tlg001.kit-eng1"], index_scope="all")
        idx = [c for c in calls if "indexer" in c]
        self.assertEqual(len(idx), 1); self.assertNotIn("--urn-prefix", idx[0])


class RequeueAndExcerpt(unittest.TestCase):
    def test_requeue_clears_quarantine_only(self):
        d = tempfile.mkdtemp(); cat = f"{d}/c.tsv"
        rows = [row(batch="a", status="quarantine"), row(urn="urn:cts:greekLit:tlg9998.tlg001", batch="b", status="trial"),
                row(urn="urn:cts:greekLit:tlg9997.tlg001", batch="c", status="stale")]
        rows[0]["reason"] = "export failed twice"
        Q.write_catalog(rows, cat); c = cfg(); c["catalog"] = cat
        self.assertEqual(Q.requeue(c, ["a", "b", "c"]), 2)
        back = {r["batch"]: (r["status"], r["reason"]) for r in Q.read_catalog(cat)}
        self.assertEqual(back["a"], ("", "")); self.assertEqual(back["c"], ("", "")); self.assertEqual(back["b"][0], "trial")
        self.assertEqual(Q.requeue(c, ["nothing"]), 0)
        rows = Q.read_catalog(cat); b = next(r for r in rows if r["batch"] == "b"); b["effort"] = "low"; b["hours"] = "0.40"; Q.write_catalog(rows, cat)
        self.assertEqual(Q.requeue(c, ["b"], redo=True), 1)                     # --redo: a finished batch runs again from its files
        b = next(r for r in Q.read_catalog(cat) if r["batch"] == "b")
        self.assertEqual((b["status"], b["reason"], b["effort"], b["hours"]), ("", "redo", "", "0.40"))   # the hours stay: the new run adds to them; reason `redo` exempts it from the deadline

    def test_hours_add_up_over_a_batchs_runs(self):
        """Cassius Dio: quarantined after 1.35 h, finished by a 0.01 h resume, recorded as 0.01 h; the
        measured pace ran a third too fast and the whole-run ETA was a day early. A batch's hours are
        all its runs, and a record written before that is read from the kit's own run log when larger."""
        rows = [row(batch="a", status="quarantine")]
        Q.set_status(rows, "a", "quarantine", "export failed", None, 1.35)
        Q.set_status(rows, "a", "trial", "", "low", 0.01)
        self.assertEqual((rows[0]["status"], rows[0]["effort"], rows[0]["hours"]), ("trial", "low", "1.36"))
        d = tempfile.mkdtemp(); c = cfg(); c["works_dir"] = d
        self.assertEqual(Q.batch_hours("a", rows, c), 1.36)                              # no log: the catalogue
        os.makedirs(f"{d}/a-low"); open(f"{d}/a-low/run.log", "w").write("x ### RUN done in 1.20 h\ny ### RUN done in 0.30 h\n")
        self.assertEqual(Q.batch_hours("a", rows, c), 1.5)                               # the log's runs add up to more
        rows[0]["hours"] = "2.00"; self.assertEqual(Q.batch_hours("a", rows, c), 2.0)   # the catalogue, when larger

    def test_log_excerpt_drops_progress_lines(self):
        d = tempfile.mkdtemp(); logf = f"{d}/queue.log"
        with open(logf, "w") as f:
            f.write("chunked: 3 chunks\n### export attempt 1\n" + "\r".join(f"12:00:0{i} conform {i}/9 (10%) U000.00{i} | elapsed 0:00:0{i} | stage ETA 0:00:00 | run ETA 0:00:00 (~12:00)" for i in range(9))
                    + "\n__cts__.xml has no </ti:work> element\n")
        ex = Q.log_excerpt(logf)
        self.assertEqual(ex, ["chunked: 3 chunks", "__cts__.xml has no </ti:work> element"])    # progress lines and attempt headers dropped
        self.assertEqual(Q.log_excerpt(f"{d}/missing.log"), [])


class CatalogRoundTrip(unittest.TestCase):
    def test_backslashes_survive_repeated_rewrites(self):
        """`levels` holds a regex such as (\\w+); the queue rewrites the catalogue after every batch and
        the value must come back identical each time (an escaping writer once doubled it per batch)."""
        d = tempfile.mkdtemp(); cat = f"{d}/c.tsv"
        r = row(); r["levels"] = "book (\\w+) / chapter (\\d+)"; r["reason"] = "a\tb\nc"
        Q.write_catalog([r], cat)
        for _ in range(3):
            rows = Q.read_catalog(cat); Q.write_catalog(rows, cat)
        back = Q.read_catalog(cat)[0]
        self.assertEqual(back["levels"], "book (\\w+) / chapter (\\d+)"); self.assertEqual(back["reason"], "a b c")
        self.assertEqual(len(open(cat).read().split("\n")), 3)
