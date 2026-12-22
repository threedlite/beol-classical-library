"""Offline tests for scripts/preflight.py's edition check, on an invented verse edition.
Run: python3 -m unittest discover -s tests"""
import os, sys, unittest, xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "scripts")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import langs
import preflight
from test_cts import TEI_OPEN, pat

VERSE = TEI_OPEN % (pat("div", "l"), '<div type="edition" n="urn:cts:greekLit:tlg9999.tlg001.test-grc1" xml:lang="grc">'
                    '<div type="textpart" subtype="book" n="1">'
                    '<l n="1">Ἄλφα βῆτα</l><l n="2">γάμμα δέλτα</l><l n="3">ἔψιλον ζῆτα</l><l n="4">ἦτα θῆτα</l>'
                    '<l n="5"><del>ἰῶτα κάππα</del></l></div></div>')


class EditionCheck(unittest.TestCase):
    def setUp(self): self.root = ET.fromstring(VERSE); self.L = langs.get("grc")

    def test_a_range_covers_the_leaf_passages_between_its_ends_as_the_exporter_maps_it(self):
        c = preflight.edition_check(self.root, ["1.1-1.2", "1.3", "1.4"], self.L)
        self.assertEqual((c["leaf"], c["owed"]), (5, 4))             # the deleted line owes no English
        self.assertEqual((c["missing"], c["unresolved"], c["above"]), ([], [], 0))

    def test_a_passage_no_unit_covers_is_owed_and_a_range_the_scheme_cannot_resolve_is_unresolved(self):
        c = preflight.edition_check(self.root, ["1.1-1.2", "1.7-1.9", "1"], self.L)
        self.assertEqual(c["missing"], ["1.3", "1.4"])
        self.assertEqual(c["unresolved"], ["1.7-1.9"])
        self.assertEqual(c["above"], 1)                               # the book cited as a whole: above the leaf, not flagged


if __name__ == "__main__": unittest.main()
