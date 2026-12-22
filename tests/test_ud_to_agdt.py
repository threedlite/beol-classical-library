"""The UD -> AGDT structural conversion, on invented sentences in the shape of each rule."""
import importlib.util, pathlib, unittest

SPEC = importlib.util.spec_from_file_location("u2a", pathlib.Path(__file__).resolve().parents[1] / "scripts" / "ud_to_agdt.py")
u2a = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(u2a)


def W(i, form, head, rel): return dict(id=str(i), form=form, head=str(head), relation=rel)
def tree(ws): return {w["id"]: (w["head"], w["relation"]) for w in ws}


class TestConvert(unittest.TestCase):
    def test_a_preposition_becomes_the_head_of_its_noun(self):
        ws = [W(1, "βαβα", 4, "nsubj"), W(2, "ἐνα", 3, "case"), W(3, "γαγαν", 4, "obl"), W(4, "λελει", 0, "root"), W(5, ".", 4, "punct")]
        t = tree(u2a.convert(ws))
        self.assertEqual(t["2"], ("4", "AuxP")); self.assertEqual(t["3"], ("2", "ADV"))
        self.assertEqual(t["4"], ("0", "PRED")); self.assertEqual(t["1"], ("4", "SBJ")); self.assertEqual(t["5"], ("4", "AuxK"))

    def test_the_conjunction_heads_its_conjuncts(self):
        ws = [W(1, "βαβα", 4, "nsubj"), W(2, "και", 3, "cc"), W(3, "κακα", 1, "conj"), W(4, "λελει", 0, "root")]
        t = tree(u2a.convert(ws))
        self.assertEqual(t["2"], ("4", "COORD")); self.assertEqual(t["1"], ("2", "SBJ_CO")); self.assertEqual(t["3"], ("2", "SBJ_CO"))

    def test_a_coordination_without_a_conjunction_is_left_as_it_is(self):
        ws = [W(1, "βαβα", 3, "nsubj"), W(2, "κακα", 1, "conj"), W(3, "λελει", 0, "root")]
        t = tree(u2a.convert(ws))
        self.assertEqual(t["2"], ("1", "ExD")); self.assertEqual(t["1"], ("3", "SBJ"))

    def test_the_copula_becomes_the_clause_head_and_takes_the_subject(self):
        ws = [W(1, "βαβα", 3, "nsubj"), W(2, "ἐστι", 3, "cop"), W(3, "ζαζα", 0, "root"), W(4, "μαμα", 3, "nmod"), W(5, ".", 3, "punct")]
        t = tree(u2a.convert(ws))
        self.assertEqual(t["2"], ("0", "PRED")); self.assertEqual(t["3"], ("2", "PNOM"))
        self.assertEqual(t["1"], ("2", "SBJ")); self.assertEqual(t["4"], ("3", "ATR")); self.assertEqual(t["5"], ("2", "AuxK"))

    def test_the_subordinator_heads_its_clause(self):
        ws = [W(1, "λελει", 0, "root"), W(2, "ὁτε", 3, "mark"), W(3, "γαγει", 1, "advcl")]
        t = tree(u2a.convert(ws))
        self.assertEqual(t["2"], ("1", "AuxC")); self.assertEqual(t["3"], ("2", "ADV"))

    def test_a_coordinated_noun_under_a_preposition_keeps_the_phrase_together(self):
        ws = [W(1, "λελει", 0, "root"), W(2, "ἐνα", 3, "case"), W(3, "βαβα", 1, "obl"), W(4, "και", 5, "cc"), W(5, "κακα", 3, "conj")]
        t = tree(u2a.convert(ws))
        self.assertEqual(t["4"], ("1", "COORD")); self.assertEqual(t["2"], ("4", "AuxP_CO")); self.assertEqual(t["3"], ("2", "ADV"))
        self.assertEqual(t["5"], ("4", "ADV_CO"))

    def test_ud_is_recognised_by_its_label_shape(self):
        self.assertTrue(u2a.is_ud([W(1, "x", 0, "root"), W(2, "y", 1, "acl:relcl")]))
        self.assertFalse(u2a.is_ud([W(1, "x", 0, "PRED"), W(2, "y", 1, "ATR")]))
        self.assertFalse(u2a.is_ud([]))


class TestPyaegeanWriter(unittest.TestCase):
    def test_a_conllu_block_has_ten_columns_and_the_gold_sentence_id(self):
        spec = importlib.util.spec_from_file_location("pw", pathlib.Path(__file__).resolve().parents[1] / "scripts" / "parse_with_pyaegean.py")
        pw = importlib.util.module_from_spec(spec); spec.loader.exec_module(pw)
        block = pw.conllu_block("7", ["βαβα", "λελει"], ["βαβος", "λελω"], ["NOUN", "VERB"], ["n-s---mn-", "v3spia---"], None, [2, 0], ["nsubj", "root"])
        lines = block.split("\n")
        self.assertEqual(lines[0], "# sent_id = 7"); self.assertEqual(len(lines), 4)
        self.assertEqual(lines[2].split("\t"), ["1", "βαβα", "βαβος", "NOUN", "n-s---mn-", "_", "2", "nsubj", "_", "t_1"])
        doc = pw.conllu_document(["# h"], [block, block])
        self.assertEqual(doc.count("\n\n"), 2); self.assertTrue(doc.startswith("# h\n# sent_id"))   # a blank line ends each sentence
        import tempfile, os
        d = tempfile.mkdtemp(); p = os.path.join(d, "x.tb.xml")
        open(p, "w").write('<treebank><sentence id="1"><word id="1" form="βαβα"/><word id="2" form="[0]" artificial="elliptic"/><word id="3" form="λελει"/></sentence></treebank>')
        self.assertEqual(list(pw.gold_sentences(p)), [("1", ["βαβα", "λελει"])])
