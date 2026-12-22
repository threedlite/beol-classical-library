"""The undeclared-levels report (scripts/undeclared_levels.py) over a fake clone and candidates table."""
import csv, importlib.util, json, os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_cts import TEI_OPEN, NESTED_UNDER_LEAVES, LINES_IN_P, repo_with
spec = importlib.util.spec_from_file_location("undeclared_levels", os.path.join(ROOT, "scripts", "undeclared_levels.py"))
UL = importlib.util.module_from_spec(spec); spec.loader.exec_module(UL)


class TestReport(unittest.TestCase):
    def test_only_files_the_extension_touches_are_listed(self):
        repo = repo_with({"tlg9001.tlg001.test-grc1.xml": NESTED_UNDER_LEAVES, "tlg9001.tlg002.test-grc1.xml": LINES_IN_P})
        d = tempfile.mkdtemp(); cand = os.path.join(d, "candidates.tsv")
        with open(cand, "w", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["urn", "repo", "author", "title", "batch", "wave"], delimiter="\t"); w.writeheader()
            w.writerow({"urn": "urn:cts:greekLit:tlg9001.tlg001", "repo": "first1k", "author": "A", "title": "T", "batch": "b1", "wave": "5"})
            w.writerow({"urn": "urn:cts:greekLit:tlg9001.tlg002", "repo": "first1k", "author": "A", "title": "T2", "batch": "b2", "wave": "5"})
        hits = UL.rows_with_added_levels(cand, {"first1k": repo})
        self.assertEqual([(h[0], h[1], h[2], h[3]["batch"], h[4]) for h in hits], [("tlg9001.tlg001.test-grc1", 1, ["chapter"], "b1", False)])


if __name__ == "__main__":
    unittest.main()
