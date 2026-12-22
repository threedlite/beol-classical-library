"""The adjudication probe: open tokens between two systems, the prompt, the answer parsing and the
scoring, on invented sentences in the shape of AGDT files (no passage of any work)."""
import importlib.util, json, os, pathlib, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parents[1] / "scripts"
import sys; sys.path.insert(0, str(HERE))
import probe_adjudicate as A
import probe_treebank_questions as P
from test_probe_treebank import word, tb, S1


def sentence(changes):
    """S1 with some heads changed: {id: new head}."""
    out = []
    for w in S1:
        i = int(w.split('id="')[1].split('"')[0])
        if i in changes: w = w.replace(f'head="{w.split("head=")[1].split()[0][1:-1]}"', f'head="{changes[i]}"')
        out.append(w)
    return out


class TestAdjudicate(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.g = os.path.join(self.d, "g.tb.xml"); open(self.g, "w").write(tb(S1))
        # A re-attaches ζαζα (6) under κακα (7) and γαγαν (4) under λελει (5); B is the gold on 6, puts 4 under 7
        self.a = os.path.join(self.d, "a.xml"); open(self.a, "w").write(tb(sentence({6: 7, 4: 5})))
        self.b = os.path.join(self.d, "b.xml"); open(self.b, "w").write(tb(sentence({4: 7})))

    def test_open_tokens_are_where_the_systems_differ_with_both_heads_resolved(self):
        out = A.open_tokens(self.g, [("A", self.a), ("B", self.b)])
        self.assertEqual(len(out), 1)
        doc, sid, ws, opens, attrs = out[0]
        self.assertEqual(attrs["document_id"], "urn:cts:greekLit:tlg9999.tlg999.x-grc1")
        self.assertEqual(A.open_count(out), 2)                     # tokens, not the attributes dict's keys
        self.assertEqual([(t, a, b) for t, a, b, _ in opens], [("4", "5", "7"), ("6", "7", "1")])
        self.assertEqual(opens[0][3][0], "3")                      # the gold head first in the lenient list
        self.assertIn("5", opens[0][3])                            # the preposition's own head accepted leniently

    def test_the_prompt_names_both_candidates_and_the_root_candidate_is_spelled_out(self):
        _, _, ws, opens, _ = A.open_tokens(self.g, [("A", self.a), ("B", self.b)])[0]
        p = A.prompt_for(ws, opens)
        self.assertIn("token [4] «γαγαν»: [5] «λελει» or [7] «κακα»", p)
        self.assertIn("[0] (none", A.candidate(ws, "0"))

    def test_choices_are_read_from_lines_in_several_spellings(self):
        self.assertEqual(A.parse_choices("4: 5\n[6] -> [1]\n9 → 0\nnoise"), {"4": "5", "6": "1", "9": "0"})

    def test_scoring_against_gold_with_both_baselines(self):
        out = A.open_tokens(self.g, [("A", self.a), ("B", self.b)])
        pool = [x for x in out]
        sent = []
        def canned(body, timeout):
            sent.append(json.loads(body)); return {"response": "4: 7\n6: 1", "done_reason": "stop"}
        P_ask = P.post
        try:
            P.post = canned
            rc = A.main(["--gold", self.g, "--systems", f"A={self.a}", f"B={self.b}", "--models", "m", "--n", "5", "--out", self.d, "--min-words", "1"])
        finally: P.post = P_ask
        self.assertEqual(rc, 0)
        st = P.load_state(self.d); r = st["adjudication"][0]
        self.assertEqual((r["tokens"], r["right"], r["lenient"], r["a_right"], r["b_right"], r["neither"], r["invalid"]), (2, 1, 1, 0, 1, 1, 0))
        self.assertEqual((r["a_lenient"], r["b_lenient"]), (1, 1))   # A's preposition head on token 4 counts leniently; B is right on 6
        self.assertEqual(sent[0]["system"], A.SYSTEM)
        # a second run of the same model on the same pair replaces its row: the state is current, not a history
        def canned2(body, timeout): return {"response": "4: 5\n6: 1", "done_reason": "stop"}
        try:
            P.post = canned2
            A.main(["--gold", self.g, "--systems", f"A={self.a}", f"B={self.b}", "--models", "m", "--n", "5", "--out", self.d, "--min-words", "1"])
        finally: P.post = P_ask
        st = P.load_state(self.d); self.assertEqual(len(st["adjudication"]), 1); r = st["adjudication"][0]
        self.assertEqual((r["right"], r["lenient"]), (1, 2))
        self.assertEqual(r["prompt"], "bare")
        text = open(os.path.join(self.d, "RESULTS.md")).read()
        self.assertIn("## Adjudication between two parsers' heads", text); self.assertIn("| m | A / B | bare | all | 1 | 2 | 1/2 (50%) |", text)

    def test_the_guidelines_variant_carries_the_scheme_rules_and_is_its_own_row(self):
        sent = []
        def canned(body, timeout):
            sent.append(json.loads(body)); return {"response": "4: 7\n6: 1", "done_reason": "stop"}
        P_post = P.post
        try:
            P.post = canned
            args = ["--gold", self.g, "--systems", f"A={self.a}", f"B={self.b}", "--models", "m", "--n", "5", "--out", self.d, "--min-words", "1"]
            A.main(args); A.main(args + ["--guidelines"])
        finally: P.post = P_post
        self.assertTrue(sent[-1]["system"].startswith(A.SYSTEM) and A.GUIDELINES in sent[-1]["system"])
        self.assertNotIn(A.GUIDELINES, sent[0]["system"])
        rows = P.load_state(self.d)["adjudication"]
        self.assertEqual(sorted(r["prompt"] for r in rows), ["bare", "guidelines"])      # both rows kept, neither replaces the other
        md = open(P.render_results(self.d, P.load_state(self.d))).read()
        self.assertIn("| m | A / B | guidelines | all |", md); self.assertIn("| m | A / B | bare | all |", md)

    def test_the_witness_is_the_kits_own_translation_of_the_passage_and_restricts_the_pool(self):
        # a clone holding the kit's translation of the test work, cited by book.chapter, with a holder div for book 1
        clone = os.path.join(self.d, "clone"); wd = os.path.join(clone, "data", "tlg9999", "tlg999"); os.makedirs(wd)
        xml = ('<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body xml:base="urn:cts:greekLit:tlg9999.tlg999.kit-eng1">'
               '<div n="urn:cts:greekLit:tlg9999.tlg999.kit-eng1" type="translation" xml:lang="eng">'
               '<div type="textpart" subtype="level1" n="1" xml:base="urn:cts:greekLit:tlg9999.tlg999.kit-eng1">'
               '<div type="textpart" subtype="level2" n="1" xml:base="urn:cts:greekLit:tlg9999.tlg999.kit-eng1:1"><p>The baba  gave the gaga.</p></div>'
               '<div type="textpart" subtype="level2" n="2" xml:base="urn:cts:greekLit:tlg9999.tlg999.kit-eng1:1"><p>Second chapter.</p></div>'
               '<div type="textpart" subtype="level2" n="3" xml:base="urn:cts:greekLit:tlg9999.tlg999.kit-eng1:1"><p>Third.</p></div>'
               '</div></div></body></text></TEI>')
        open(os.path.join(wd, "tlg9999.tlg999.kit-eng1.xml"), "w").write(xml)
        self.assertEqual(A.translation_file(clone, "urn:cts:greekLit:tlg9999.tlg999.x-grc1", "kit-eng1"), os.path.join(wd, "tlg9999.tlg999.kit-eng1.xml"))
        self.assertIsNone(A.translation_file(clone, "urn:cts:greekLit:tlg9999.tlg999.x-grc1", "kit-eng1-high"))
        texts = A.passages(os.path.join(wd, "tlg9999.tlg999.kit-eng1.xml"))
        self.assertEqual(texts, {"1.1": "The baba gave the gaga.", "1.2": "Second chapter.", "1.3": "Third."})   # the holder div has no text of its own
        self.assertEqual(A.witness_for("1.2", texts), "Second chapter.")                       # exact
        self.assertEqual(A.witness_for("1.2-1.3", texts), "Second chapter. Third.")             # a range of siblings
        self.assertEqual(A.witness_for("1.2-3", texts), "Second chapter. Third.")               # the gold's short range form
        self.assertEqual(A.witness_for("1.1.4", texts), "The baba gave the gaga.")              # a deeper subdoc finds the passage it extends
        self.assertIsNone(A.witness_for("2.1", texts)); self.assertIsNone(A.witness_for(None, texts))
        # a gold file whose one sentence cites 1.1: with --witness the pool keeps it and the prompt carries the English
        g = os.path.join(self.d, "w.tb.xml"); open(g, "w").write(tb(S1).replace('<sentence id="1" ', '<sentence id="1" subdoc="1.1" '))
        sent = []
        def canned(body, timeout):
            sent.append(json.loads(body)); return {"response": "4: 7\n6: 1", "done_reason": "stop"}
        P_post = P.post
        try:
            P.post = canned
            base = ["--gold", g, "--systems", f"A={self.a}", f"B={self.b}", "--models", "m", "--n", "5", "--out", self.d, "--min-words", "1"]
            A.main(base + ["--witness", clone]); A.main(base + ["--witness-pool", clone]); A.main(base + ["--guidelines", "--witness", clone])
        finally: P.post = P_post
        self.assertIn("English translation of the passage holding the sentence", sent[0]["prompt"]); self.assertIn("The baba gave the gaga.", sent[0]["prompt"])
        self.assertNotIn("The baba gave the gaga.", sent[1]["prompt"])
        self.assertIn(A.GUIDELINES, sent[2]["system"]); self.assertIn("The baba gave the gaga.", sent[2]["prompt"])
        rows = P.load_state(self.d)["adjudication"]
        self.assertEqual(sorted((r["prompt"], r["pool"]) for r in rows), [("bare", "witnessed"), ("bare+witness", "witnessed"), ("guidelines+witness", "witnessed")])
        # a gold sentence without a subdoc the translation covers is left out of the pool
        g2 = os.path.join(self.d, "w2.tb.xml"); open(g2, "w").write(tb(S1).replace('<sentence id="1" ', '<sentence id="1" subdoc="9.9" '))
        self.assertEqual(A.main(["--gold", g2, "--systems", f"A={self.a}", f"B={self.b}", "--n", "5", "--out", self.d, "--min-words", "1", "--witness", clone, "--dry-run"]), 0)


if __name__ == "__main__": unittest.main()
