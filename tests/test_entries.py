"""Entry-based texts (scholia, commentaries keyed to a text, lexica; GREEK_PLAN 4.6, METHOD 2): the
headwords and the words a note discusses stay in the source script with a gloss. The kit decides the
shape from the source (entry_text) unless work.json says (`entries`), adds the rules to the prompts, and
replaces "no source script in the output" by the headword checks (entry_checks)."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tests"))
import kit
from test_offline import make_work

GRC = {"source_lang": "grc", "source_lang_name": "Greek", "cite_marks": ["⟦", "⟧"], "heading_marker": "⟦#⟧", "length_ratio": [0.1, 9]}
PROSE = " ".join(["λόγος ἀρετή πόλις ἄνθρωπος θεός"] * 6)


def scholia_units(n=30, bracketed=10):
    blocks = [["p", (f"{i}. ἕρκος ὀδόντων] " if i < bracketed else "") + PROSE, f"1.{i}"] for i in range(n)]
    return [{"id": "u0", "title": None, "source": "x", "blocks": blocks}]


def lexicon_units(n=24):
    blocks = []
    for i in range(n):
        blocks += [["h", "ἍΒΑΡΙΣ", f"a.{i}"], ["p", PROSE, f"a.{i}"]]
    return [{"id": "u0", "title": None, "source": "x", "blocks": blocks}]


class EntryShape(unittest.TestCase):
    def test_the_shape_is_read_from_the_source_unless_work_json_decides(self):
        self.assertEqual(kit.entry_text(make_work(GRC, scholia_units())), "lemmas")   # a tenth of the paragraphs open with a lemma bracket
        self.assertFalse(kit.entry_text(make_work(GRC, scholia_units(bracketed=2))))
        addressed = [{"id": "u0", "title": None, "source": "x", "blocks": [["p", (f"{i}. *ὅτι " if i % 2 else "") + PROSE, f"1.{i}"] for i in range(30)]}]
        self.assertEqual(kit.entry_text(make_work(GRC, addressed)), "addresses")    # half the paragraphs open with the line they comment on
        w = kit.Work(make_work(GRC, lexicon_units())); self.assertTrue(w.entries and w.entry_heads)
        w = kit.Work(make_work(GRC, scholia_units())); self.assertTrue(w.entries and not w.entry_heads)
        w = kit.Work(make_work({**GRC, "entries": True}, [])); self.assertTrue(w.entries and not w.entry_heads)
        self.assertTrue(kit.ADDRESS.match("4, 5. ὅτι") and kit.ADDRESS.match("231—. * the five") and not kit.ADDRESS.match("Φιλόνεικος δ’ 5. ἐστὶν"))
        self.assertEqual(kit.entry_text(make_work(GRC, lexicon_units())), "headwords")   # a Greek headword heads each entry
        self.assertFalse(kit.entry_text(make_work(GRC, lexicon_units(n=10))))        # too few to be a lexicon
        self.assertFalse(kit.entry_text(make_work(GRC, [])))
        self.assertTrue(kit.greek_only("ΠΡΟΣ ΤΗΝ Φ. 12.")); self.assertFalse(kit.greek_only("ARISTONICI ΠΕΡΙ ΑΡΙΣΤΑΡΧΟΥ ΣΗΜΕΙΩΝ ΙΛΙΑΔΟΣ PRAEFATIONIS FRAGMENTUM*. " * 4))
        self.assertFalse(kit.greek_only("12. 34."))
        self.assertTrue(kit.Work(make_work(GRC, scholia_units())).entries)
        self.assertFalse(kit.Work(make_work({**GRC, "entries": False}, scholia_units())).entries)
        self.assertTrue(kit.Work(make_work({**GRC, "entries": True}, [])).entries)

    def test_the_prompts_carry_the_rules_only_for_an_entry_text(self):
        w = kit.Work(make_work({**GRC, "entries": True}, []))
        for name in ("SYS_DRAFT", "SYS_SYNTH", "SYS_REVISE"):
            self.assertIn("headword", getattr(w, name)); self.assertIn("Never transliterate", getattr(w, name))
        self.assertIn("not an OMISSION", w.SYS_REVIEW); self.assertIn("Ignore words in Greek script", w.SYS_FLUENCY)
        self.assertIn("word in Greek script", w.SYS_FLUENCY_FIX)
        p = kit.Work(make_work(GRC, []))
        for name in ("SYS_DRAFT", "SYS_REVIEW", "SYS_FLUENCY"): self.assertNotIn("headword", getattr(p, name))


class EntryChecks(unittest.TestCase):
    def setUp(self):
        self.w = kit.Work(make_work({**GRC, "entries": True}, []))
        self.src = "⟦1.350⟧ 350. ἕρκος ὀδόντων] ὁποῖον τοῦτον λόγον ἐτόλμησας τῷ στόματί σου εἰπεῖν. ἕρκος γάρ φησι τὸ περίφραγμα τῶν ὀδόντων."

    def test_a_headword_kept_in_greek_passes_and_a_translated_or_transliterated_one_is_hard(self):
        ok = "⟦1.350⟧ 350. ἕρκος ὀδόντων] what sort of speech did you dare to say with your mouth. For he says that ἕρκος 'fence' is the enclosure of the teeth."
        self.assertEqual(kit.mechanical(self.w, self.src, ok, 0), ([], []))
        for bad in ("⟦1.350⟧ 350. fence of teeth] what sort of speech did you dare to say with your mouth. For he says that the fence is the enclosure of the teeth.",
                    "⟦1.350⟧ 350. herkos odonton] what sort of speech did you dare to say with your mouth. For the fence, he says, is the enclosure of the teeth."):
            hard, _ = kit.mechanical(self.w, self.src, bad, 0)
            self.assertTrue(any(h.startswith("Headwords are copied") and "ὀδόντων" in h for h in hard), hard)

    def test_a_greek_word_not_in_the_passage_and_an_untranslated_note_are_hard(self):
        hard, _ = kit.mechanical(self.w, self.src, "⟦1.350⟧ 350. ἕρκος ὀδόντων] what sort of speech did you dare to say; for the φράγμα is the enclosure of the teeth.", 0)
        self.assertTrue(any("φράγμα" in h and "not in the Greek passage" in h for h in hard), hard)
        hard, _ = kit.mechanical(self.w, self.src, "⟦1.350⟧ 350. ἕρκος ὀδόντων] ὁποῖον τοῦτον λόγον ἐτόλμησας τῷ στόματί σου εἰπεῖν — a speech.", 0)
        self.assertTrue(any(h.startswith("Most of the output is Greek") for h in hard), hard)

    def test_a_headword_heading_is_owed_in_greek_and_a_prose_text_keeps_the_plain_script_check(self):
        src = "⟦#⟧ ἍΒΑΡΙΣ\n\n⟦a.1⟧ ὄνομα κύριον. λοιμοῦ δέ φασι κατὰ πᾶσαν τὴν οἰκουμένην γεγονότος ἀνεῖλεν ὁ Ἀπόλλων."
        ok = "## ἍΒΑΡΙΣ (Abaris)\n\n⟦a.1⟧ A proper name. They say that when a plague had come over the whole inhabited world Apollo gave an oracle."
        lex = kit.Work(make_work(GRC, lexicon_units()))
        self.assertEqual(kit.mechanical(lex, src, ok, 1)[0], [])
        hard, _ = kit.mechanical(lex, src, ok.replace("ἍΒΑΡΙΣ (Abaris)", "HABARIS"), 1)
        self.assertTrue(any(h.startswith("Headwords are copied") and "ἍΒΑΡΙΣ" in h for h in hard), hard)
        # a scholia volume's Greek heading is a book title: translated like any heading, nothing owed
        schol = kit.Work(make_work(GRC, scholia_units()))
        self.assertEqual(kit.mechanical(schol, "⟦#⟧ ΕΙΣ ΤΗΝ Ω.\n\n⟦24.1⟧ " + PROSE, "## On book 24.\n\n⟦24.1⟧ " + "word " * 30, 1)[0], [])
        prose = kit.Work(make_work(GRC, []))
        hard, _ = kit.mechanical(prose, self.src, "⟦1.350⟧ 350. ἕρκος ὀδόντων] what sort of speech did you dare to say with your mouth. For he says that the fence is the enclosure of the teeth.", 0)
        self.assertTrue(any("script appears" in h for h in hard), hard)


if __name__ == "__main__":
    unittest.main()
