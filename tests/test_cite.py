"""Offline tests: citations through the pipeline (GREEK_PLAN.md 4.3) and the TEI exporter."""
import json, os, re, sys, tempfile, unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tests"))
import kit, export
from test_offline import make_work
from util import read_json, read_text, write_json

GRC = {"source_lang": "grc", "source_lang_name": "Greek", "cite_marks": ["⟦", "⟧"], "length_ratio": [0.1, 9]}
URN = "urn:cts:greekLit:tlg9999.tlg001.test-grc1"
W = "λόγος ἀρετή πόλις ἄνθρωπος θεός "


def greek(n): return (W * (n // 5 + 1)).split()[:n]


class TestCitationMarkers(unittest.TestCase):
    def work(self, blocks, extra=None):
        units = [{"id": "U000", "source": f"{URN}:1", "title": None, "blocks": blocks}]
        return kit.Work(make_work(units=units, cfg={**GRC, **(extra or {})}))

    def test_chunker_marks_passages_and_records_refs(self):
        w = self.work([["h", "Κεφάλαιον"], ["p", " ".join(greek(30)), "1.1"], ["p", " ".join(greek(30)), "1.2"],
                       ["v", "στίχος πρῶτος ἐστίν", "2.1"], ["v", "στίχος δεύτερος ἐστίν", "2.2"]])
        c, = kit.build_chunks(w)
        self.assertIn("⟦1.1⟧ λόγος", c["text"]); self.assertIn("\n\n⟦1.2⟧ ", c["text"])
        self.assertIn("⟦2.1⟧ στίχος πρῶτος ἐστίν\n⟦2.2⟧ στίχος", c["text"])        # verse lines one per line
        self.assertEqual(c["refs"], [["1.1", "p"], ["1.2", "p"], ["2.1", "v"], ["2.2", "v"]])
        self.assertTrue(c["text"].startswith("§ Κεφάλαιον"))

    def test_the_texts_own_mark_characters_are_set_as_ascii_brackets(self):
        """Westcott and Hort's ⟦ ⟧ in the Greek are the kit's mark characters: an opening one at a block's end
        once read as the start of the next mark (reference "⟦24.6"). They become [[ ]] in the chunk text, so the
        marks found are the blocks' references and nothing else; the sign itself stays."""
        w = self.work([["p", " ".join(greek(20)) + " ⟦", "24.5"], ["p", "οὐκ ἔστιν ὧδε, ἀλλὰ ἠγέρθη.⟧ " + " ".join(greek(20)), "24.6"],
                       ["p", "⟦" + " ".join(greek(12)) + "⟧ " + " ".join(greek(8)), "24.7"]])
        c, = kit.build_chunks(w)
        self.assertEqual(c["refs"], [["24.5", "p"], ["24.6", "p"], ["24.7", "p"]])
        self.assertEqual(w.cite_ids(c["text"]), ["24.5", "24.6", "24.7"])
        self.assertIn(" [[\n\n⟦24.6⟧ οὐκ ἔστιν ὧδε, ἀλλὰ ἠγέρθη.]] ", c["text"]); self.assertIn("⟦24.7⟧ [[", c["text"])
        self.assertEqual(c["text"].count("⟦"), 3); self.assertEqual(c["text"].count("⟧"), 3)
        self.assertEqual(w.MARK_RE.findall("⟦\n\n⟦24.6⟧ x ⟦word⟧"), ["24.6", "word"])                      # the regex alone: a reference holds no mark character

    def test_a_chunk_whose_text_changed_is_translated_again(self):
        """A fixed source adapter changes a chunk's text (an editor's footnote left as a paragraph now
        goes): on re-chunking that chunk's files go, so the run translates it again; a chunk with the same
        text keeps its final. Chunk ids are positions, so the text is what tells the two apart."""
        blocks = [["p", " ".join(greek(30)), "1.1"], ["p", " ".join(greek(30)) + " 4 ff vgl. oben nota editoris", "1.2"]]
        w = self.work(blocks, {"chunk": {"target_words": 30, "max_words": 45, "min_tail": 10}})
        first, second = kit.build_chunks(w)
        w.wr(first["id"], "final_0.txt", "⟦1.1⟧ kept"); w.wr(second["id"], "final_0.txt", "⟦1.2⟧ stale")
        units = read_json(f"{w.dir}/src/units.json"); units[0]["blocks"][1][1] = " ".join(greek(30)); write_json(f"{w.dir}/src/units.json", units)
        again = kit.build_chunks(w)
        self.assertEqual([c["id"] for c in again], [first["id"], second["id"]])
        self.assertTrue(w.has(first["id"], "final_0.txt"))
        self.assertFalse(w.has(second["id"], "final_0.txt"))

    def test_a_chunk_renumbered_keeps_its_files(self):
        """An earlier work of the batch cited differently (a declaration extended to the divisions under
        it) shifts every later unit's number: a chunk whose text now sits at another position keeps its
        files there, and only the chunk whose text is new is translated again."""
        a, b = " ".join(greek(30)), " ".join(greek(30)).replace("λόγος", "μῦθος")
        units = [{"id": "U000", "source": f"{URN}:1", "title": None, "blocks": [["p", a, "1"]]},
                 {"id": "U001", "source": f"{URN}:2", "title": None, "blocks": [["p", b, "2"]]}]
        w = kit.Work(make_work(units=units, cfg=GRC))
        first, second = kit.build_chunks(w)
        w.wr(first["id"], "final_0.txt", "⟦1⟧ alpha"); w.wr(second["id"], "final_0.txt", "⟦2⟧ beta")
        new = {"id": "U000", "source": f"{URN}:0", "title": None, "blocks": [["p", " ".join(greek(30)).replace("λόγος", "ἔπος"), "0"]]}
        write_json(f"{w.dir}/src/units.json", [new] + [{**u, "id": f"U{i + 1:03d}"} for i, u in enumerate(units)])   # the two old units move down one place
        ids = [c["id"] for c in kit.build_chunks(w)]
        self.assertEqual(ids, ["U000.000", "U001.000", "U002.000"])
        self.assertFalse(w.has("U000.000", "final_0.txt"))                          # new text: translated
        self.assertEqual(w.rd("U001.000", "final_0.txt"), "⟦1⟧ alpha")                # the old firsts' files followed their text
        self.assertEqual(w.rd("U002.000", "final_0.txt"), "⟦2⟧ beta")
        self.assertFalse(os.path.exists(f"{w.work}/.renumbered"))

    def test_speaker_labels_are_owed_verbatim_and_exempt_from_script_and_term_checks(self):
        """Drama (GREEK_PLAN 4.6): the register copies the speaker label ("Name:" on its own line). The
        Greek-script check must not flag it and a glossary term occurring only as a label is not owed;
        a label dropped or translated is a hard problem. Before this rule every chunk of a play failed
        the script check and the repair rounds pushed the labels into English, inconsistently."""
        w = kit.Work(make_work(units=[], cfg={**GRC, "length_ratio": [0.2, 4.0]}, gloss_rows=[["κῆρυξ", "κηρυξ", "herald", "herald", "hard", "concept"]]))
        src = "⟦1-2⟧ Κῆρυξ:\nἀκούετε λεῴ· τοὺς πρυτάνεις καλῶ.\nΔικαιόπολις:\nτί λέγεις;"
        ok = "⟦1-2⟧ Κῆρυξ:\nHear ye, people: I call the prytanes.\nΔικαιόπολις:\nWhat do you say?"
        self.assertEqual(kit.mechanical(w, src, ok, 0), ([], []))
        hard, _ = kit.mechanical(w, src, ok.replace("Δικαιόπολις:", "Dicaeopolis:"), 0)
        self.assertEqual(len(hard), 1); self.assertIn("Δικαιόπολις:", hard[0]); self.assertIn("Speaker labels", hard[0])
        hard, _ = kit.mechanical(w, src, ok.replace("Hear ye, people", "ἀκούετε people"), 0)
        self.assertTrue(any("script appears" in h for h in hard))
        hard, _ = kit.mechanical(w, src.replace("τοὺς πρυτάνεις", "τὸν Κῆρυξ"), ok, 0)   # the term in the speech itself is owed
        self.assertTrue(any("herald" in h for h in hard), hard)
        self.assertEqual(kit.speaker_lines(w, "⟦3⟧ Χορός:\nHe said: come.\nA very long line that is not a label at all:"), ["Χορός:"])

    def test_a_heading_that_is_all_its_passage_is_cited(self):
        """Ptolemy, Syntaxis 1.11 "Table of chords": a chapter that is a heading and the table as figures.
        The heading carries the chapter's marker; the next chapter's heading keeps none (its prose is
        cited) and is judged and assembled with its own chapter; a book heading above the cited level
        keeps none either; a final from before the heading was cited is drafted again on resume."""
        w = self.work([["h", "Α΄.", "1"], ["h", "ι΄. Περὶ πηλικότητος.", "1.10"], ["p", " ".join(greek(30)), "1.10"],
                       ["h", "ια΄. Κανόνιον τῶν ἐν κύκλῳ εὐθειῶν.", "1.11"], ["h", "ιβ΄. Περὶ περιφερείας.", "1.12"], ["p", " ".join(greek(30)), "1.12"]],
                      {"heading_marker": "⟦#⟧", "length_ratio": [1.0, 1.7]})
        first, second = kit.build_chunks(w)
        self.assertTrue(first["text"].startswith("⟦#⟧ Α΄.\n\n⟦#⟧ ι΄.")); self.assertEqual(first["refs"], [["1.10", "p"]])
        self.assertTrue(second["text"].startswith("⟦1.11⟧ ⟦#⟧ ια΄. Κανόνιον τῶν ἐν κύκλῳ εὐθειῶν.\n\n⟦#⟧ ιβ΄."))
        self.assertEqual(second["refs"], [["1.11", "h"], ["1.12", "p"]])
        self.assertIn("⟦3.12.4⟧ ## …", w.SYS_DRAFT)
        good = "⟦1.11⟧ ## 11. Table of chords.\n\n## 12. On the arc.\n\n⟦1.12⟧ " + "word " * 40
        self.assertEqual(kit.mechanical(w, second["text"], good, second["n_head"])[0], [])
        hard, _ = kit.mechanical(w, second["text"], "⟦1.11⟧ ## 11. Table of chords.\n\n## 12. On the arc.\n\n⟦1.12⟧", second["n_head"])
        self.assertTrue(any(h.startswith("Passage ⟦1.12⟧ is suspiciously short") for h in hard), hard)
        self.assertEqual(kit.restore_marks(w, second["text"], "## ⟦1.11⟧ Table\n\n## On\n\n⟦1.12⟧ z"), "⟦1.11⟧ ## Table\n\n## On\n\n⟦1.12⟧ z")   # a marker after the "## " moves before it
        self.assertEqual(kit.restore_marks(w, second["text"], "## ⟦#⟧ T\n\n⟦1.12⟧ z"), "## ⟦#⟧ T\n\n⟦1.12⟧ z")
        # a passage a model set as a heading, marker after the "## ": the marker moves first at every assembly (not only when one is
        # missing), and the heading-only passage without a source heading is text; a heading whose words are only a marker is bare
        t = kit.heading_after_marks(w, "⟦1.11⟧ ## 11. Table of chords.\n\n## ⟦1.12⟧ Gamma delta " + "word " * 30)
        self.assertTrue(t.endswith("⟦1.12⟧ ## Gamma delta " + "word " * 30), t[-80:])
        cited = {}; kit.add_passages(w, cited, second, t, "")
        book = next(iter(cited.values()))
        self.assertEqual(book["1.11"]["text"], "## 11. Table of chords."); self.assertTrue(book["1.12"]["text"].startswith("Gamma delta word"))
        self.assertNotIn("##", book["1.12"]["text"])
        hard, _ = kit.mechanical(w, second["text"], "⟦1.11⟧ ## 11. Table of chords.\n\n## ⟦1.12⟧\n\n" + "word " * 40, second["n_head"])
        self.assertTrue(any("without text" in h for h in hard), hard)
        w.wr(second["id"], "final_0.txt", good.replace("⟦1.11⟧ ", ""))
        self.assertTrue(kit.final_needs_redraft(w, second))
        w.wr(second["id"], "final_0.txt", good)
        self.assertFalse(kit.final_needs_redraft(w, second))
        for c, f in ((first, "## 1.\n\n## 10. On magnitude.\n\n⟦1.10⟧ " + "word " * 40), (second, good)):
            w.wr(c["id"], "final_0.txt", f); w.wr(c["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c, ["OK"] * 3, f)))
        kit.assemble(w, [first, second])
        ps = {p["ref"]: p for p in read_json(f"{w.out}/translation.cts.json")[0]["passages"]}
        self.assertEqual((ps["1.11"]["kind"], ps["1.11"]["text"]), ("h", "## 11. Table of chords."))
        self.assertTrue(ps["1.12"]["text"].startswith("## 12. On the arc.\n\nword"))
        self.assertEqual(kit.shift_trailing_heading(["## Only"], lambda l: l.startswith("## ")), ["## Only"])   # a heading that is all its passage has stays
        units = [{"id": "U000", "source": f"{URN}:2", "title": "η΄. Κανόνιον.", "blocks": [["h", "η΄. Κανόνιον.", "2.8"], ["h", "θ΄. Περὶ.", "2.9"], ["p", " ".join(greek(30)), "2.9"]]}]
        c, = kit.build_chunks(kit.Work(make_work(units=units, cfg={**GRC, "heading_marker": "⟦#⟧"})))    # the table chapter opens its unit: its heading is the unit's title
        self.assertTrue(c["text"].startswith("⟦2.8⟧ ⟦#⟧ η΄. Κανόνιον.\n\n⟦#⟧ θ΄.")); self.assertEqual(c["refs"], [["2.8", "h"], ["2.9", "p"]])

    def test_a_chunk_the_drafter_keeps_failing_goes_to_the_next_model(self):
        """Nicander, Theriaca 230: the single drafter left the last line empty in the draft and all three
        redrafts, and the export refused the passage. The chunk is then taken up by the other models of
        the work's own set in turn, each loaded alone; the chunk records the model whose text it keeps."""
        w = self.work([["v", " ".join(greek(5)), "1"], ["v", " ".join(greek(5)), "2"]],
                      {"length_ratio": [0.1, 9], "effort": "low", "models": {"drafters": {"a": "gemma4:31b", "b": "muse-glimmer:latest", "c": "granite4.1:30b"},
                                                                             "synth": "gemma4:31b", "reviewers": "drafters"}})
        c, = kit.build_chunks(w)
        bad, good = "⟦1⟧ one two three four five\n⟦2⟧", "⟦1⟧ one two three four five\n⟦2⟧ six seven eight nine ten"
        w.wr(c["id"], "draft_a.txt", bad)
        calls = []
        orig, orig_unload = kit.ollama, kit.unload
        kit.ollama = lambda w_, model, system, prompt, **k: (calls.append(model), bad if model == "gemma4:31b" else good)[1]
        kit.unload = lambda model: calls.append("unload " + model)
        try: kit.stage_synth(w, [c])
        finally: kit.ollama, kit.unload = orig, orig_unload
        self.assertEqual(w.rd(c["id"], "final_0.txt"), good)
        self.assertEqual(json.loads(w.rd(c["id"], "fallback.json")), {"model": "muse-glimmer:latest"})
        self.assertEqual(calls, ["gemma4:31b"] * 3 + ["unload gemma4:31b", "muse-glimmer:latest", "unload muse-glimmer:latest"])

    def test_long_passage_continuation_marker(self):
        w = self.work([["p", ". ".join(" ".join(greek(40)) for _ in range(6)) + ".", "3.7"]],
                      {"chunk": {"target_words": 60, "max_words": 90, "min_tail": 10}})
        chunks = kit.build_chunks(w)
        text = "\n".join(c["text"] for c in chunks)
        self.assertEqual(text.count("⟦3.7⟧"), 1); self.assertGreaterEqual(text.count("⟦3.7+⟧"), 1)
        refs = [r for c in chunks for r, _ in c["refs"]]
        self.assertEqual(refs[0], "3.7"); self.assertTrue(all(r == "3.7+" for r in refs[1:]))

    def test_mechanical_marker_check(self):
        w = self.work([["p", " ".join(greek(20)), "1.1"], ["p", " ".join(greek(20)), "1.2"]])
        src = "⟦1.1⟧ " + " ".join(greek(20)) + "\n\n⟦1.2⟧ " + " ".join(greek(20))
        ok = "⟦1.1⟧ " + "word " * 25 + "\n\n⟦1.2⟧ " + "word " * 25
        hard, _ = kit.mechanical(w, src, ok, 0)
        self.assertFalse([h for h in hard if "marker" in h.lower()], hard)
        hard, _ = kit.mechanical(w, src, ok.replace("⟦1.2⟧ ", ""), 0)
        self.assertTrue(any("missing ⟦1.2⟧" in h for h in hard), hard)
        swapped = "⟦1.2⟧ " + "word " * 25 + "\n\n⟦1.1⟧ " + "word " * 25
        hard, _ = kit.mechanical(w, src, swapped, 0)
        self.assertTrue(any("out of order" in h for h in hard), hard)
        hard, _ = kit.mechanical(w, src, ok + " ⟦1.2⟧", 0)
        self.assertTrue(any("duplicated ⟦1.2⟧" in h for h in hard), hard)

    def test_passage_lengths(self):
        """Cassius Dio 37.1.3: a chunk's last passage left as a bare marker passed the chunk-level
        ratio (22 one-line entries hid it); each cited passage is now judged against its own source."""
        w = self.work([["p", " ".join(greek(20)), "1.1"], ["p", " ".join(greek(20)), "1.2"]], {"length_ratio": [1.0, 1.7], "heading_marker": "⟦#⟧"})
        src = "⟦#⟧ Κεφάλαιον\n\n⟦1.1⟧ " + " ".join(greek(20)) + "\n\n⟦1.2⟧ " + " ".join(greek(20))
        ok = "## Chapter\n\n⟦1.1⟧ " + "word " * 25 + "\n\n⟦1.2⟧ " + "word " * 25
        self.assertEqual([h for h in kit.mechanical(w, src, ok, 1)[0] if h.startswith("Passage")], [])
        hard, _ = kit.mechanical(w, src, "## Chapter\n\n⟦1.1⟧ " + "word " * 50 + "\n\n⟦1.2⟧", 1)
        self.assertTrue(any("Passage ⟦1.2⟧ has no English text" in h for h in hard), hard)
        hard, _ = kit.mechanical(w, src, "## Chapter\n\n⟦1.1⟧ " + "word " * 45 + "\n\n⟦1.2⟧ word word word", 1)
        self.assertTrue(any("Passage ⟦1.2⟧ is suspiciously short" in h for h in hard), hard)
        hard, _ = kit.mechanical(w, src, "## Chapter\n\n⟦1.1⟧ " + "word " * 25 + "\n\n⟦1.2⟧ " + "word " * 90, 1)
        self.assertTrue(any("Passage ⟦1.2⟧ is suspiciously long" in h for h in hard), hard)
        short = self.work([["p", " ".join(greek(5)), "1.1"]], {"length_ratio": [1.0, 1.7]})     # under 12 source words: not judged
        self.assertEqual(kit.passage_lengths(short, "⟦1.1⟧ " + " ".join(greek(5)), "⟦1.1⟧ a"), [])
        self.assertEqual(kit.passage_lengths(short, "⟦1.1⟧ " + " ".join(greek(5)) + "\n⟦1.2⟧ " + " ".join(greek(5)), "⟦1.1⟧ a\n⟦1.2⟧"),
                         ["Passage ⟦1.2⟧ has no English text; translate it."])                                # but a short passage left empty (a verse line, Dionysius 1.111) is
        g = greek(3)
        verse = f"⟦7.1⟧ {g[0]}\n⟦7.1⟧ {g[1]}\n⟦7.1⟧ {g[2]}\n⟦7.2⟧ {g[0]} {g[1]}"                            # a passage marked on every line has as many lines in English
        self.assertEqual(kit.passage_lengths(short, verse, "⟦7.1⟧ a\n⟦7.1⟧ b\n⟦7.1⟧ c\n⟦7.2⟧ d e"), [])
        self.assertEqual(kit.passage_lengths(short, verse, "⟦7.1⟧ a\n⟦7.1⟧ b c\n⟦7.2⟧ d e"),
                         ["Passage ⟦7.1⟧ has 2 line(s) for 3 Greek lines; render each Greek line as one line, in order."])
        self.assertEqual(kit.passage_lengths(short, verse, "⟦7.1⟧ a\nb\n\nc\n⟦7.2⟧ d\ne"), [])            # unmarked lines count; blank ones do not; 7.2 is one marked line: not judged
        arg = f"⟦#⟧ {g[2]}\n\n⟦1.arg.0⟧ {g[0]}\n⟦1.arg.0⟧ {g[1]}"                                           # Diodorus: a book's table of contents under its heading
        hw = self.work([["p", " ".join(greek(5)), "1.1"]], {"length_ratio": [1.0, 1.7], "heading_marker": "⟦#⟧"})
        self.assertEqual(kit.passage_lengths(hw, arg, "## Contents\n\n⟦1.arg.0⟧ a\n⟦1.arg.0⟧ b"), [])       # the heading line is part of the passage on both sides
        self.assertEqual(kit.passage_lengths(hw, arg, "## Contents\n\n⟦1.arg.0⟧ a b"),
                         ["Passage ⟦1.arg.0⟧ has 2 line(s) for 3 Greek lines; render each Greek line as one line, in order."])

    def test_passage_lengths_sees_through_dropped_markers_and_repeated_references(self):
        """Chariton 8.8.5: the redraft dropped the marker with most of the passage; force_marks folded it
        into ⟦8.8.4-8.8.5⟧ and the range was never judged. Now the forced text is judged, a range against
        the source passages it covers; consecutive markers of one reference are one passage, as in assembly."""
        w = self.work([["p", " ".join(greek(20)), "1.1"], ["p", " ".join(greek(20)), "1.2"], ["p", " ".join(greek(20)), "1.3"]], {"length_ratio": [1.0, 1.7]})
        g = " ".join(greek(20))
        src = f"⟦1.1⟧ {g}\n\n⟦1.2⟧ {g}\n\n⟦1.3⟧ {g}"
        hard, _ = kit.mechanical(w, src, "⟦1.1⟧ " + "word " * 25 + "\n\n⟦1.2⟧ " + "word " * 5, 0)        # ⟦1.3⟧ dropped with its text
        self.assertTrue(any(h.startswith("Citation markers") for h in hard), hard)
        self.assertTrue(any("Passage ⟦1.2⟧ to ⟦1.3⟧ is suspiciously short" in h for h in hard), hard)
        hard, _ = kit.mechanical(w, src, "⟦1.1⟧ " + "word " * 25 + "\n\n⟦1.2⟧ " + "word " * 50, 0)       # ⟦1.3⟧ marker dropped, text kept: whole
        self.assertEqual(kit.passage_problems(hard), [])
        self.assertEqual(kit.passage_lengths(w, src, "⟦1.1⟧ " + "word " * 25 + "\n\n⟦1.2⟧ " + "word " * 25 + "⟦9⟧ x"), [])   # does not line up: not judged here
        toc = f"⟦1.1⟧ {g}\n⟦1.1⟧ {g}\n⟦1.1⟧ {g}\n\n⟦1.2⟧ {g}"                                      # repeated reference: one passage of three lines
        self.assertEqual(kit.passage_lengths(w, toc, "⟦1.1⟧ " + "word " * 25 + "\n" + "word " * 25 + "\n" + "word " * 25 + "\n\n⟦1.2⟧ " + "word " * 25), [])
        self.assertEqual(kit.passage_lengths(w, toc, "⟦1.1⟧ " + "word " * 75 + "\n\n⟦1.2⟧ " + "word " * 25),      # its entries run together: a line short
                         ["Passage ⟦1.1⟧ has 1 line(s) for 3 Greek lines; render each Greek line as one line, in order."])
        self.assertTrue(any("Passage ⟦1.1⟧ is suspiciously short" in h for h in kit.passage_lengths(w, toc, "⟦1.1⟧ " + "word " * 10 + "\n\n⟦1.2⟧ " + "word " * 25)))
        two = f"⟦1.1⟧ {g}\n\n⟦1.2⟧ {g}"
        self.assertEqual(kit.passage_lengths(w, two, "## 1 " + "word " * 24 + "\n\n⟦1.1⟧ word\n\n⟦1.2⟧ " + "word " * 25), [])          # lead before the first marker: its passage (Aristides §37)
        self.assertEqual(kit.passage_lengths(w, two, "⟦1.1⟧ " + "word " * 25 + "\n\n⟦1.2⟧ word ⟦#⟧ " + "word " * 24), [])           # a heading marker mid-passage: text stays (Julian)
        self.assertTrue(any("has no English text" in h for h in kit.passage_lengths(w, two, "⟦1.1⟧ " + "word " * 25 + "\n\n⟦1.2⟧ " + ". " * 40)))   # dots only: no text

    def test_single_draft_redrafts_until_the_passages_are_whole(self):
        w = self.work([["p", " ".join(greek(20)), "1.1"], ["p", " ".join(greek(20)), "1.2"]], {"length_ratio": [1.0, 1.7]})
        c, = kit.build_chunks(w)
        good = "⟦1.1⟧ " + "word " * 25 + "\n\n⟦1.2⟧ " + "word " * 25
        w.wr(c["id"], "draft_a.txt", "⟦1.1⟧ " + "word " * 25)                       # second passage dropped
        answers = ["⟦1.1⟧ " + "word " * 50 + "\n\n⟦1.2⟧", "⟦1.1⟧ " + "word " * 50 + "\n\n⟦1.2⟧", good]
        calls = []
        orig = kit.ollama; kit.ollama = lambda *a, **k: (calls.append(a[3]), answers[len(calls) - 1])[1]
        try:
            final = kit.single_draft_final(w, c, "m", "a")
        finally:
            kit.ollama = orig
        self.assertEqual(final.strip(), good.strip()); self.assertEqual(len(calls), 3)
        self.assertIn("A further attempt was rejected", calls[2]); self.assertNotIn("A further attempt", calls[1])
        self.assertTrue(kit.final_needs_redraft(w, c))                                  # no final yet
        w.wr(c["id"], "final_0.txt", answers[0]); self.assertTrue(kit.final_needs_redraft(w, c))    # bare marker: drafted again
        w.wr(c["id"], "final_0.txt", good); self.assertFalse(kit.final_needs_redraft(w, c))

    def test_prompts_carry_the_marker_rule(self):
        w = self.work([["p", "λόγος", "1"]])
        self.assertIn("⟦3.12.4⟧", w.SYS_DRAFT); self.assertIn("Ignore citation markers", w.SYS_REVIEW)
        plain = kit.Work(make_work(units=[]))
        self.assertNotIn("⟦", plain.SYS_DRAFT)

    def test_assemble_writes_cts_json(self):
        w = self.work([["h", "Κεφάλαιον"], ["p", " ".join(greek(30)), "1.1"], ["p", " ".join(greek(30)), "1.2"]])
        c, = kit.build_chunks(w)
        final = "## Chapter\n\n⟦1.1⟧ First passage " + "word " * 20 + "\n\n⟦1.2⟧ Second passage " + "word " * 20
        w.wr(c["id"], "final_0.txt", final)
        w.wr(c["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c, ["OK"] * 3, final)))
        kit.assemble(w, [c])
        book = read_text(f"{w.out}/translation.md")
        self.assertIn("**1.1** First passage", book); self.assertNotIn("⟦", book)
        cts = read_json(f"{w.out}/translation.cts.json")
        self.assertEqual(cts[0]["edition_urn"], URN); self.assertEqual(cts[0]["work_urn"], "urn:cts:greekLit:tlg9999.tlg001")
        refs = [p["ref"] for p in cts[0]["passages"]]
        self.assertEqual(refs, ["1.1", "1.2"])
        self.assertTrue(cts[0]["passages"][0]["text"].startswith("## Chapter\n\nFirst passage"))   # heading goes with the first passage
        q = read_json(f"{w.out}/quality.json")                                             # the exporter's quality record
        self.assertEqual((q["chunks"], q["translated"], q["passed_review"], q["reviewers"]), (1, 1, 1, 3))
        self.assertEqual(q["open_issues"], {"3": 0, "2": 0, "1": 0}); self.assertGreater(q["source_words"], 0)


# ---------------------------------------------------------------- exporter
GREEK_FILE = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>Test</title></titleStmt>
<sourceDesc><biblStruct><monogr><editor>Ed.</editor><title>Opus</title><imprint><date>1900</date></imprint></monogr></biblStruct></sourceDesc></fileDesc>
<encodingDesc><refsDecl n="CTS">
<cRefPattern n="chapter" matchPattern="(\\w+).(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1']/tei:div[@n='$2'])"/>
<cRefPattern n="book" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1'])"/>
</refsDecl></encodingDesc></teiHeader>
<text><body><div type="edition" n="%s" xml:lang="grc">
<div type="textpart" subtype="book" n="1"><div type="textpart" subtype="chapter" n="1"><p>α β</p></div><div type="textpart" subtype="chapter" n="2"><p>γ δ</p></div></div>
<div type="textpart" subtype="book" n="2"><div type="textpart" subtype="chapter" n="1a"><p>ε ζ</p></div></div>
</div></body></text></TEI>""" % URN

CTS_XML = """<ti:work xmlns:ti="http://chs.harvard.edu/xmlns/cts" groupUrn="urn:cts:greekLit:tlg9999" urn="urn:cts:greekLit:tlg9999.tlg001" xml:lang="grc">
  <ti:title xml:lang="lat">Opus Testum</ti:title>
  <ti:edition urn="%s" workUrn="urn:cts:greekLit:tlg9999.tlg001" xml:lang="grc">
    <ti:label xml:lang="lat">Opus Testum</ti:label>
    <ti:description xml:lang="mul">Auctor. Opus Testum. Ed., editor. Lipsiae, 1900.</ti:description>
  </ti:edition>
</ti:work>
""" % URN


def make_clone():
    d = tempfile.mkdtemp(); wd = f"{d}/data/tlg9999/tlg001"; os.makedirs(wd)
    open(f"{wd}/tlg9999.tlg001.test-grc1.xml", "w").write(GREEK_FILE)
    open(f"{wd}/__cts__.xml", "w").write(CTS_XML)
    return d


def make_export_work(passages, extra_cfg=None):
    d = tempfile.mkdtemp(); os.makedirs(f"{d}/out"); os.makedirs(f"{d}/work")
    write_json(f"{d}/work.json", {"title": "Opus Testum", "author": "Auctor", "output_name": "opus.md", **GRC,
                                  "source": {"adapter": "cts", "repo": "/x/canonical-greekLit", "commit": "abc123", "fetched": "2026-11-06",
                                             "files": [{"path": "data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "sha256": "deadbeef"}]}, **(extra_cfg or {})})
    write_json(f"{d}/out/opus.cts.json", [{"edition_urn": URN, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": passages}])
    open(f"{d}/work/manifest.jsonl", "w").write(json.dumps({"kit_version": "1.3.0", "kit_commit": "abc", "ollama_version": "0.32",
        "models": {"gemma4:31b": "111", "muse-glimmer:latest": "222", "granite4.1:30b": "333"},
        "roles": {"drafters": {"a": "gemma4:31b", "b": "muse-glimmer:latest", "c": "granite4.1:30b"}},
        "inputs": {"units": "u", "chunks": "c", "glossary": "g"}}) + "\n")
    return d


class TestHeadingMarker(unittest.TestCase):
    def test_heading_marker_is_not_a_citation(self):
        w = kit.Work(make_work({"source_lang": "grc", "source_lang_name": "Greek", "cite_marks": ["\u27e6", "\u27e7"],
                                "heading_marker": "\u27e6#\u27e7"}))
        src = "\u27e6#\u27e7 Ad Se Ipsum\n\n\u27e61.1.1\u27e7 \u03a0\u03b1\u03c1\u03ac \u03c4\u03bf\u03c5 \u03c0\u03ac\u03c0\u03c0\u03bf\u03c5."
        self.assertEqual(w.cite_ids(src), ["1.1.1"])
        tgt = "## To Himself\n\n\u27e61.1.1\u27e7 From my grandfather."
        self.assertEqual(w.cite_ids(tgt), ["1.1.1"])


class TestCtsDefaults(unittest.TestCase):
    def test_new_work_gets_language_and_markers(self):
        import sources
        clone, work = make_clone(), tempfile.mkdtemp()
        sources.from_cts(work, clone, [URN])
        cfg = read_json(f"{work}/work.json")
        self.assertEqual(cfg["source_lang"], "grc"); self.assertEqual(cfg["cite_marks"], ["⟦", "⟧"]); self.assertEqual(cfg["heading_marker"], "⟦#⟧")
        units = read_json(f"{work}/src/units.json")
        self.assertEqual([b[2] for b in units[0]["blocks"]], ["1.1", "1.2", "2.1a"])
        w = kit.Work(work); c, = kit.build_chunks(w)
        self.assertEqual([r for r, _ in c["refs"]], ["1.1", "1.2", "2.1a"])


class TestExport(unittest.TestCase):
    P = [{"ref": "1.1", "text": "## Book one\n\nAlpha beta.", "kind": "p", "notes": []},
         {"ref": "1.2", "text": "Gamma delta.", "kind": "p", "notes": ["*Uncertain passage: reviewers disagree.*"]},
         {"ref": "2.1a", "text": "Epsilon zeta.", "kind": "p", "notes": []}]

    def test_export_mirrors_scheme_and_is_idempotent(self):
        clone, work = make_clone(), make_export_work(self.P)
        export.export(work, clone)
        out = f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml"
        root = ET.parse(out).getroot()
        NS = "{http://www.tei-c.org/ns/1.0}"
        self.assertEqual(root.find(f"{NS}text/{NS}body/{NS}div").get("type"), "translation")
        pats = root.find(f".//{NS}refsDecl[@n='CTS']").findall(f"{NS}cRefPattern")
        found = export.resolve(root, pats)
        self.assertEqual(list(found), ["1.1", "1.2", "2.1a"])
        self.assertEqual(found["1.1"].find(f"{NS}head").text, "Book one")
        self.assertEqual(found["1.2"].find(f"{NS}note").get("type"), "kit-uncertain")
        self.assertEqual(found["1.2"].find(f"{NS}note").text, "Uncertain passage: reviewers disagree.")   # markdown italics stripped
        self.assertIn("(development)", root.find(f".//{NS}titleStmt/{NS}title").text)
        self.assertIn("gemma4:31b", root.find(f".//{NS}titleStmt/{NS}editor").text)
        self.assertEqual(len(root.findall(f".//{NS}titleStmt/{NS}respStmt")), 4)
        self.assertIn("deadbeef", " ".join(root.find(f".//{NS}sourceDesc").itertext()))
        cts = read_text(f"{clone}/data/tlg9999/tlg001/__cts__.xml")
        self.assertEqual(cts.count("<ti:translation"), 1); self.assertIn("kit-eng1", cts); self.assertIn("No published translation", cts)
        export.export(work, clone)                                   # second run replaces, does not duplicate
        self.assertEqual(read_text(f"{clone}/data/tlg9999/tlg001/__cts__.xml").count("<ti:translation"), 1)
        self.assertTrue(os.path.exists(f"{work}/COMMIT_MSG.txt")); self.assertTrue(os.path.exists(f"{work}/export/tlg9999.tlg001.kit-eng1.xml"))

    def test_the_english_names_of_the_title_stage_reach_the_header_and_the_library_entry(self):
        """An entry with `title_en`/`author_en` (kit.stage_title) writes a second `title` and `author` with
        xml:lang="eng" beside the catalogue's, and the library entry's label uses the English title; an
        entry without them writes neither and the label keeps the catalogue title."""
        clone, work = make_clone(), make_export_work(self.P); NS = "{http://www.tei-c.org/ns/1.0}"; XL = "{http://www.w3.org/XML/1998/namespace}lang"
        p = f"{work}/out/opus.cts.json"; e = read_json(p); e[0].update({"title": "Opus Testum", "author": "Auctor", "title_en": "The Test Work", "author_en": "The Author"}); write_json(p, e)
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        titles = [(t.get(XL), t.text) for t in root.findall(f".//{NS}titleStmt/{NS}title")]
        self.assertEqual(titles, [(None, "Opus Testum (development)"), ("eng", "The Test Work")])
        self.assertEqual([(a.get(XL), a.text) for a in root.findall(f".//{NS}titleStmt/{NS}author")], [(None, "Auctor"), ("eng", "The Author")])
        self.assertIn("The Test Work — kit translation", read_text(f"{clone}/data/tlg9999/tlg001/__cts__.xml"))
        e[0].pop("title_en"); e[0].pop("author_en"); write_json(p, e)
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        self.assertEqual(len(root.findall(f".//{NS}titleStmt/{NS}title")), 1)
        self.assertIn("Opus Testum — kit translation", read_text(f"{clone}/data/tlg9999/tlg001/__cts__.xml"))

    def test_header_and_library_entry_carry_the_quality_record_and_relative_score(self):
        """The reader gets the run's own figures and a relative score, not a verdict: the header's notesStmt
        holds a paragraph and the measures, the __cts__ description the score in one clause. The figures that
        count are the independent reading's (kit.retest); the counts at which the repair loop stopped are given
        as such, and a score is given only against a reference that is itself an independent reading."""
        NS = "{http://www.tei-c.org/ns/1.0}"
        GATE = {"open_33_per_1000_words": 0.053, "p_max": 0.05, "basis": "independent", "reference": "independent reading of the reference run"}
        READING = {"chunks": 3, "source_words": 2000, "reviewers": 3, "final_sha": "abc", "agreed": {"first": 3, "second": 5, "matched": 2, "jaccard": 0.333},
                   "all_reviewers": {"first": 1, "second": 1, "matched": 1, "rate_first": 0.5, "rate_second": 0.5}, "passed": {"first": 2, "second": 1}}
        def run(quality, ev=None, gate=GATE, reading=None):
            clone, work = make_clone(), make_export_work(self.P, {"queue": {"gate": gate}} if gate else {})
            if quality: write_json(f"{work}/out/quality.json", quality)
            if ev: write_json(f"{work}/out/eval.json", ev)
            if reading: write_json(f"{work}/out/retest.json", reading)
            export.export(work, clone)
            root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
            notes = root.findall(f".//{NS}fileDesc/{NS}notesStmt/{NS}note")
            return notes, read_text(f"{clone}/data/tlg9999/tlg001/__cts__.xml"), root
        Q = {"source_words": 2000, "chunks": 3, "translated": 3, "reviewed": 3, "passed_review": 2,
             "open_issues": {"3": 1, "2": 2, "1": 0}, "dismissed": 4, "reviewers": 3, "effort": "high", "final_sha": "abc"}
        EV = {"consensus": {"a": {"win": 10, "loss": 0, "tie": 2}, "b": {"win": 9, "loss": 1, "tie": 2}}}   # an evaluation kept without p values
        notes, cts, root = run(Q, EV)                                            # no independent reading yet: the loop's counts, named as such, no score
        self.assertEqual([n.get("type") for n in notes], ["quality", "quality-part"])
        text = notes[0].text
        self.assertIn("2,000 source words in 3 passages, of which the reviewers passed 2 (67%) when the repair loop stopped", text)
        self.assertIn("all reviewers agree on: 1 (0.500 per 1,000 source words)", text); self.assertIn("a majority raises: 2 (1.000 per 1,000)", text)
        self.assertIn("no independent reading yet, so no relative score is given", text); self.assertNotIn("Relative quality score", text)
        self.assertIn("sign test p ≤ 0.021", text)                              # the larger p of the two drafts, from the counts
        self.assertIn("they are not a verdict", text)
        part = notes[1]; self.assertEqual((part.get("n"), part.get("subtype")), ("all", "high"))
        ms = {m.get("type"): m.get("quantity") for m in part.findall(f"{NS}measure")}
        self.assertEqual((ms["source_words"], ms["open_all"], ms["open_majority"], ms["passed"], ms["reviewers"]), ("2000", "1", "2", "2", "3"))
        self.assertEqual(ms["retest_words"], "")                                 # no reading: its measures are carried empty
        self.assertIn("when repair stopped: 0.500 per 1,000 source words; a majority: 1.000; no independent reading yet, so no relative score.", cts)
        self.assertLess(list(root.find(f".//{NS}fileDesc")).index(root.find(f".//{NS}fileDesc/{NS}notesStmt")),
                        list(root.find(f".//{NS}fileDesc")).index(root.find(f".//{NS}fileDesc/{NS}sourceDesc")))   # TEI order
        notes, cts, root = run(Q, EV, reading=READING)                           # the independent reading: its figures lead, the score is from its rate
        text = notes[0].text
        self.assertIn("In an independent reading of the finished text (2,000 source words in 3 passages) the reviewers passed 1 passages (33%); "
                      "open issues all reviewers agree on: 1 (0.500 per 1,000 source words); open issues a majority raises: 5 (2.500 per 1,000). "
                      "The repair loop had stopped at 1 and 2 open issues in 2,000 words", text)
        self.assertIn("the reading raised 1 of 1 again at the same place, of its majority issues 2 of 3.", text)
        self.assertIn("Relative quality score 0.11: the reference rate of open all-reviewer issues in an independent reading", text)   # 0.053 / 0.5
        self.assertIn("Relative quality score 0.11 (1.00 = the reference run; higher is better)", cts); self.assertIn("in an independent reading: 0.500 per 1,000", cts)
        ms = {m.get("type"): m.get("quantity") for m in notes[1].findall(f"{NS}measure")}
        self.assertEqual((ms["retest_words"], ms["retest_passages"], ms["retest_passed_second"], ms["retest_all_matched"], ms["retest_agreed_second"]), ("2000", "3", "1", "1", "5"))
        self.assertEqual(export.quality_parts_of(root)[0]["retest_agreed_second"], 5)   # read back for a ranged export
        notes, cts, _ = run(Q, EV, reading={**READING, "final_sha": "old"})       # a reading of an earlier text (repaired since): not of this book, not used
        self.assertIn("no independent reading yet", notes[0].text); self.assertNotIn("independent reading of the finished text", notes[0].text)
        notes, cts, _ = run(Q, EV, gate={"open_33_per_1000_words": 0.053, "p_max": 0.05, "basis": "repair"}, reading=READING)   # the reference is not a reading yet
        self.assertIn("No relative score yet: the reference run's own independent reading is pending.", notes[0].text); self.assertNotIn("Relative quality score", cts)
        notes, cts, _ = run(Q, EV, reading={**READING, "all_reviewers": {"first": 1, "second": 0, "matched": 0}})   # the reading finds no all-reviewer issue
        self.assertIn("No open all-reviewer issue in the reading: above every finite relative quality score", notes[0].text); self.assertIn("No open all-reviewer issue", cts)
        notes, cts, _ = run({**Q, "open_issues": {}, "reviewers": 0, "effort": "low"})   # effort low: nobody reviewed
        self.assertIn("Quality: not reviewed", notes[0].text); self.assertIn("Not reviewed at this effort level", cts)
        notes, cts, _ = run(Q, EV, gate=None, reading=READING)                   # a work outside the queue: the reading's figures, no reference
        self.assertNotIn("Relative quality score", notes[0].text); self.assertNotIn("No relative score yet", notes[0].text); self.assertIn("0.500 per 1,000", notes[0].text)
        notes, cts, _ = run(None)                                                # never assembled: the note says so
        self.assertEqual(len(notes), 0); self.assertNotIn("per 1,000", cts)

    def test_a_scheme_citing_through_the_edition_type_cites_the_translation_through_its_own(self):
        """A Greek file whose XPaths run through `tei:div[@type='edition']` (198 of the 213 PTA Greek files,
        10 First1K files): the copied scheme says `@type='translation'`, the type of the written file's top
        division, and the written file resolves by its own scheme, as the viewer reads it."""
        clone, work = make_clone(), make_export_work(self.P)
        typed = GREEK_FILE.replace("tei:body/tei:div/", "tei:body/tei:div[@type='edition']/")
        self.assertEqual(typed.count("@type='edition'"), 2)
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "w").write(typed)
        export.export(work, clone)
        NS = "{http://www.tei-c.org/ns/1.0}"
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        pats = root.find(f".//{NS}refsDecl[@n='CTS']").findall(f"{NS}cRefPattern")
        self.assertTrue(all("@type='translation'" in p.get("replacementPattern") for p in pats))
        self.assertEqual(list(export.resolve(root, pats)), ["1.1", "1.2", "2.1a"])

    def test_the_output_licence_follows_the_source_files_licence(self):
        """The translation's licence is the kit's CC BY-SA 4.0 for a source whose header states CC BY or CC BY-SA, or
        none; CC BY-NC-SA 4.0 for a non-commercial source; a no-derivatives source refuses the export. The
        digital-source bibl names the source's own licence as the file states it."""
        NS = "{http://www.tei-c.org/ns/1.0}"
        def run(lic_target):
            clone = make_clone(); wd = f"{clone}/data/tlg9999/tlg001"
            avail = (f'<publicationStmt><availability><licence target="{lic_target}">Lex</licence></availability></publicationStmt>'
                     if lic_target else "")
            open(f"{wd}/tlg9999.tlg001.test-grc1.xml", "w").write(GREEK_FILE.replace("</titleStmt>", "</titleStmt>" + avail))
            export.export(make_export_work(self.P), clone)
            root = ET.parse(f"{wd}/tlg9999.tlg001.kit-eng1.xml").getroot()
            lic = root.find(f".//{NS}publicationStmt/{NS}availability/{NS}licence")
            bibl = root.find(f".//{NS}sourceDesc/{NS}bibl[@type='digital-source']").text
            return lic.get("target"), lic.text, bibl
        BY, BYSA, NC, ND = (f"https://creativecommons.org/licenses/{x}/4.0/" for x in ("by", "by-sa", "by-nc-sa", "by-nd"))
        for src in (BY, BYSA):
            target, text, bibl = run(src)
            self.assertEqual(target, BYSA); self.assertIn("Attribution-ShareAlike", text); self.assertIn(f"source licence {src}", bibl)
        target, text, bibl = run(NC)
        self.assertEqual(target, NC); self.assertIn("NonCommercial-ShareAlike", text); self.assertIn(f"source licence {NC}", bibl)
        target, text, bibl = run("")
        self.assertEqual(target, BYSA); self.assertIn("source licence not stated in the file", bibl)
        with self.assertRaises(SystemExit) as cm: run(ND)
        self.assertIn("forbids derivative works", str(cm.exception))

    def test_licence_family_reads_urls_and_words(self):
        """A licence named by URL (any version or port, "…/licenses/by-nc-sa/3.0/de/") or by its Creative Commons
        words ("Attribution-NonCommercial 3.0 de"); not a CC licence: no family."""
        self.assertEqual(export.licence_family("https://creativecommons.org/licenses/by-nc-sa/3.0/de/"), ["by", "nc", "sa"])
        self.assertEqual(export.licence_family("http://creativecommons.org/licenses/by/4.0/"), ["by"])
        self.assertEqual(export.licence_family("Attribution-NonCommercial 3.0 de"), ["by", "nc"])
        self.assertEqual(export.licence_family("Attribution-ShareAlike 4.0 International"), ["by", "sa"])
        self.assertEqual(export.licence_family("All rights reserved"), [])
        self.assertEqual(export.licence_family(""), [])

    def test_a_work_in_several_edition_files_is_one_translation(self):
        """Greek Anthology (tlg7000): five Perseus volume files of one work. One file per edition under the
        work's translation name overwrote the others and left books 13–16 alone in the viewer (2026-11-09).
        The editions' passages now go into one translation file in the work's order (numbered slices by
        their numbers, else file order: `ordered_roots`); a different scheme or a reference in two files
        is refused."""
        clone = make_clone(); wd = f"{clone}/data/tlg9999/tlg001"
        URN2 = URN.replace("test-grc1", "test-grc2")
        second = GREEK_FILE.replace(URN, URN2).replace('subtype="book" n="1">', 'subtype="book" n="3">').replace('subtype="book" n="2">', 'subtype="book" n="4">')
        open(f"{wd}/tlg9999.tlg001.test-grc2.xml", "w").write(second)
        P2 = [{"ref": "3.1", "text": "Three one.", "kind": "p", "notes": []}, {"ref": "3.2", "text": "Three two.", "kind": "p", "notes": []},
              {"ref": "4.1a", "text": "Four.", "kind": "p", "notes": []}]
        work = make_export_work(self.P)
        write_json(f"{work}/out/opus.cts.json", [{"edition_urn": URN, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": self.P},
                                                 {"edition_urn": URN2, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": P2}])
        export.export(work, clone)
        self.assertEqual(sorted(f for f in os.listdir(wd) if "kit-eng" in f), ["tlg9999.tlg001.kit-eng1.xml"])
        root = ET.parse(f"{wd}/tlg9999.tlg001.kit-eng1.xml").getroot(); NS = "{http://www.tei-c.org/ns/1.0}"
        pats = root.find(f".//{NS}refsDecl[@n='CTS']").findall(f"{NS}cRefPattern")
        self.assertEqual(list(export.resolve(root, pats)), ["1.1", "1.2", "2.1a", "3.1", "3.2", "4.1a"])
        self.assertEqual(len(root.findall(f".//{NS}sourceDesc/{NS}bibl[@type='digital-source']")), 2)
        self.assertEqual(read_text(f"{wd}/__cts__.xml").count("<ti:translation"), 1)
        msg = read_text(f"{work}/COMMIT_MSG.txt"); self.assertIn("(from test-grc1)", msg); self.assertIn("(from test-grc2)", msg)
        # the manifest lists the file with books 3–4 first: the translation still puts books 1–2 first
        write_json(f"{work}/out/opus.cts.json", [{"edition_urn": URN2, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": P2},
                                                 {"edition_urn": URN, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": self.P}])
        export.export(work, clone)
        root = ET.parse(f"{wd}/tlg9999.tlg001.kit-eng1.xml").getroot()
        self.assertEqual(list(export.resolve(root, pats)), ["1.1", "1.2", "2.1a", "3.1", "3.2", "4.1a"])
        # a reference in two files of the work
        write_json(f"{work}/out/opus.cts.json", [{"edition_urn": URN, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": self.P},
                                                 {"edition_urn": URN2, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": self.P}])
        open(f"{wd}/tlg9999.tlg001.test-grc2.xml", "w").write(GREEK_FILE.replace(URN, URN2))
        with self.assertRaises(SystemExit) as cm: export.export(work, clone)
        self.assertIn("two edition files", str(cm.exception))
        # files citing by different schemes (the second cites its chapters through another element)
        open(f"{wd}/tlg9999.tlg001.test-grc2.xml", "w").write(second.replace("tei:div[@n='$1']/tei:div[@n='$2']", "tei:div[@n='$1']/tei:p[@n='$2']"))
        with self.assertRaises(SystemExit) as cm: export.export(work, clone)
        self.assertIn("different schemes", str(cm.exception))
        # the second declares the books only: its chapters, nested under them, extend its scheme to the first's
        open(f"{wd}/tlg9999.tlg001.test-grc2.xml", "w").write(re.sub(r'<cRefPattern n="chapter".*?/>\n', "", second, flags=re.S))
        write_json(f"{work}/out/opus.cts.json", [{"edition_urn": URN, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": self.P},
                                                 {"edition_urn": URN2, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": P2}])
        export.export(work, clone)
        self.assertEqual(list(export.resolve(ET.parse(f"{wd}/tlg9999.tlg001.kit-eng1.xml").getroot(), pats)), ["1.1", "1.2", "2.1a", "3.1", "3.2", "4.1a"])
        # the same depth and XPaths, a level named differently per file (the volumes of a PTA commentary,
        # "commentary" and "chapter|commentary"): one translation, the level named by the union of the names
        open(f"{wd}/tlg9999.tlg001.test-grc2.xml", "w").write(second.replace('<cRefPattern n="book"', '<cRefPattern n="volume"'))
        write_json(f"{work}/out/opus.cts.json", [{"edition_urn": URN, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": self.P},
                                                 {"edition_urn": URN2, "work_urn": "urn:cts:greekLit:tlg9999.tlg001", "passages": P2}])
        export.export(work, clone)
        root = ET.parse(f"{wd}/tlg9999.tlg001.kit-eng1.xml").getroot()
        pats = root.find(f".//{NS}refsDecl[@n='CTS']").findall(f"{NS}cRefPattern")
        self.assertEqual([p.get("n") for p in sorted(pats, key=lambda p: p.get("n"))], ["book|volume", "chapter"])
        self.assertEqual(list(export.resolve(root, pats)), ["1.1", "1.2", "2.1a", "3.1", "3.2", "4.1a"])
        top = root.find(f"{NS}text/{NS}body/{NS}div")
        self.assertEqual({d.get("subtype") for d in top.findall(f"{NS}div")}, {"book|volume"})
        # the files list the same witness under the same xml:id (each volume of a commentary describes the
        # manuscripts again): the header keeps every description and each id once, since libxml2, the
        # viewer's parser, refuses a document defining an id twice and the viewer dropped the file
        wit = lambda folios: f'<listWit><witness xml:id="P"><abbr>P</abbr> Insula, {folios}</witness></listWit></sourceDesc>'
        open(f"{wd}/tlg9999.tlg001.test-grc1.xml", "w").write(GREEK_FILE.replace("</sourceDesc>", wit("ff. 1-10")))
        open(f"{wd}/tlg9999.tlg001.test-grc2.xml", "w").write(second.replace("</sourceDesc>", wit("ff. 11-20")))
        export.export(work, clone)
        root = ET.parse(f"{wd}/tlg9999.tlg001.kit-eng1.xml").getroot()
        self.assertEqual(export.duplicate_ids(root), [])
        wits = root.findall(f".//{NS}sourceDesc/{NS}listWit/{NS}witness")
        self.assertEqual(len(wits), 2); self.assertEqual([w.get(export.XML_ID) for w in wits], ["P", None])
        self.assertEqual(export.duplicate_ids(ET.fromstring('<a><b xml:id="x"/><c><d xml:id="x"/><e xml:id="y"/></c></a>')), ["x"])

    def test_a_text_group_without_its_inventory_file_gets_one(self):
        """The viewer's resolver lists a group's works only under `data/<group>/__cts__.xml` and drops a
        group directory without it silently (one PTA group, upstream too). The exporter writes the file
        when it is missing, named by the work's author, else by the work file's dc:creator, else by the
        group id; an existing file is left alone; a dry run keeps the copy in the work directory only."""
        clone, work = make_clone(), make_export_work(self.P); gf = f"{clone}/data/tlg9999/__cts__.xml"
        self.assertFalse(os.path.exists(gf))
        export.export(work, clone)
        g = ET.parse(gf).getroot(); TI = "{http://chs.harvard.edu/xmlns/cts}"
        self.assertEqual((g.get("urn"), g.findtext(f"{TI}groupname")), ("urn:cts:greekLit:tlg9999", "Auctor"))
        self.assertIn(gf, read_text(f"{work}/COMMIT_MSG.txt"))
        before = read_text(gf); export.export(work, clone); self.assertEqual(read_text(gf), before)
        # an existing group file is not touched
        open(gf, "w").write(before.replace("Auctor", "Nomen Vetus")); export.export(work, clone)
        self.assertEqual(read_text(gf), before.replace("Auctor", "Nomen Vetus"))
        # no author known to the kit: the work file's creator; a dry run writes nothing into the clone
        clone, work = make_clone(), make_export_work(self.P, {"author": ""}); gf = f"{clone}/data/tlg9999/__cts__.xml"
        cts = f"{clone}/data/tlg9999/tlg001/__cts__.xml"
        text = read_text(cts)
        open(cts, "w").write(text.replace("</ti:title>", '</ti:title><dc:creator xmlns:dc="http://purl.org/dc/elements/1.1/">Scriptor\n   Ignotus</dc:creator>'))
        export.export(work, clone, dry=True)
        self.assertFalse(os.path.exists(gf)); self.assertIn("Scriptor Ignotus", read_text(f"{work}/export/tlg9999.__cts__.xml"))
        export.export(work, clone)
        self.assertEqual(ET.parse(gf).getroot().findtext(f"{TI}groupname"), "Scriptor Ignotus")

    def test_a_cited_back_matter_division_owes_no_english(self):
        """An edition's index of words or addenda cited as a book of the work: the adapter never reads
        it, so the exporter's completeness check must not count its Greek as passages without English.
        A division of the text itself without English still refuses the export."""
        clone, work = make_clone(), make_export_work(self.P); wd = f"{clone}/data/tlg9999/tlg001"
        index = ('<div type="textpart" subtype="book" n="3"><head>INDEX VERBORUM</head>'
                 '<div type="textpart" subtype="chapter" n="1"><p>ἄγω 1.1 βαίνω 2.1a</p></div></div>\n'
                 '<div type="textpart" subtype="book" n="4"><head>ADDENDA ET CORRIGENDA</head>'
                 '<div type="textpart" subtype="chapter" n="1"><p>1.2 lege γε</p></div></div>\n')
        open(f"{wd}/tlg9999.tlg001.test-grc1.xml", "w").write(GREEK_FILE.replace("</div></body>", index + "</div></body>"))
        export.export(work, clone)                                   # the indices are no missing passages
        root = ET.parse(f"{wd}/tlg9999.tlg001.kit-eng1.xml").getroot(); NS = "{http://www.tei-c.org/ns/1.0}"
        pats = root.find(f".//{NS}refsDecl[@n='CTS']").findall(f"{NS}cRefPattern")
        self.assertEqual(list(export.resolve(root, pats)), ["1.1", "1.2", "2.1a"])
        text = ('<div type="textpart" subtype="book" n="3"><head>ΒΙΒΛΙΟΝ Γ</head>'
                '<div type="textpart" subtype="chapter" n="1"><p>ἄγω τὸν βοῦν.</p></div></div>\n')
        open(f"{wd}/tlg9999.tlg001.test-grc1.xml", "w").write(GREEK_FILE.replace("</div></body>", text + "</div></body>"))
        with self.assertRaises(SystemExit) as cm: export.export(work, clone)
        self.assertIn("have no English", str(cm.exception)); self.assertIn("3.1", str(cm.exception))

    def test_export_follows_the_metadata_files_namespace_prefix(self):
        """One Perseus work (Chariton) writes its __cts__.xml with the `cts:` prefix instead of `ti:`;
        the entry is added before that file's closing work element with the same prefix."""
        clone, work = make_clone(), make_export_work(self.P)
        cts_path = f"{clone}/data/tlg9999/tlg001/__cts__.xml"
        open(cts_path, "w").write(CTS_XML.replace("ti:", "cts:").replace("xmlns:ti=", "xmlns:cts="))
        export.export(work, clone)
        cts = read_text(cts_path)
        self.assertEqual(cts.count("<cts:translation"), 1); self.assertNotIn("ti:", cts)
        self.assertLess(cts.index("<cts:translation"), cts.index("</cts:work>"))
        self.assertIn("kit translation", cts); self.assertIn("Opus Testum", cts)
        export.export(work, clone)
        self.assertEqual(read_text(cts_path).count("<cts:translation"), 1)
        self.assertEqual(export.cts_prefix("<work urn='x'>"), "")

    def test_partial_translation_is_refused_unless_range_or_flag(self):
        clone = make_clone()
        work = make_export_work(self.P[:2])
        with self.assertRaises(SystemExit): export.export(work, clone)
        self.assertFalse(os.path.exists(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml"))
        export.export(work, clone, allow_partial=True)
        self.assertTrue(os.path.exists(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml"))
        ranged = make_export_work(self.P[:2]); cfg = read_json(f"{ranged}/work.json"); cfg["source"]["range"] = "1"; write_json(f"{ranged}/work.json", cfg)
        export.export(ranged, make_clone(), dry=True)

    def test_a_passage_without_words_owes_no_english(self):
        """Dio Chrysostom 11.138 is a lone full stop in the source: the chunker skips a block without a
        countable word, so the exporter must not refuse the translation for lacking its English."""
        clone = make_clone()
        f = f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml"
        src = read_text(f).replace("<p>γ δ</p>", "<p>.</p>")
        with open(f, "w", encoding="utf-8") as fh: fh.write(src)
        work = make_export_work([self.P[0], self.P[2]])                   # no English for 1.2
        export.export(work, clone)
        self.assertTrue(os.path.exists(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml"))
        with self.assertRaises(SystemExit): export.export(make_export_work([self.P[0], self.P[1]]), clone)   # 2.1a has words

    def test_a_division_that_is_the_editors_prose_throughout_owes_no_english(self):
        """Chapter 1.2 of the source is the editor's German excursus quoting the Greek at every step: each
        paragraph keeps Greek words over a quarter of its Latin-script ones, so the paragraph rule keeps it,
        while the division holds fifty or more Latin-script words and more than its Greek. The adapter leaves
        the division out (`sources.editors_divisions`) and the exporter, asking the same of the same blocks,
        owes no English for it. A division whose Greek outweighs its Latin is the author's and owes English."""
        excursus = "".join("<p>Damit sind die Worte des Autors erklärt: ὁ ποταμὸς ῥεῖ ἐπὶ τὴν θάλασσαν ἀεί. Denn nach der Lehre der Alten mifst eine Zahl die andere, wenn sie τὸν ἀριθμὸν μετρεῖ ohne Rest.</p>" for _ in range(6))
        clone = make_clone()
        f = f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml"
        src = read_text(f).replace("<p>γ δ</p>", excursus)
        with open(f, "w", encoding="utf-8") as fh: fh.write(src)
        export.export(make_export_work([self.P[0], self.P[2]]), clone)                     # no English for 1.2
        self.assertTrue(os.path.exists(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml"))
        greek = "<p>" + "ἄλφα βῆτα γάμμα δέλτα ἔψιλον ζῆτα ἦτα θῆτα ἰῶτα κάππα " * 20 + "</p>"
        clone = make_clone(); f = f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml"
        src = read_text(f).replace("<p>γ δ</p>", excursus + greek)                      # the chapter's Greek outweighs the editor's Latin
        with open(f, "w", encoding="utf-8") as fh: fh.write(src)
        with self.assertRaises(SystemExit): export.export(make_export_work([self.P[0], self.P[2]]), clone)

    def test_a_heading_line_of_a_paragraphs_length_is_a_paragraph(self):
        """A model opens a continuation with "## " and the whole paragraph follows on the line: a heading
        of more than HEAD_WORDS words is written as a paragraph, a short one as a head (export.leaf_content)."""
        long = "## " + "word " * 45
        xml = "".join(export.leaf_content({"ref": "1.1", "text": "## A short title\n\n" + long.strip() + "\n\nAnother paragraph.", "kind": "p", "notes": []}))
        self.assertIn("<head>A short title</head>", xml)
        self.assertNotIn("<head>word", xml); self.assertIn("<p>word word", xml); self.assertIn("<p>Another paragraph.</p>", xml)
        xml = "".join(export.leaf_content({"ref": "1.2", "text": "## Title\nFirst line of the text.", "kind": "p", "notes": []}))
        self.assertEqual(xml, "<head>Title</head><p>First line of the text.</p>")

    def test_empty_passage_and_dry_run(self):
        clone = make_clone()
        bad = make_export_work(self.P[:2] + [{"ref": "2.1a", "text": "  ", "kind": "p", "notes": []}])
        with self.assertRaises(SystemExit): export.export(bad, clone)
        work = make_export_work(self.P)
        export.export(work, clone, dry=True)
        self.assertFalse(os.path.exists(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml"))
        self.assertTrue(os.path.exists(f"{work}/export/tlg9999.tlg001.kit-eng1.xml"))


if __name__ == "__main__":
    unittest.main()


class TestRestoreMarks(unittest.TestCase):
    """Citation markers a model rewrote as headings are put back deterministically; rewrites never lose them."""
    def setUp(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_offline import make_work
        self.w = kit.Work(make_work({"source_lang": "grc", "source_lang_name": "Greek", "title": "T", "author": "A", "cite_marks": ["⟦", "⟧"]}))
    def test_restore(self):
        w = self.w; src = "⟦8.7.1⟧ α β.\n\n⟦8.8.1⟧ γ.\n\n⟦8.9.1⟧ δ."
        tgt = "## 8.7.1 Every nature.\n\n**8.8.1** Second.\n\n8.9.1. Third."
        out = kit.restore_marks(w, src, tgt)
        self.assertEqual(w.cite_ids(out), ["8.7.1", "8.8.1", "8.9.1"]); self.assertTrue(kit.cites_ok(w, src, out))
        self.assertEqual(out.split("\n\n")[0], "⟦8.7.1⟧ Every nature."); self.assertEqual(out.split("\n\n")[2], "⟦8.9.1⟧ Third.")
        self.assertEqual(kit.restore_marks(w, src, "no references here"), "no references here")   # nothing matches: unchanged
        self.assertEqual(kit.restore_marks(w, src, "⟦8.7.1⟧ a\n\n⟦8.8.1⟧ b\n\n⟦8.9.1⟧ c"), "⟦8.7.1⟧ a\n\n⟦8.8.1⟧ b\n\n⟦8.9.1⟧ c")
        self.assertFalse(kit.cites_ok(w, src, "⟦8.7.1⟧ a only"))
        self.assertEqual(kit.restore_marks(w, src, "In 8.7.1 the text says"), "In 8.7.1 the text says")   # a reference mid-sentence is not a marker
    def test_a_line_by_line_source_is_relabelled_by_line(self):
        """Greek Anthology 7.212–213 (tlg7000): ten verse lines rendered one for one, every one marked
        ⟦7.212⟧ where the Greek has four lines of 7.212 and six of 7.213; the passage check could not
        judge it, assembly folded the first line into ⟦7.212-7.213⟧ and the exporter refused 7.212 cited
        twice. Same line count: the markers follow the lines. Another line count: left to the checks."""
        w = self.w; M = w.mark
        src = f"{M('7.212')} α\n{M('7.212')} β\n{M('7.213')} γ\n{M('7.213')} δ"
        self.assertEqual(kit.restore_marks(w, src, f"{M('7.212')} a\n{M('7.212')} b\n{M('7.212')} c\n{M('7.212')} d"),
                         f"{M('7.212')} a\n{M('7.212')} b\n{M('7.213')} c\n{M('7.213')} d")
        self.assertEqual(kit.restore_marks(w, src, f"{M('7.212')} a\n\n{M('7.212')} b\n{M('7.212')} c\nd"),     # blank lines stay; an unmarked line is relabelled too
                         f"{M('7.212')} a\n\n{M('7.212')} b\n{M('7.213')} c\n{M('7.213')} d")
        three = f"{M('7.212')} a b\n{M('7.212')} c\n{M('7.212')} d"
        self.assertEqual(kit.restore_marks(w, src, three), three)                                           # three lines for four: not by position
        right = f"{M('7.212')} a\n{M('7.212')} b\n{M('7.213')} c\n{M('7.213')} d\n"
        self.assertEqual(kit.restore_marks(w, src, right), right)                                           # already right: untouched
        hm = w.cfg["heading_marker"]
        src_h = f"{M('3')} {hm} Title\n{M('3')} α\n{M('4')} β"
        self.assertEqual(kit.restore_marks(w, src_h, f"## Title\n{M('2')} a\n{M('2')} b"), f"{M('3')} ## Title\n{M('3')} a\n{M('4')} b")
        prose = f"{M('1')} α β. γ δ. {M('2')} ε."                                                           # markers inside a line: not line by line
        self.assertEqual(kit.restore_marks(w, prose, f"{M('1')} a b. c d. e."), f"{M('1')} a b. c d. e.")
        self.assertEqual(kit.cite_problems(["Passage x", "Citation markers y", "Terminology: z"]), ["Passage x", "Citation markers y"])
    def test_force_marks_folds_dropped_markers_into_ranges(self):
        w = self.w; M = w.mark
        src = f"{M('48')} α\n{M('49')} β"
        self.assertEqual(kit.force_marks(w, src, "## Lykinos:\nEnglish"), f"{M('48-49')} ## Lykinos:\nEnglish")   # all dropped: one range at the start
        src3 = f"{M('1')} α {M('2')} β {M('3')} γ {M('4')} δ"
        self.assertEqual(kit.force_marks(w, src3, f"{M('1')} one two three {M('4')} four"), f"{M('1-3')} one two three {M('4')} four")
        self.assertEqual(kit.force_marks(w, src3, f"one {M('2')} two three four"), f"{M('1')} one {M('2-4')} two three four")
        self.assertEqual(kit.force_marks(w, src3, f"{M('1')} a {M('2')} b {M('3')} c {M('4')} d"), f"{M('1')} a {M('2')} b {M('3')} c {M('4')} d")   # nothing missing: unchanged
    def test_force_marks_makes_no_range_of_one_reference(self):
        """Eusebius, Life of Constantine: fourteen table-of-contents entries all cited ⟦1.TOC.2⟧; the
        draft dropped every marker and the folded marker was ⟦1.TOC.2-1.TOC.2⟧, a second passage of the
        same reference that the exporter refused as out of order. A run of one reference is that reference."""
        w = self.w; M = w.mark
        src = f"{M('1.TOC.2')} α\n{M('1.TOC.2')} β\n{M('1.TOC.2')} γ"
        self.assertEqual(kit.force_marks(w, src, "## 85. one\n## 86. two\n## 87. three"), f"{M('1.TOC.2')} ## 85. one\n## 86. two\n## 87. three")
        self.assertEqual(kit.force_marks(w, src, f"{M('1.TOC.2')} one two three"), f"{M('1.TOC.2')} one two three")       # kept once: nothing missing
        src2 = f"{M('1')} α {M('2')} β {M('2')} γ"
        self.assertEqual(kit.force_marks(w, src2, f"{M('1')} a b c"), f"{M('1-2')} a b c")                             # a real run still widens
        src3 = f"{M('1')} α\n{M('1')} β\n{M('2')} γ"                                                                   # a widened marker's later repeats (verse lines) join the range
        self.assertEqual(kit.force_marks(w, src3, f"{M('1')} a\n{M('1')} b\n{M('1')} c"), f"{M('1-2')} a\nb\nc")

    def test_cites_kept(self):
        before = {"mech_hard": ["Greek is suspiciously short (0.1 words per Greek word): something is probably omitted."]}
        after = {"mech_hard": ["Citation markers must be copied unchanged, once each, in the same order as the Greek: missing ⟦8.7.1⟧."]}
        self.assertFalse(kit.cites_kept(before, after)); self.assertTrue(kit.cites_kept(after, before)); self.assertTrue(kit.cites_kept(before, before))


class TestForeignMarkers(unittest.TestCase):
    """A marker in a final text that is not the chunk's own is not a passage start (Philostratus
    Imagines: a model copied the prompt's example ⟦3.12.4⟧ into a two-level work; Cebes: a heading
    marker left in place became a passage "#")."""
    def setUp(self):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from test_offline import make_work
        self.w = kit.Work(make_work({"source_lang": "grc", "source_lang_name": "Greek", "title": "T", "author": "A", "cite_marks": ["⟦", "⟧"], "heading_marker": "⟦#⟧"}))   # as sources.from_cts sets it
    def test_foreign_markers_removed_text_kept(self):
        w = self.w
        c = {"id": "U000.028", "source": URN + ":1.17", "text": "⟦#⟧ ΒΑΚΧΑΙ\n\n⟦1.17⟧ α β γ δ.", "refs": [["1.17", "p"]]}
        out, n = kit.drop_foreign_marks(w, c, "## BACCHAE\n\n⟦1.17⟧ It is written here ⟦3.12.4⟧; and not only the madness.")
        self.assertEqual((out, n), ("## BACCHAE\n\n⟦1.17⟧ It is written here; and not only the madness.", 1))
        cited = {}; kit.add_passages(w, cited, c, out, "")
        self.assertEqual(list(cited[URN]), ["1.17"]); self.assertIn("and not only the madness", cited[URN]["1.17"]["text"])
        out, n = kit.drop_foreign_marks(w, c, "⟦#⟧ BACCHAE\n\n⟦1.17⟧ text")       # heading marker left in place: no passage "#"
        self.assertEqual((out, n), ("BACCHAE\n\n⟦1.17⟧ text", 1))
        c3 = {"id": "U001.001", "source": URN + ":1-3", "text": "⟦1⟧ α ⟦2⟧ β ⟦3⟧ γ", "refs": [["1", "p"], ["2", "p"], ["3", "p"]]}
        self.assertEqual(kit.drop_foreign_marks(w, c3, "⟦1-3⟧ all three"), ("⟦1-3⟧ all three", 0))     # force_marks range: own
        self.assertEqual(kit.drop_foreign_marks(w, c3, "⟦2-2⟧ a ⟦3⟧ b"), ("⟦2⟧ a ⟦3⟧ b", 0))          # a range of one reference is that reference
        self.assertEqual(kit.drop_foreign_marks(w, c3, "⟦1⟧ a ⟦2+⟧ b ⟦3⟧ c"), ("⟦1⟧ a ⟦2+⟧ b ⟦3⟧ c", 0))   # continuation: own
        self.assertEqual(kit.drop_foreign_marks(w, c3, "⟦1⟧ a ⟦7⟧ b ⟦3⟧ c")[1], 1)                      # invented reference

    def test_a_passage_rendered_only_as_headings_is_text_where_the_source_has_no_heading(self):
        w = self.w
        c = {"id": "U000.001", "source": URN + ":1.1-1.4", "refs": [["1.1", "p"], ["1.2", "p"], ["1.3", "v"], ["1.3", "v"], ["1.4", "p"]],
             "text": "⟦1.1⟧ [α΄. Περὶ τῶν φίλων.] Ἦλθεν ὁ ἀνὴρ καὶ εἶπε.\n⟦1.2⟧ ⟦#⟧ Περὶ τῶν ξένων.\n⟦1.3⟧ “ὁρᾶτε δύο,”\n“ἔφη τότε.”\n⟦1.4⟧ εἰς τὸν αὐτόν\n\nμένει ἔτι καὶ λέγει."}
        out = ("⟦1.1⟧ ## [1. On friends.] The man came and spoke.\n"            # a chapter rendered as one heading line: text
               "⟦1.2⟧ ## On strangers.\n"                                      # the source has a heading marker: a heading
               "⟦1.3⟧ ## “see two,”\n## “he said then.”\n"                     # every verse of a quoted speech marked: text, lines kept
               "⟦1.4⟧ ## to the same\nHe still waits and speaks.")              # a heading before other text (a lemma): stays
        cited = {}; n = kit.add_passages(w, cited, c, out, "")
        self.assertEqual(n, 2)
        self.assertEqual(cited[URN]["1.1"]["text"], "[1. On friends.] The man came and spoke.")
        self.assertEqual(cited[URN]["1.2"]["text"], "## On strangers.")
        self.assertEqual(cited[URN]["1.3"]["text"], "“see two,”\n“he said then.”")
        self.assertEqual(cited[URN]["1.4"]["text"], "## to the same\nHe still waits and speaks.")
        self.assertEqual(kit.source_heads(w, c), {"1.1": 0, "1.2": 1, "1.3": 0, "1.4": 0})


VERSE_FILE = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>Test</title></titleStmt>
<sourceDesc><biblStruct><monogr><editor>Ed.</editor><title>Opus</title><imprint><date>1900</date></imprint></monogr></biblStruct></sourceDesc></fileDesc>
<encodingDesc><refsDecl n="CTS">
<cRefPattern n="line" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div//tei:l[@n='$1'])"/>
</refsDecl></encodingDesc></teiHeader>
<text><body><div type="edition" n="%s" xml:lang="grc">
<head type="cast">Α, Β</head>
<sp><speaker>Α</speaker><l n="1">α α</l><l n="2">β β</l><l n="3">γ γ</l></sp>
<l n="4">δ δ</l>
</div></body></text></TEI>""" % URN


LG_FILE = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>Test</title></titleStmt>
<sourceDesc><biblStruct><monogr><editor>Ed.</editor><title>Opus</title><imprint><date>1900</date></imprint></monogr></biblStruct></sourceDesc></fileDesc>
<encodingDesc><refsDecl n="CTS">
<cRefPattern n="line" matchPattern="(\\w+).(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div/tei:div[@n='$1']/tei:lg/tei:l[@n='$2'])"/>
<cRefPattern n="section" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div/tei:div[@n='$1'])"/>
</refsDecl></encodingDesc></teiHeader>
<text><body><div type="edition" n="%s" xml:lang="grc"><div>
<div type="textpart" subtype="section" n="1"><head>Τίτλος</head><lg><l n="1">α α</l><l n="2">β β</l></lg></div>
<div type="textpart" subtype="section" n="2"><lg><l n="1">γ γ</l></lg></div>
</div></div></body></text></TEI>""" % URN


class TestSchemeWrappers(unittest.TestCase):
    """Dionysius son of Calliphon (tlg0069): the scheme cites lines inside an `lg` under each section
    div, and here an untyped div stands between the edition div and the sections. The exporter writes
    those uncited elements once per parent, so the scheme's own XPath finds the translation."""
    NS = "{http://www.tei-c.org/ns/1.0}"

    def test_uncited_elements_of_the_scheme_are_written_around_the_cited_ones(self):
        clone = make_clone()
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "w").write(LG_FILE)
        work = make_export_work([{"ref": "1.1", "text": "## Title\n\none", "kind": "v", "notes": []}, {"ref": "1.2", "text": "two", "kind": "v", "notes": []},
                                 {"ref": "2.1", "text": "three", "kind": "v", "notes": []}])
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        trans = root.find(f"{self.NS}text/{self.NS}body/{self.NS}div")
        self.assertEqual([(c.tag.split("}")[1], c.get("n"), c.get("type")) for c in trans], [("div", None, "textpart")])   # one unnumbered div holds the sections, typed so the reader renders it
        s1, s2 = list(trans[0])
        self.assertEqual([(c.tag.split("}")[1], c.get("n")) for c in s1], [("head", None), ("lg", None)])          # one lg per section, the heading before it
        self.assertEqual([(l.get("n"), l.text) for l in s1[1]], [("1", "one"), ("2", "two")])
        self.assertEqual([(l.get("n"), l.text) for l in s2[0]], [("1", "three")])
        levels, pats = export.scheme(ET.fromstring(LG_FILE))
        self.assertEqual(export.wrappers(pats, 2), [[("div", ' type="textpart"')], [("lg", "")]])
        self.assertEqual(export.wrappers(export.scheme(ET.fromstring(VERSE_FILE))[1], 1), [[]])                   # `//` needs no element
        aeschines = ET.fromstring(VERSE_FILE.replace("tei:body/tei:div//tei:l[@n='$1']", "tei:body//tei:div/tei:div[@n='$1']"))
        self.assertEqual(export.wrappers(export.scheme(aeschines)[1], 1), [[]])                                     # the edition div reached by `//` is no wrapper


class TestHeadingOnlyPassage(unittest.TestCase):
    """A passage that is only a heading (Ptolemy's table chapters) exports as its chapter's `head`."""
    NS = "{http://www.tei-c.org/ns/1.0}"

    def test_heading_only_passage_is_the_chapters_head(self):
        clone = make_clone()
        work = make_export_work([{"ref": "1.1", "text": "## 1. Table of chords.", "kind": "h", "notes": []},
                                 {"ref": "1.2", "text": "two", "kind": "p", "notes": []}, {"ref": "2.1a", "text": "three", "kind": "p", "notes": []}])
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        div = next(d for d in root.iter(f"{self.NS}div") if d.get("subtype") == "chapter" and d.get("n") == "1")
        self.assertEqual([(e.tag.split("}")[1], e.text) for e in div], [("head", "1. Table of chords.")])


NESTED_GREEK_FILE = GREEK_FILE.replace(
    """<cRefPattern n="chapter" matchPattern="(\\w+).(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1']/tei:div[@n='$2'])"/>
<cRefPattern n="book" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1'])"/>""",
    """<cRefPattern n="chapter" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1'])"/>""")
assert NESTED_GREEK_FILE != GREEK_FILE


class TestDeclarationShallowerThanText(unittest.TestCase):
    """A file whose refsDecl declares one level ("chapter") over books that hold chapter divs: the adapter
    cites by the extended scheme (sources.cts_patterns) and the exporter mirrors it, so the translation's
    refsDecl has both levels, named by the divisions' own subtypes, and the English nests as the Greek does."""
    NS = "{http://www.tei-c.org/ns/1.0}"

    def test_the_translation_carries_the_extended_scheme(self):
        clone = make_clone()
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "w").write(NESTED_GREEK_FILE)
        work = make_export_work([{"ref": "1.1", "text": "one one", "kind": "p", "notes": []}, {"ref": "1.2", "text": "one two", "kind": "p", "notes": []},
                                 {"ref": "2.1a", "text": "two one-a", "kind": "p", "notes": []}])
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        pats = root.find(f".//{self.NS}refsDecl[@n='CTS']").findall(f"{self.NS}cRefPattern")
        self.assertEqual([(c.get("n"), c.get("matchPattern")) for c in pats], [("chapter", "(\\w+)\\.(\\w+)"), ("book", "(\\w+)")])   # deepest first, as the files have them
        self.assertTrue(pats[0].get("replacementPattern").endswith("/tei:div[@n='$1']/tei:div[@n='$2'])"))
        books = [d for d in root.iter(f"{self.NS}div") if d.get("subtype") == "book"]
        self.assertEqual([b.get("n") for b in books], ["1", "2"])
        self.assertEqual([[c.get("n") for c in b if c.get("subtype") == "chapter"] for b in books], [["1", "2"], ["1a"]])


class TestRangeExport(unittest.TestCase):
    """A speech kept whole by the adapter (ref 1-3) is exported line by line when the English has one
    line per Greek line, else whole under its first line; either way the work counts as complete."""
    NS = "{http://www.tei-c.org/ns/1.0}"

    def run_export(self, text):
        clone = make_clone()
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "w").write(VERSE_FILE)
        work = make_export_work([{"ref": "1-3", "text": text, "kind": "v", "notes": ["*doubt*"]},
                                 {"ref": "4", "text": "four", "kind": "v", "notes": []}])
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        return {l.get("n"): l for l in root.iter(f"{self.NS}l")}, root

    def test_one_english_line_per_greek_line_is_aligned_by_line(self):
        ls, root = self.run_export("## Cast A, B\n\nA:\none\ntwo\nthree")
        self.assertEqual(list(ls), ["1", "2", "3", "4"])
        self.assertEqual("".join(ls["1"].itertext()), "A:one"); self.assertEqual(ls["1"].find(f"{self.NS}lb").tail, "one")
        self.assertEqual(ls["2"].text, "two"); self.assertEqual(ls["4"].text, "four")
        self.assertEqual(root.find(f".//{self.NS}head").text, "Cast A, B")
        self.assertEqual(len(root.find(f"{self.NS}text").findall(f".//{self.NS}note")), 1)        # the note stays with the first line

    def test_other_line_counts_keep_the_speech_under_its_first_line(self):
        ls, root = self.run_export("A:\none and two\nthree")
        self.assertEqual(list(ls), ["1", "4"])
        self.assertEqual("".join(ls["1"].itertext()), "A:one and twothree"); self.assertEqual(len(ls["1"].findall(f"{self.NS}lb")), 2)
        self.assertEqual(ls["1"].get("corresp"), f"{URN}:1 {URN}:2 {URN}:3")   # the file says which source lines the passage covers
        self.assertIsNone(ls["4"].get("corresp"))                               # a passage of its own reference alone says nothing
        ls, _ = self.run_export("A:\none\ntwo\nthree")
        self.assertTrue(all(l.get("corresp") is None for l in ls.values()))     # aligned line by line: nothing to say

    def test_prose_range_is_never_split_by_lines(self):
        clone = make_clone()
        work = make_export_work([{"ref": "1.1-1.2", "text": "## Lykinos:\nfirst\nsecond", "kind": "p", "notes": []},
                                 {"ref": "2.1a", "text": "end", "kind": "p", "notes": []}])
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        divs = [d.get("n") for d in root.iter(f"{self.NS}div") if d.get("subtype") == "chapter"]
        self.assertEqual(divs, ["1", "1a"])                     # 1.2 is covered by 1.1, not split off
        self.assertEqual(root.find(f".//{self.NS}head").text, "Lykinos:")
        cors = [d.get("corresp") for d in root.iter(f"{self.NS}div") if d.get("subtype") == "chapter"]
        self.assertEqual(cors[0], f"{URN}:1.1 {URN}:1.2"); self.assertIsNone(cors[1])   # a prose range says so too

    def test_a_reference_cited_twice_is_refused_by_name(self):
        clone = make_clone()
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "w").write(VERSE_FILE)
        work = make_export_work([{"ref": "1", "text": "one", "kind": "v", "notes": []}, {"ref": "1-1", "text": "again", "kind": "v", "notes": []},
                                 {"ref": "2-4", "text": "rest", "kind": "v", "notes": []}])
        with self.assertRaises(SystemExit) as cm: export.export(work, clone)
        self.assertIn("cited more than once: ['1']", str(cm.exception)); self.assertIn("first divergence at English passage 2", str(cm.exception))

    def test_a_passage_of_lacuna_dots_alone_is_refused_as_empty(self):
        clone = make_clone()
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "w").write(VERSE_FILE)
        work = make_export_work([{"ref": "1", "text": ". . . . . . . .", "kind": "v", "notes": []}, {"ref": "2-4", "text": "rest", "kind": "v", "notes": []}])
        with self.assertRaises(SystemExit) as cm: export.export(work, clone)
        self.assertIn("1 passage(s) without text", str(cm.exception))

    def test_a_greek_line_of_lacuna_dots_alone_may_stay_dots(self):
        """A verse line the edition prints as lacuna dots alone for lost lines (one `l` numbered for the
        range of lines lost) has no retained words and owes no English; aligned line by line, its English
        is the dots, and the export goes through. The refusal above stays for a Greek passage with words."""
        clone = make_clone()
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "w").write(VERSE_FILE.replace('<l n="2">β β</l>', '<l n="2">…… </l>'))
        work = make_export_work([{"ref": "1-3", "text": "A:\none\n……\nthree", "kind": "v", "notes": []}, {"ref": "4", "text": "four", "kind": "v", "notes": []}])
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        ls = {l.get("n"): l for l in root.iter(f"{self.NS}l")}
        self.assertEqual(list(ls), ["1", "2", "3", "4"]); self.assertEqual(ls["2"].text, "……"); self.assertEqual(ls["3"].text, "three")

    def test_is_label(self):
        self.assertTrue(export.is_label("Podagros:")); self.assertFalse(export.is_label("and so the chorus said to the king:"))


class TestRangedMerge(unittest.TestCase):
    """A work run book by book: each ranged export joins the file already in the clone under the same label."""
    NS = "{http://www.tei-c.org/ns/1.0}"

    def ranged_work(self, rng, passages):
        src = {"adapter": "cts", "repo": "/x/canonical-greekLit", "commit": "abc123", "fetched": "2026-11-06", "range": rng,
               "files": [{"path": "data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "sha256": "deadbeef"}]}
        return make_export_work([{"kind": "p", "notes": [], **p} for p in passages], {"source": src})

    def chapters(self, clone):
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        return [(d.get("n"), "".join(d.itertext()).strip()) for d in root.iter(f"{self.NS}div") if d.get("subtype") == "chapter"], root

    def test_books_exported_one_by_one_grow_one_file_in_the_greeks_order(self):
        clone = make_clone()
        export.export(self.ranged_work("2", [{"ref": "2.1a", "text": "epsilon zeta"}]), clone)          # book 2 first: no file yet, a plain ranged export
        self.assertEqual(self.chapters(clone)[0], [("1a", "epsilon zeta")])
        export.export(self.ranged_work("1", [{"ref": "1.1", "text": "alpha beta"}, {"ref": "1.2", "text": "gamma delta"}]), clone)
        ch, root = self.chapters(clone)
        self.assertEqual(ch, [("1", "alpha beta"), ("2", "gamma delta"), ("1a", "epsilon zeta")])             # book 1 placed before book 2
        self.assertEqual([d.get("n") for d in root.iter(f"{self.NS}div") if d.get("subtype") == "book"], ["1", "2"])
        export.export(self.ranged_work("1", [{"ref": "1.1", "text": "alpha beta anew"}]), clone)        # book 1 again: replaced whole, book 2 stays
        self.assertEqual(self.chapters(clone)[0], [("1", "alpha beta anew"), ("1a", "epsilon zeta")])
        export.export(self.ranged_work("1.2", [{"ref": "1.2", "text": "gamma delta back"}]), clone)     # a chapter alone goes into its book
        self.assertEqual(self.chapters(clone)[0], [("1", "alpha beta anew"), ("2", "gamma delta back"), ("1a", "epsilon zeta")])
        self.assertEqual(root.find(f"{self.NS}teiHeader").find(f".//{self.NS}title").text[:4], "Opus")

    def test_a_ranged_files_quality_record_sums_the_books_it_holds(self):
        """Each book's record stays in the header when another book joins; the paragraph sums them; a book
        exported again replaces its own record only."""
        clone = make_clone()
        def book(rng, passages, words, open_all):
            d = self.ranged_work(rng, passages)
            write_json(f"{d}/out/quality.json", {"source_words": words, "chunks": 1, "translated": 1, "reviewed": 1, "passed_review": 1,
                                                  "open_issues": {"3": open_all, "2": 0, "1": 0}, "dismissed": 0, "reviewers": 3, "effort": "high"})
            export.export(d, clone)
            root = self.chapters(clone)[1]
            return [n for n in root.iter(f"{self.NS}note") if n.get("type") == "quality"][0].text, export.quality_parts_of(root)
        text, parts = book("2", [{"ref": "2.1a", "text": "epsilon zeta"}], 1000, 1)
        self.assertEqual([p["n"] for p in parts], ["2"]); self.assertIn("1,000 source words", text)
        text, parts = book("1", [{"ref": "1.1", "text": "alpha beta"}], 1000, 0)
        self.assertEqual([(p["n"], p["source_words"], p["open_all"]) for p in parts], [("1", 1000, 0), ("2", 1000, 1)])
        self.assertIn("2,000 source words in 2 passages", text); self.assertIn("all reviewers agree on: 1 (0.500 per 1,000", text)
        self.assertIn("parts of the work that carry a record", text)
        text, parts = book("1", [{"ref": "1.1", "text": "alpha beta anew"}], 1500, 0)
        self.assertEqual([(p["n"], p["source_words"]) for p in parts], [("1", 1500), ("2", 1000)]); self.assertIn("2,500 source words", text)

    def test_a_ranged_file_says_which_books_it_holds_and_which_are_to_come(self):
        clone = make_clone()
        export.export(self.ranged_work("2", [{"ref": "2.1a", "text": "epsilon zeta"}]), clone)
        cov = lambda: [p.text for p in self.chapters(clone)[1].iter(f"{self.NS}p") if p.get("n") == "coverage"]
        self.assertEqual(cov(), ["Translated one top-level division at a time: this file holds 1 of the Greek's 2 (2); still to come: 1. The file grows as each is finished."])
        export.export(self.ranged_work("1", [{"ref": "1.1", "text": "alpha beta"}]), clone)
        self.assertEqual(cov(), ["Translated one top-level division at a time: this file holds 2 of the Greek's 2 (1–2); still to come: none. The file is complete."])
        self.assertEqual(export.compact(["1", "2", "3", "4", "5", "11", "12", "arg", "20"]), "1–5, 11–12, arg, 20")

    def test_a_chapter_whose_book_is_not_in_the_file_is_refused_by_name(self):
        clone = make_clone()
        export.export(self.ranged_work("1", [{"ref": "1.1", "text": "alpha beta"}]), clone)
        with self.assertRaises(SystemExit) as cm: export.export(self.ranged_work("2.1a", [{"ref": "2.1a", "text": "epsilon"}]), clone)
        self.assertIn("no division '2' to hold '2.1a'", str(cm.exception))
        with self.assertRaises(SystemExit): export.export(self.ranged_work("1-2.1a", [{"ref": "1.1", "text": "x"}]), clone)   # mixed levels

    def test_the_order_of_books_in_several_greek_files_places_a_merged_book(self):
        """A work in slices: books 11–12 in one Greek file, book 1 in the next (file-name order). The merge
        orders the books by their numbers, not as the files come, so book 1 goes before book 11."""
        book = lambda n, w: f'<div type="textpart" subtype="book" n="{n}"><div type="textpart" subtype="chapter" n="1"><p>{w}</p></div></div>'
        head = GREEK_FILE.split("<text>")[0]
        g1 = ET.fromstring(head + f'<text><body><div type="edition" n="{URN}" xml:lang="grc">{book(11, "α")}{book(12, "β")}</div></body></text></TEI>')
        g2 = ET.fromstring(head + f'<text><body><div type="edition" n="{URN}" xml:lang="grc">{book(1, "γ")}</div></body></text></TEI>')
        tr = lambda *bs: head.replace("Test", "Tr") + f'<text><body xml:base="u"><div n="u" type="translation" xml:lang="eng">{"".join(bs)}</div></body></text></TEI>'
        merged = export.merge_ranged(tr(book(1, "one")), tr(book(11, "eleven"), book(12, "twelve")), [g1, g2], "1")
        root = ET.fromstring(merged)
        self.assertEqual([d.get("n") for d in root.iter(f"{self.NS}div") if d.get("subtype") == "book"], ["1", "11", "12"])
        merged = export.merge_ranged(tr(book(12, "twelve anew")), merged, [g1, g2], "12")
        root = ET.fromstring(merged)
        self.assertEqual([(d.get("n"), "".join(d.itertext())) for d in root.iter(f"{self.NS}div") if d.get("subtype") == "book"], [("1", "one"), ("11", "eleven"), ("12", "twelve anew")])
        self.assertEqual(export.ordered_roots([g1, g2]), [g2, g1])
        # the coverage note follows the same order
        self.assertIn("holds 3 of the Greek's 3 (1, 11–12); still to come: none.", export.coverage_note(merged, [g1, g2]))
        # bundles of distinct works, whose top-level divisions overlap, keep the order given
        g3 = ET.fromstring(head + f'<text><body><div type="edition" n="{URN}" xml:lang="grc">{book(1, "δ")}{book(2, "ε")}</div></body></text></TEI>')
        self.assertEqual(export.ordered_roots([g1, g3, g2]), [g1, g3, g2])
        # a file without a numeric top-level division leaves the order alone
        g4 = ET.fromstring(head + f'<text><body><div type="edition" n="{URN}" xml:lang="grc">{book("praef", "ζ")}</div></body></text></TEI>')
        self.assertEqual(export.ordered_roots([g1, g4, g2]), [g1, g4, g2])
        with self.assertRaises(SystemExit): export.merge_ranged(tr(book(3, "x")), merged, [g1, g2], "3")   # not a book of the Greek

    def test_a_whole_export_still_replaces_the_file(self):
        clone = make_clone()
        export.export(self.ranged_work("2", [{"ref": "2.1a", "text": "epsilon zeta"}]), clone)
        export.export(make_export_work([{"ref": r, "text": t, "kind": "p", "notes": []} for r, t in (("1.1", "a"), ("1.2", "b"), ("2.1a", "c"))]), clone)
        self.assertEqual(self.chapters(clone)[0], [("1", "a"), ("2", "b"), ("1a", "c")])


class TestNumberedDivsBetweenLevels(unittest.TestCase):
    """A numbered element the scheme does not cite (a strophe div with @n inside a line-cited play) is
    not a reference part: line 2 inside strophe 1 is still "2", and the export is complete."""
    NS = "{http://www.tei-c.org/ns/1.0}"
    STROPHIC = VERSE_FILE.replace('<l n="2">β β</l><l n="3">γ γ</l></sp>',
                                  '</sp><div type="textpart" subtype="strophe" n="1"><sp><speaker>Α</speaker><l n="2">β β</l><l n="3">γ γ</l></sp></div>')

    def test_lines_inside_a_numbered_strophe_keep_their_own_reference(self):
        clone = make_clone()
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "w").write(self.STROPHIC)
        greek = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml").getroot()
        self.assertEqual(list(export.resolve(greek, export.scheme(greek)[1])), ["1", "2", "3", "4"])
        work = make_export_work([{"ref": str(i), "text": t, "kind": "v", "notes": []} for i, t in enumerate("one two three four".split(), 1)])
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        self.assertEqual([l.get("n") for l in root.iter(f"{self.NS}l")], ["1", "2", "3", "4"])

    def test_a_leaf_outside_every_upper_level_passage_is_not_citable(self):
        root = ET.fromstring(SECTION_VERSE_FILE.replace('<div type="textpart" subtype="section" n="1"><l n="1">γ γ</l></div>',
                                                        '<div type="textpart" subtype="section" n="1"><l n="1">γ γ</l></div><l n="9">stray</l>'))
        self.assertEqual(list(export.resolve(root, export.scheme(root)[1])), ["pr.1", "pr.2", "1.1"])


class TestEscapedQuotesInScheme(unittest.TestCase):
    """A `replacementPattern` whose XPath escapes its quotes (`[@n=\'$1\']`: 72 files, Harpocration, the
    Homeric Hymns) is read like one with plain quotes: the scheme's levels and the resolved passages are
    the same, so the exporter owes English for the same passages the adapter cites."""
    ESC = ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><encodingDesc><refsDecl n="CTS">'
           '<cRefPattern n="entry" matchPattern="(\\w+).(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n=\\\'$1\\\']/tei:div[@n=\\\'$2\\\'])"/>'
           '<cRefPattern n="letter" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n=\\\'$1\\\'])"/>'
           '</refsDecl></encodingDesc></teiHeader><text><body><div type="edition" n="urn:cts:greekLit:tlg9999.tlg001.test-grc1" xml:lang="grc">'
           '<div type="textpart" subtype="letter" n="a"><div type="textpart" subtype="entry" n="halpha"><p>ἄλφα</p></div>'
           '<div type="textpart" subtype="entry" n="habax"><p>ἄβαξ</p></div></div></div></body></text></TEI>')

    def test_escaped_quotes_resolve(self):
        root = ET.fromstring(self.ESC)
        levels, pats = export.scheme(root)
        self.assertEqual(levels, [("letter", "div"), ("entry", "div")])
        self.assertEqual(list(export.resolve(root, pats)), ["a.halpha", "a.habax"])


class TestDeletedLines(unittest.TestCase):
    """A Greek line whose whole text an editor deleted (`del`) has no retained text and needs no
    English; with `source.keep_del` the deletion is text and the line must be translated."""
    NS = "{http://www.tei-c.org/ns/1.0}"
    DELETED = VERSE_FILE.replace('<l n="3">γ γ</l>', '<l n="3"><del>γ γ</del><note>spurious</note></l>')

    def work(self, keep_del):
        clone = make_clone()
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "w").write(self.DELETED)
        work = make_export_work([{"ref": "1-2", "text": "A:\none\ntwo", "kind": "v", "notes": []},
                                 {"ref": "4", "text": "four", "kind": "v", "notes": []}])
        if keep_del:
            cfg = read_json(f"{work}/work.json"); cfg["source"]["keep_del"] = True; write_json(f"{work}/work.json", cfg)
        return clone, work

    def test_deleted_line_needs_no_english(self):
        clone, work = self.work(keep_del=False)
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        self.assertEqual([l.get("n") for l in root.iter(f"{self.NS}l")], ["1", "2", "4"])

    def test_kept_deletions_are_text(self):
        clone, work = self.work(keep_del=True)
        with self.assertRaises(SystemExit) as cm: export.export(work, clone)
        self.assertIn("'3'", str(cm.exception))

    def test_retained_text(self):
        el = ET.fromstring('<l xmlns="http://www.tei-c.org/ns/1.0">α <del>β</del> <note>n</note><pb/>γ</l>')
        self.assertEqual(export.retained_text(el), "α  γ"); self.assertEqual(export.retained_text(el, keep_del=True), "α β γ")
        # the exporter skips what the adapter skips: a line that is only an editor's surplus reading with a note owes no English
        el = ET.fromstring('<l xmlns="http://www.tei-c.org/ns/1.0"><surplus resp="editor">(ὁρᾶτε δύο).</surplus><note xml:lang="eng">a variant of the line above</note></l>')
        self.assertEqual(export.retained_text(el), "")
        el = ET.fromstring('<p xmlns="http://www.tei-c.org/ns/1.0">ἦλθεν <app><lem>ὁ ἀνήρ</lem><rdg wit="#B">ἀνήρ</rdg></app> <seg n="variant">ἔφη</seg> καί <abbr>κ.τ.λ.</abbr></p>')
        self.assertEqual(export.retained_text(el), "ἦλθεν ὁ ἀνήρ  καί")
        # an editor's prose paragraph with a Greek title quoted inside counts no word, as the adapter drops it whole (sources.editors_prose);
        # the Greek paragraph beside it still counts, and a paragraph the encoder tagged as Latin is kept as the adapter keeps it
        prose = 'Sequitur altera oratio. Nam quae in codicibus huic antecedit declamatio, ὁ τοῦ ῥήτορος λόγος, non huius auctoris sed alterius est, ut stilus docet.'
        el = ET.fromstring(f'<div xmlns="http://www.tei-c.org/ns/1.0" n="97"><p>ἤδη καθέλκω τὰς ναῦς.</p><p>{prose}</p></div>')
        self.assertEqual(export.retained_text(el), "ἤδη καθέλκω τὰς ναῦς.")
        el = ET.fromstring(f'<div xmlns="http://www.tei-c.org/ns/1.0" n="98"><p>{prose}</p></div>')
        self.assertEqual(export.retained_text(el), "")
        el = ET.fromstring(f'<div xmlns="http://www.tei-c.org/ns/1.0" n="99"><p xml:lang="la">{prose}</p></div>')
        self.assertEqual(export.retained_text(el), prose)
        el = ET.fromstring('<div xmlns="http://www.tei-c.org/ns/1.0" n="100"><p>“δεινά”: χαλεπά. εἰς ἑαυτήν <foreign xml:lang="lat">add.</foreign> <ref xml:lang="lat">Gu.</ref></p><p>41, 22. οὐ μόνον om.</p></div>')
        self.assertEqual(export.retained_text(el), "“δεινά”: χαλεπά.")      # the editor's note closing a block goes with its clause; a collation entry contributes nothing


SECTION_VERSE_FILE = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>Test</title></titleStmt>
<sourceDesc><biblStruct><monogr><editor>Ed.</editor><title>Opus</title><imprint><date>1900</date></imprint></monogr></biblStruct></sourceDesc></fileDesc>
<encodingDesc><refsDecl n="CTS">
<cRefPattern n="line" matchPattern="(\\w+).(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1']//tei:l[@n='$2'])"/>
<cRefPattern n="section" matchPattern="(\\w+)" replacementPattern="#xpath(/tei:TEI/tei:text/tei:body/tei:div/tei:div[@n='$1'])"/>
</refsDecl></encodingDesc></teiHeader>
<text><body><div type="edition" n="%s" xml:lang="grc">
<div type="textpart" subtype="section" n="pr"><head>Τίτλος</head><l n="1">α α</l><l n="2">β β</l><p>(πρόσωπα)</p></div>
<div type="textpart" subtype="section" n="1"><l n="1">γ γ</l></div>
</div></body></text></TEI>""" % URN


class TestUpperLevelPassages(unittest.TestCase):
    """A passage cited at a level above the leaf (a section's heading or prose in a line-cited poem)
    is content of that section's div, beside the lines."""
    NS = "{http://www.tei-c.org/ns/1.0}"

    def test_section_level_passage_sits_in_its_div(self):
        clone = make_clone()
        open(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.test-grc1.xml", "w").write(SECTION_VERSE_FILE)
        work = make_export_work([{"ref": "pr", "text": "## Title", "kind": "h", "notes": []},
                                 {"ref": "pr.1-pr.2", "text": "one\ntwo", "kind": "v", "notes": []},
                                 {"ref": "pr", "text": "(the cast)", "kind": "p", "notes": []},
                                 {"ref": "1.1", "text": "three", "kind": "v", "notes": []}])
        export.export(work, clone)
        root = ET.parse(f"{clone}/data/tlg9999/tlg001/tlg9999.tlg001.kit-eng1.xml").getroot()
        pr = [d for d in root.iter(f"{self.NS}div") if d.get("n") == "pr"][0]
        self.assertEqual([c.tag.replace(self.NS, "") + (c.get("n") or "") for c in pr], ["head", "l1", "l2", "p"])
        self.assertEqual(pr.find(f"{self.NS}p").text, "(the cast)")
        self.assertEqual([d.get("n") for d in root.iter(f"{self.NS}div") if d.get("subtype") == "section"], ["pr", "1"])

    def test_a_reference_deeper_than_the_scheme_is_refused(self):
        clone = make_clone()
        work = make_export_work([{"ref": "1.1.1", "text": "x", "kind": "p", "notes": []}])
        with self.assertRaises(SystemExit): export.export(work, clone)


class TestChunkScheme(unittest.TestCase):
    """A work whose source has no citation scheme (a web text) is cited chunk by chunk: chapter = adapter
    unit, section = chunk. The exporter builds the source edition and its inventory in that scheme and
    exports the English against it, so the viewer aligns the two section by section."""
    NS = "{http://www.tei-c.org/ns/1.0}"

    def test_ids_and_refs(self):
        w = kit.Work(make_work(cfg={"author": "Ibn Khaldūn", "output_name": "muqaddimah_en.md"}))
        ids = kit.cts_ids(w)
        self.assertEqual(ids["edition_urn"], "urn:cts:arabicLit:ibnkhaldun.muqaddimah.kit-ara1"); self.assertEqual(ids["lang"], "ara")
        w2 = kit.Work(make_work(cfg={"author": "", "output_name": "x.md", "cts": {"textgroup": "tg1", "namespace": "testLit"}}))
        self.assertEqual(kit.cts_ids(w2)["work_urn"], "urn:cts:testLit:tg1.x")
        self.assertEqual(kit.chunk_ref("U002.010"), "3.11")
        with self.assertRaises(ValueError): kit.chunk_ref("X")

    def make(self):
        d = tempfile.mkdtemp(); os.makedirs(f"{d}/out"); os.makedirs(f"{d}/work"); os.makedirs(f"{d}/src")
        urn = "urn:cts:arabicLit:auctor.opus.kit-ara1"
        write_json(f"{d}/work.json", {"title": "Opus", "author": "Auctor", "output_name": "opus_en.md", "source_lang": "ar", "source_lang_name": "Arabic",
                                      "source": {"adapter": "wikisource", "site": "ar", "toc": ["p1"], "notes": "footnotes stripped."}})
        write_json(f"{d}/chunks.json", [{"id": "U000.000", "unit": "U000", "source": "p1", "text": "§ الباب\n\nكلام أول.\n\nكلام ثان."},
                                        {"id": "U000.001", "unit": "U000", "source": "p1", "text": "كلام ثالث."},
                                        {"id": "U001.000", "unit": "U001", "source": "p2", "text": "كلام رابع."}])
        write_json(f"{d}/src/units.json", [])
        write_json(f"{d}/out/opus_en.cts.json", [{"edition_urn": urn, "work_urn": urn.rsplit(".", 1)[0], "title": "Opus", "author": "Auctor", "effort": "high",
                                                  "source_lang": "ar", "source_lang_name": "Arabic", "scheme": "chunks", "passages": [
            {"ref": "1.1", "text": "## The chapter\n\nFirst words.\n\nSecond words.", "kind": "p", "notes": ["*doubt*"]},
            {"ref": "1.2", "text": "Third words.", "kind": "p", "notes": []},
            {"ref": "2.1", "text": "Fourth words.", "kind": "p", "notes": []}]}])
        open(f"{d}/work/manifest.jsonl", "w").write(json.dumps({"kit_version": "1.3.0", "kit_commit": "abc", "models": {"gemma4:31b": "111"},
                                                                 "roles": {"drafters": {"a": "gemma4:31b"}}, "inputs": {}}) + "\n")
        return d, urn

    def test_source_edition_and_translation_are_built_and_aligned(self):
        d, urn = self.make(); clone = tempfile.mkdtemp(); os.makedirs(f"{clone}/data")
        export.export(d, clone)
        wd = f"{clone}/data/auctor/opus"
        self.assertTrue(os.path.exists(f"{clone}/data/auctor/__cts__.xml")); self.assertIn("urn:cts:arabicLit:auctor", read_text(f"{clone}/data/auctor/__cts__.xml"))
        src = ET.parse(f"{wd}/auctor.opus.kit-ara1.xml").getroot()
        secs = [(s.get("n"), [c.tag.replace(self.NS, "") for c in s]) for s in src.iter(f"{self.NS}div") if s.get("subtype") == "section"]
        self.assertEqual(secs, [("1", ["head", "p", "p"]), ("2", ["p"]), ("1", ["p"])])
        self.assertEqual([c.get("n") for c in src.iter(f"{self.NS}div") if c.get("subtype") == "chapter"], ["1", "2"])
        self.assertEqual(src.find(f".//{self.NS}language").get("ident"), "ara")
        eng = ET.parse(f"{wd}/auctor.opus.kit-eng1.xml").getroot()
        esecs = [(s.get("n"), [c.tag.replace(self.NS, "") for c in s]) for s in eng.iter(f"{self.NS}div") if s.get("subtype") == "section"]
        self.assertEqual(esecs, [("1", ["head", "p", "p", "note"]), ("2", ["p"]), ("1", ["p"])])
        self.assertIn("Arabic text: edition urn:cts:arabicLit:auctor.opus.kit-ara1", "".join(eng.find(f".//{self.NS}sourceDesc").itertext()))
        cts = read_text(f"{wd}/__cts__.xml")
        self.assertEqual(cts.count("<ti:edition"), 1); self.assertEqual(cts.count("<ti:translation"), 1); self.assertIn("wikisource adapter", cts)
        # a second export keeps one edition entry and replaces the translation entry; the edition file is not rewritten
        export.export(d, clone, label="kit-eng1-high")
        cts = read_text(f"{wd}/__cts__.xml")
        self.assertEqual(cts.count("<ti:edition"), 1); self.assertEqual(cts.count("<ti:translation"), 2)

    def test_dry_run_writes_nothing_into_the_clone(self):
        d, urn = self.make(); clone = tempfile.mkdtemp(); os.makedirs(f"{clone}/data")
        export.export(d, clone, dry=True)
        self.assertEqual(os.listdir(f"{clone}/data"), [])
        self.assertTrue(os.path.exists(f"{d}/export/auctor.opus.auctor.opus.kit-ara1.xml")); self.assertTrue(os.path.exists(f"{d}/export/auctor.opus.kit-eng1.xml"))

    def test_assembly_cites_an_uncited_work_by_chunk(self):
        w = kit.Work(make_work(cfg={"author": "Auctor", "output_name": "opus_en.md"}))
        cited = {}
        kit.add_chunk_passage(w, cited, {"id": "U000.001"}, "## Head\n\nText.", "> *doubt*")
        urn = "urn:cts:arabicLit:auctor.opus.kit-ara1"
        self.assertEqual(list(cited), [urn]); self.assertEqual(cited[urn]["1.2"], {"ref": "1.2", "text": "## Head\n\nText.", "kind": "p", "notes": ["*doubt*"]})


class TestUncertaintyPlacement(unittest.TestCase):
    """A chunk's uncertainty note names the phrases the reviewers quoted; in the cited edition, where a
    passage is read alone, each item stands under the passage that holds its phrase."""
    C = {"id": "C000", "source": f"{URN}:1.1-1.3", "refs": [["1.1", "p"], ["1.2", "p"], ["1.3", "p"]], "text": "⟦1.1⟧ α\n\n⟦1.2⟧ β\n\n⟦1.3⟧ γ"}
    T = "⟦1.1⟧ Alpha beta gamma.\n\n⟦1.2⟧ Delta   epsilon zeta.\n\n⟦1.3⟧ Eta theta iota."

    def work(self):
        units = [{"id": "U000", "source": f"{URN}:1", "title": None, "blocks": [["p", " ".join(greek(30)), r] for r in ("1.1", "1.2", "1.3")]}]
        return kit.Work(make_work(units=units, cfg=dict(GRC)))

    def test_items_go_under_the_passage_quoted_and_the_rest_under_the_last(self):
        items = ["possible mistranslation at «epsilon zeta» (flagged by 2 of 3 reviewers)",     # spaces in the text differ
                 "automatic check: numbers differ",                                           # no phrase: the chunk's last passage
                 "possible omission of «nowhere written» (flagged by 3 of 3 reviewers)",      # a quotation the revision changed
                 "possible addition at «Alpha» (flagged by 2 of 3 reviewers)"]
        cited = {}; kit.add_passages(self.work(), cited, self.C, self.T, items)
        book = next(iter(cited.values()))
        self.assertEqual(book["1.1"]["notes"], ["*Uncertain passage: possible addition at «Alpha» (flagged by 2 of 3 reviewers). See QUALITY_REPORT.md.*"])
        self.assertEqual(book["1.2"]["notes"], ["*Uncertain passage: possible mistranslation at «epsilon zeta» (flagged by 2 of 3 reviewers). See QUALITY_REPORT.md.*"])
        self.assertEqual(book["1.3"]["notes"], ["*Uncertain passage: automatic check: numbers differ; possible omission of «nowhere written» (flagged by 3 of 3 reviewers). See QUALITY_REPORT.md.*"])
        self.assertEqual(kit.uncertainty_text(items[:2]), "Uncertain passage: possible mistranslation at «epsilon zeta» (flagged by 2 of 3 reviewers); automatic check: numbers differ. See QUALITY_REPORT.md.")
        self.assertEqual(kit.uncertainty_text([]), "")

    def test_a_worded_note_and_no_note(self):
        cited = {}; kit.add_passages(self.work(), cited, self.C, self.T, "> *Uncertain passage: reviewers disagree.*")
        book = next(iter(cited.values()))
        self.assertEqual([book[r]["notes"] for r in ("1.1", "1.2", "1.3")], [[], [], ["*Uncertain passage: reviewers disagree.*"]])
        cited = {}; kit.add_passages(self.work(), cited, self.C, self.T, [])
        self.assertEqual([p["notes"] for p in next(iter(cited.values())).values()], [[], [], []])
