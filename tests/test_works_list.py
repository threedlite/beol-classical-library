"""The Markdown list of works without an English translation in the corpora (scripts/works_without_english.py)."""
import csv, importlib.util, os, tempfile, unittest

spec = importlib.util.spec_from_file_location("works_without_english", os.path.join(os.path.dirname(__file__), "..", "scripts", "works_without_english.py"))
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)

COLS = ["urn", "repo", "author", "title", "greek_words", "withheld_english", "free_english", "status", "reason"]
ROWS = [["urn:cts:greekLit:tlg0001.tlg001", "perseus", "Beta", "Opus B", "1200", "", "", "trial", ""],
        ["urn:cts:greekLit:tlg0002.tlg001", "first1k", "Alpha", "Opus A2", "300", "", "", "", ""],
        ["urn:cts:greekLit:tlg0002.tlg002", "first1k", "Alpha", "Opus A1", "500", "", "", "quarantine", "only 37 Greek words in the file"],
        ["urn:cts:greekLit:tlg0003.tlg001", "perseus", "Gamma", "Opus G", "900", "yes", "", "", ""],
        ["urn:cts:pta:pta0001.pta001", "pta", "Delta", "Opus D", "800", "", "PTA English translation", "", ""]]


class WorksListTests(unittest.TestCase):
    def test_the_list_states_its_criterion_and_groups_works_by_author(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "c.tsv")
            with open(p, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f, delimiter="\t"); w.writerow(COLS); w.writerows(ROWS)
            out = os.path.join(d, "o.md")
            W.main(["x", p, out])
            text = open(out, encoding="utf-8").read()
        self.assertIn("3 works,\n2,000 Greek words, by 2 authors", text)
        self.assertIn("is not known\nto this project", text)                                    # the limit of the criterion is stated
        self.assertLess(text.index("## Alpha"), text.index("## Beta"))                           # authors in order, works in order under them
        self.assertLess(text.index("*Opus A1*"), text.index("*Opus A2*"))
        self.assertIn("- *Opus B* — `urn:cts:greekLit:tlg0001.tlg001`, Perseus, 1,200 words — translated by the kit (low)", text)
        self.assertIn("quarantined: only 37 Greek words", text); self.assertIn("pending in the queue", text)
        self.assertIn("## Left out: an English translation exists in the corpora", text)
        self.assertIn("*Opus G* — `urn:cts:greekLit:tlg0003.tlg001`: Perseus lists an English translation it withholds", text)
        self.assertIn("*Opus D* — `urn:cts:pta:pta0001.pta001`: PTA English translation", text)
        self.assertNotIn("## Gamma", text)


if __name__ == "__main__":
    unittest.main()
