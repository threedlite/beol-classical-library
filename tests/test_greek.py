"""Offline tests of the Greek language profile (GREEK_PLAN.md 4.2). Run with test_offline."""
import os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import langs

G = langs.get("grc")


def count(text, term): return langs.count_term(G.seq(text), G.term_key(term))


class TestGreekProfile(unittest.TestCase):
    def test_normalisation(self):
        self.assertEqual(G.norm("Ἀθῆναι"), "αθηναι")
        self.assertEqual(G.norm("ϲοφίαϲ"), "σοφιασ")          # lunate sigma folded
        self.assertEqual(G.norm("λόγος"), "λογοσ")             # final sigma folded
        self.assertEqual(G.norm("τῷ ᾅδῃ"), "τω αδη")           # iota subscript dropped
        self.assertEqual(G.norm("τίς;"), "τισ;")               # Greek question mark → ;

    def test_matching_across_inflection(self):
        self.assertEqual(count("ὁ λόγος τοῦ λόγου τοῖς λόγοις τῶν λόγων", "λόγος"), 4)
        self.assertEqual(count("τὴν λόγχην ἔλαβε", "λόγος"), 0)     # one ending only: no over-match
        self.assertEqual(count("ὁ λόγιος ἀνήρ", "λόγος"), 0)

    def test_ma_nouns_key_on_nominative(self):
        self.assertEqual(count("τὸ σῶμα καὶ τοῦ σώματος καὶ τὰ σώματα", "σῶμα"), 3)

    def test_elision_and_crasis_do_not_match(self):
        self.assertEqual(count("ἀλλ᾿ ἔλεγεν δ᾿ ὁ ἀνήρ", "δέ"), 0)   # elided δ᾿ is not δέ
        self.assertEqual(count("κἀγὼ ἔφην", "ἐγώ"), 0)             # crasis left unmatched
        self.assertEqual(count("ἔλεγε δὲ ὁ ἀνήρ", "δέ"), 1)

    def test_multiword_name_in_order(self):
        text = "ἦλθεν Ἀλέξανδρος ὁ Μακεδών. Μακεδὼν Ἀλέξανδρος οὐκ ἦν. εἶδον Ἀλέξανδρον ὁ Μακεδόνα."
        n = langs.count_term(G.name_seq(text), G.name_key("Ἀλέξανδρος ὁ Μακεδών"))
        self.assertEqual(n, 2)                                   # inflected forms match; reversed order does not
        self.assertEqual(langs.count_term(G.name_seq("Ἀλεξάνδρου τοῦ Μακεδόνος"), G.name_key("Ἀλέξανδρος ὁ Μακεδών")), 0)

    def test_sentence_split_keeps_ano_teleia(self):
        parts = G.sent_end.split("ἦλθεν· εἶπεν. τίς; οὐδείς.")
        self.assertEqual(parts, ["ἦλθεν· εἶπεν.", "τίς;", "οὐδείς."])

    def test_clause_starts(self):
        self.assertTrue(G.clause_start("ἄνθρωπος,", "καὶ"))
        self.assertTrue(G.clause_start("ἄνθρωπος·", "ὁ"))
        self.assertTrue(G.clause_start("ἄνθρωπος", "ἀλλὰ"))
        self.assertTrue(G.clause_start("ἄνθρωπος", "ὁ", nxt="δὲ"))   # one word before the particle
        self.assertFalse(G.clause_start("ἄνθρωπος", "ὁ"))
        self.assertFalse(G.clause_start("ἄνθρωπος", "ὁ", nxt="ἀνήρ"))

    def test_untranslated_script_detection(self):
        self.assertTrue(G.script.search("the word λόγος here"))
        self.assertIsNone(G.script.search("in book ιβʹ of the work"))      # letter numeral with keraia
        self.assertIsNone(G.script.search("angle α and side β"))           # single letters are variables

    def test_count_greek_tokens_only(self):
        self.assertEqual(G.count("ἐν ἀρχῇ ἦν ὁ λόγος 12 Jebb p. 3"), 5)
        self.assertEqual(G.count("ἀλλ᾿ οὐ"), 2)


if __name__ == "__main__":
    unittest.main()
