"""The treebank-question probe: sampling, gold answers and answer parsing, on invented sentences in the
shape of AGDT 2.1 files (nonsense Greek-letter words; no passage of any work)."""
import importlib.util, os, pathlib, random, tempfile, unittest

SPEC = importlib.util.spec_from_file_location("probe", pathlib.Path(__file__).resolve().parents[1] / "scripts" / "probe_treebank_questions.py")
probe = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(probe)


def word(i, form, lemma, postag, head, rel, **kw):
    extra = "".join(f' {k}="{v}"' for k, v in kw.items())
    return f'<word id="{i}" form="{form}" lemma="{lemma}" postag="{postag}" head="{head}" relation="{rel}"{extra}/>'


# sentence 1: finite PRED root (token 5), a preposition heading a noun (AuxP), punctuation; eligible
S1 = [word(1, "βαβα", "βαβος", "n-s---mn-", 5, "SBJ"), word(2, "δεδε", "δεδε", "g--------", 5, "AuxY"),
      word(3, "ἐνα", "ἐνα", "r--------", 5, "AuxP"), word(4, "γαγαν", "γαγη", "n-s---fa-", 3, "ADV"),
      word(5, "λελει", "λελω1", "v3spia---", 0, "PRED"), word(6, "ζαζα", "ζαζος", "a-p---mn-", 1, "ATR"),
      word(7, "κακα", "κακος", "n-p---nd-", 5, "OBJ"), word(8, "μαμα", "μαμος", "n-s---mg-", 7, "ATR"), word(9, ".", ".", "u--------", 0, "AuxK")]
# sentence 2: root is an infinitive: not eligible
S2 = [word(1, "βαβα", "βαβος", "n-s---mn-", 2, "SBJ"), word(2, "λελειν", "λελω", "v--pna---", 0, "PRED"),
      word(3, "γαγαν", "γαγη", "n-s---fa-", 2, "OBJ"), word(4, "κακα", "κακος", "n-p---nd-", 2, "ADV"),
      word(5, "μαμα", "μαμος", "n-s---mg-", 4, "ATR"), word(6, "ζαζα", "ζαζος", "a-p---mn-", 1, "ATR"),
      word(7, "δεδε", "δεδε", "g--------", 2, "AuxY"), word(8, "ἐνα", "ἐνα", "r--------", 2, "AuxP")]
# sentence 3: an elliptical node: not eligible
S3 = S1[:5] + [word(10, "[0]", "", "v--------", 0, "PRED", artificial="elliptic", insertion_id="5")] + S1[5:]


def tb(*sents):
    body = "".join(f'<sentence id="{i}" document_id="urn:cts:greekLit:tlg9999.tlg999.x-grc1">{"".join(ws)}</sentence>' for i, ws in enumerate(sents, 1))
    return f'<treebank version="2.1" xml:lang="grc" cts="urn:cts:greekLit:tlg9999.tlg999.x-grc1.tb"><body>{body}</body></treebank>'


class TestProbe(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.path = os.path.join(self.dir, "t.tb.xml")
        open(self.path, "w").write(tb(S1, S2, S3))

    def test_only_a_sentence_with_one_finite_pred_root_and_no_elliptical_node_is_eligible(self):
        pool, chosen = probe.sample([self.path], 5, 1, 4, 40)
        self.assertEqual([sid for _, sid, _ in pool], ["1"])
        self.assertEqual(len(chosen), 1)

    def test_gold_answers_come_from_the_attributes(self):
        _, chosen = probe.sample([self.path], 1, 3, 4, 40)
        qs = {name: (tid, gold, extra) for name, tid, gold, extra in chosen[0][3]}
        self.assertEqual(qs["main_verb"][1], "5")
        tid, gold, _ = qs["pos"]; self.assertEqual(gold, probe.POS[next(w for w in chosen[0][2] if w["id"] == tid)["postag"][0]])
        tid, gold, _ = qs["case"]; self.assertEqual(gold, probe.CASE[next(w for w in chosen[0][2] if w["id"] == tid)["postag"][7]])
        self.assertFalse(qs["lemma"][1][-1:].isdigit())                 # homograph digit stripped from the gold lemma
        tid, gold, extra = qs["head"]
        if gold == "3":                                                 # the noun under the preposition: lenient accepts the verb
            self.assertEqual(extra["lenient"], ["3", "5"])

    def test_the_homograph_digit_is_stripped_from_a_gold_lemma(self):
        self.assertEqual(probe.gold_lemma("λελω1"), "λελω"); self.assertEqual(probe.gold_lemma("λελω"), "λελω")

    def test_answers_are_parsed_to_the_golds_form(self):
        ws = [dict(id=str(i), form=f, postag="n-s---mn-") for i, f in enumerate(["βαβα", "λελει", "κακα"], 1)]
        self.assertEqual(probe.parse_answer("main_verb", "The finite verb is [2] λελει.", ws), "2")
        self.assertEqual(probe.parse_answer("main_verb", "λελει", ws), "2")                 # a bare form names the token
        self.assertEqual(probe.parse_answer("head", "It depends on token 1 (βαβα)", ws), "1")
        self.assertEqual(probe.parse_answer("pos", "Noun (a proper name).", ws), "noun")
        self.assertEqual(probe.parse_answer("pos", "It is an adjective used as a noun", ws), "adjective")
        self.assertEqual(probe.parse_answer("case", "Accusative singular", ws), "accusative")
        self.assertEqual(probe.parse_answer("lemma", "The lemma is κακός.", ws), "κακός")
        self.assertEqual(probe.parse_answer("lemma", "I cannot tell.", ws), "")
        self.assertTrue(probe.correct("lemma", "κακος", "κακός", {}))                        # accents forgiven, reported as such
        self.assertFalse(probe.correct("case", "", "dative", {}))

    def test_dry_run_calls_no_model(self):
        self.assertEqual(probe.main(["--gold", self.path, "--n", "2", "--dry-run", "--min-words", "4"]), 0)


if __name__ == "__main__": unittest.main()


class TestAlign(unittest.TestCase):
    def test_tokens_split_differently_are_unmatched_and_the_rest_keep_their_order(self):
        gold = ["βαβα", "οὐδὲ", "γαγαν", ",", "λελει", "ἀλλ̓"]
        other = ["βαβα", "οὐ", "δὲ", "γαγάν", ",", "λελει", "ἀλλ'"]   # οὐδέ split; an accent differs; elision marks differ
        m = probe.align(gold, other)
        self.assertEqual(m, {0: 0, 2: 3, 3: 4, 4: 5, 5: 6})

    def test_elliptical_nodes_leave_the_stream_and_heads_under_them_still_compare(self):
        d = tempfile.mkdtemp(); a = os.path.join(d, "a.xml"); b = os.path.join(d, "b.xml")
        open(a, "w").write(tb(S3)); open(b, "w").write(tb(S3))
        toks, heads = probe.stream(a)
        self.assertEqual(len(toks), len(S1)); self.assertNotIn(-2, heads)      # S3's placeholder governs nothing
        self.assertEqual(probe.compare_streams(a, b)["agreement"]["head"]["ok"], 8)


class TestAgreement(unittest.TestCase):
    def test_two_annotations_of_one_text_agree_where_they_say_the_same(self):
        d = tempfile.mkdtemp()
        a = os.path.join(d, "a.xml"); b = os.path.join(d, "b.xml")
        open(a, "w").write(tb(S1))
        # system b: same tokens with big ids, one lemma accent, one head and one case changed, relation suffix
        B = [word(901, "βαβα", "βαβος", "n-s---mn-", 905, "SBJ_CO"), word(902, "δεδε", "δεδε", "g--------", 905, "AuxY"),
             word(903, "ἐνα", "ἐνα", "r--------", 905, "AuxP"), word(904, "γαγαν", "γαγή", "n-s---fa-", 903, "ADV"),
             word(905, "λελει", "λελω", "v3spia---", 0, "PRED"), word(906, "ζαζα", "ζαζος", "a-p---mn-", 907, "ATR"),
             word(907, "κακα", "κακος", "n-p---na-", 905, "OBJ"), word(908, "μαμα", "μαμος", "n-s---mg-", 907, "ATR"), word(909, ".", ".", "u--------", 0, "AuxK")]
        open(b, "w").write(tb(B))
        r = probe.compare_streams(a, b)["agreement"]
        self.assertEqual((r["lemma"]["ok"], r["lemma"]["n"]), (8, 8))      # accents forgiven, homograph digit stripped
        self.assertEqual((r["pos"]["ok"], r["postag"]["ok"]), (8, 7))     # one case differs
        self.assertEqual(r["head"]["ok"], 7)                               # ζαζα re-attached
        self.assertEqual(r["relation"]["ok"], 8)                           # _CO suffix ignored

    def test_the_other_systems_answers_are_read_off_the_aligned_annotation(self):
        d = tempfile.mkdtemp(); g = os.path.join(d, "g.xml"); o = os.path.join(d, "o.xml")
        open(g, "w").write(tb(S1)); open(o, "w").write(tb(S1))
        gt, _ = probe.stream(g); ot, oh = probe.stream(o)
        m = probe.align([w.get("form") for _, w in gt], [w.get("form") for _, w in ot])
        ws = [w for _, w in gt]; g2 = {w["id"]: i for i, w in enumerate(ws)}
        self.assertEqual(probe.compare_answer("main_verb", None, ws, (m, ot, oh, g2)), "5")
        self.assertEqual(probe.compare_answer("case", "4", ws, (m, ot, oh, g2)), "accusative")
        self.assertEqual(probe.compare_answer("head", "4", ws, (m, ot, oh, g2)), "3")
        self.assertEqual(probe.compare_answer("lemma", "5", ws, (m, ot, oh, g2)), "λελω")


    def test_only_keeps_the_tokens_of_sentences_the_other_system_annotated_the_asked_way(self):
        d = tempfile.mkdtemp(); g = os.path.join(d, "g.xml"); o = os.path.join(d, "o.xml")
        open(g, "w").write(tb(S1, S1))
        # the other system: GLAUx shape, first sentence imported (manual), second its parser's (auto) with one head changed
        A = [w.replace('head="1"', 'head="7"') if 'id="6"' in w else w for w in S1]
        body = (f'<sentence id="1" analysis="manual">{"".join(S1)}</sentence>'
                f'<sentence id="2" analysis="auto">{"".join(A)}</sentence>')
        open(o, "w").write(f'<treebank version="2"><body>{body}</body></treebank>')
        self.assertEqual(probe.compare_streams(g, o)["agreement"]["head"], {"n": 16, "ok": 15})
        auto = probe.compare_streams(g, o, probe.only_spec("analysis=auto"))
        self.assertEqual(auto["agreement"]["head"], {"n": 8, "ok": 7}); self.assertEqual(auto["tokens_a"], 18)
        self.assertEqual(probe.compare_streams(g, o, ("analysis", "manual"))["agreement"]["head"], {"n": 8, "ok": 8})
        self.assertEqual(probe.compare_streams(g, o, ("analysis", "other"))["agreement"]["head"], {"n": 0, "ok": 0})
        # a question's sentence is covered only when every aligned token sits in a passing sentence
        gt, _ = probe.stream(g); ot, oh = probe.stream(o); attrs = probe.sentence_attrs(o)
        m = probe.align([w.get("form") for _, w in gt], [w.get("form") for _, w in ot])
        gidx = {}
        for sid, ws in (("1", S1), ("2", S1)):
            for w in [dict(id=str(i)) for i in range(1, 10)]: gidx[(sid, w["id"])] = len(gidx)
        ws = [dict(id=str(i)) for i in range(1, 10)]
        self.assertFalse(probe.covered((m, ot, oh, gidx, attrs), "1", ws, ("analysis", "auto")))
        self.assertTrue(probe.covered((m, ot, oh, gidx, attrs), "2", ws, ("analysis", "auto")))
        with self.assertRaises(SystemExit): probe.only_spec("analysis")


class TestConllu(unittest.TestCase):
    def test_oga_conllu_reads_as_agdt_words_with_elliptical_nodes_marked(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, "tlg9999.tlg999.x-grc1.tok01_sentence-seg01_annotated_lemma.conllu")
        open(p, "w").write("1\tβαβα\tβαβος\tn\tn-s---mn-\tCase=n\t3\tSBJ\t_\tt_1\n2\t[0]\t[0]\t-\t---------\t_\t0\tPRED\t_\te_1\n"
                           "3\tλελει\tλελω\tv\tv3spia---\t_\t2\tPRED\t_\tt_2\n\n1\tκακα\tκακος\tn\tn-p---nd-\t_\t0\tPRED\t_\tt_3\n")
        ss = list(probe.sentences(p))
        self.assertEqual([sid for _, sid, _ in ss], ["1", "2"]); self.assertEqual(ss[0][0], "tlg9999.tlg999.x-grc1")
        self.assertEqual(ss[0][2][0]["postag"], "n-s---mn-"); self.assertEqual(ss[0][2][0]["relation"], "SBJ")
        self.assertTrue(probe.is_artificial(ss[0][2][1])); self.assertFalse(probe.is_artificial(ss[0][2][2]))
        toks, heads = probe.stream(p)
        self.assertEqual(len(toks), 3); self.assertEqual(heads, [1, -2, -1])            # the verb hangs under the elliptical node

    def test_two_directories_compare_work_by_work_and_sum(self):
        d = tempfile.mkdtemp(); a = os.path.join(d, "a"); b = os.path.join(d, "b"); os.makedirs(a); os.makedirs(b)
        open(os.path.join(a, "tlg9999.tlg999.x-grc1.tb.xml"), "w").write(tb(S1)); open(os.path.join(b, "tlg9999.tlg999.y-grc1.tok01.conllu"), "w").write(
            "\n".join("\t".join([str(i), f, l, pt[0], pt, "_", str(h), r, "_", f"t_{i}"]) for i, (f, l, pt, h, r) in enumerate(
                [("βαβα", "βαβος", "n-s---mn-", 5, "SBJ"), ("δεδε", "δεδε", "g--------", 5, "AuxY"), ("ἐνα", "ἐνα", "r--------", 5, "AuxP"),
                 ("γαγαν", "γαγη", "n-s---fa-", 3, "ADV"), ("λελει", "λελω", "v3spia---", 0, "PRED"), ("ζαζα", "ζαζος", "a-p---mn-", 1, "ATR"),
                 ("κακα", "κακος", "n-p---nd-", 5, "OBJ"), ("μαμα", "μαμος", "n-s---mg-", 7, "ATR"), (".", ".", "u--------", 0, "AuxK")], 1)) + "\n")
        open(os.path.join(a, "tlg9999.tlg998.x-grc1.tb.xml"), "w").write(tb(S1))         # no match in b: skipped
        r = probe.compare_streams(a, b)
        self.assertEqual(r["files"], 1); self.assertEqual(r["agreement"]["head"], {"n": 8, "ok": 8})
        r = probe.compare_streams(os.path.join(a, "tlg9999.tlg999.x-grc1.tb.xml"), b)       # one file against the directory: its match
        self.assertEqual(r["agreement"]["head"], {"n": 8, "ok": 8})
        with self.assertRaises(SystemExit): probe.compare_streams(os.path.join(a, "tlg9999.tlg998.x-grc1.tb.xml"), b)


class TestResultsState(unittest.TestCase):
    def test_results_are_rendered_whole_from_the_state_with_each_section_under_its_heading(self):
        d = tempfile.mkdtemp()
        st = probe.load_state(d)
        st["agreement"].append({"label": "A vs B", "what": "x / y", "tokens_a": 9, "tokens_b": 9, "aligned": 9, "when": "now",
                                "agreement": {k: {"n": 8, "ok": 7} for k in ("lemma", "pos", "postag", "head", "relation")}})
        r = {q: {"n": 2, "ok": 1, "lenient_ok": 1} for q in probe.QUESTIONS}; r.update(secs=4.0, calls=10)
        st["runs"].append({"run": "t", "meta": "m", "table": {"model-x": r}})
        text = open(probe.save_state(d, st)).read()
        self.assertLess(text.index("## Run t"), text.index("## Agreement"))
        self.assertIn("| model-x | 1/2 (50%)", text); self.assertIn("| A vs B | x / y | 9 / 9 | 9 | 7/8 (87.5%)", text)
        self.assertEqual(probe.load_state(d)["runs"][0]["run"], "t")

    def test_a_reply_that_hits_the_token_cap_with_nothing_visible_is_a_cut_off_not_an_answer(self):
        self.assertEqual(probe.reply({"response": "", "done_reason": "length"}), ("", True))
        self.assertEqual(probe.reply({"response": " 3 ", "done_reason": "stop"}), ("3", False))
        self.assertEqual(probe.reply({"response": "3", "done_reason": "length"}), ("3", False))
        d = tempfile.mkdtemp(); st = probe.load_state(d)
        r = {q: {"n": 2, "ok": 0, "lenient_ok": 0} for q in probe.QUESTIONS}; r.update(secs=4.0, calls=10, cut=10)
        old = {q: {"n": 2, "ok": 1, "lenient_ok": 1} for q in probe.QUESTIONS}; old.update(secs=4.0, calls=10)
        st["runs"].append({"run": "t", "meta": "m", "table": {"capped": r, "older-run-row": old}})
        text = open(probe.save_state(d, st)).read()
        self.assertIn("| cut off | s/call |", text)
        self.assertIn("| capped | 0/2 (0%)", text); self.assertIn("| 10 | 0.4 |", text); self.assertIn("| 0 | 0.4 |", text)

    def test_a_cut_off_reply_is_asked_once_more_at_a_larger_cap(self):
        import json as J
        sent = []
        def flaky(body, timeout):
            sent.append(J.loads(body)["options"]["num_predict"])
            return {"response": "", "done_reason": "length"} if len(sent) == 1 else {"response": "3", "done_reason": "stop"}
        text, _, cut, retried = probe.ask("m", "p", send=flaky)
        self.assertEqual((text, cut, retried), ("3", False, True))
        self.assertEqual(sent, [probe.NUM_PREDICT, probe.NUM_PREDICT * probe.RETRY_CAP])
        always = lambda body, timeout: {"response": "", "done_reason": "length"}
        self.assertEqual(probe.ask("m", "p", send=always)[2:], (True, True))
        once = lambda body, timeout: {"response": "7", "done_reason": "stop"}
        self.assertEqual(probe.ask("m", "p", send=once)[2:], (False, False))

    def test_a_vote_between_systems_counts_agreed_right_open_and_oracle_tokens(self):
        d = tempfile.mkdtemp(); g = os.path.join(d, "g.tb.xml"); open(g, "w").write(tb(S1))
        # system A: one head wrong (ζαζα under κακα); system B: one lemma accent, the same head wrong, one case wrong
        A = [word(1, "βαβα", "βαβος", "n-s---mn-", 5, "SBJ"), word(2, "δεδε", "δεδε", "g--------", 5, "AuxY"),
             word(3, "ἐνα", "ἐνα", "r--------", 5, "AuxP"), word(4, "γαγαν", "γαγη", "n-s---fa-", 3, "ADV"),
             word(5, "λελει", "λελω", "v3spia---", 0, "PRED"), word(6, "ζαζα", "ζαζος", "a-p---mn-", 7, "ATR"),
             word(7, "κακα", "κακος", "n-p---nd-", 5, "OBJ"), word(8, "μαμα", "μαμος", "n-s---mg-", 7, "ATR"), word(9, ".", ".", "u--------", 0, "AuxK")]
        B = [word(1, "βαβα", "βαβος", "n-s---mn-", 5, "SBJ"), word(2, "δεδε", "δεδε", "g--------", 5, "AuxY"),
             word(3, "ἐνα", "ἐνα", "r--------", 5, "AuxP"), word(4, "γαγαν", "γαγή", "n-s---fa-", 3, "ADV"),
             word(5, "λελει", "λελω", "v3spia---", 0, "PRED"), word(6, "ζαζα", "ζαζος", "a-p---mn-", 7, "ATR"),
             word(7, "κακα", "κακος", "n-p---na-", 5, "OBJ"), word(8, "μαμα", "μαμος", "n-s---mg-", 7, "ATR"), word(9, ".", ".", "u--------", 0, "AuxK")]
        pa = os.path.join(d, "a.xml"); pb = os.path.join(d, "b.xml"); open(pa, "w").write(tb(A)); open(pb, "w").write(tb(B))
        r = probe.vote_streams([g], [("A", pa), ("B", pb)])
        self.assertEqual((r["files"], r["tokens"]), (1, 8))
        h = r["fields"]["head"]
        self.assertEqual((h["n"], h["agreed"], h["agreed_ok"], h["oracle"]), (8, 8, 7, 7))   # both wrong the same way: agreed but not right
        pt = r["fields"]["postag"]
        self.assertEqual((pt["agreed"], pt["agreed_ok"], pt["oracle"], pt["single"]["A"], pt["single"]["B"]), (7, 7, 8, 8, 7))  # one open token, A right there
        self.assertEqual(r["fields"]["lemma"]["agreed"], 8)                                    # accents are not a disagreement
        self.assertEqual(probe.majority(["x", "y", "x"]), "x"); self.assertIsNone(probe.majority(["x", "y"]))
        st = probe.load_state(d); st["votes"].append({"label": "A + B", "what": "g", "tokens": 8, "fields": r["fields"], "when": "now"})
        text = open(probe.save_state(d, st)).read()
        self.assertIn("## Voting between systems on gold", text); self.assertIn("| A + B | g | 8 | head | 100.0% | 87.5% | A 87.5% | 87.5% | now |", text)

    def test_question_indices_skip_elliptical_nodes_like_the_stream(self):
        d = tempfile.mkdtemp(); g = os.path.join(d, "g.xml"); o = os.path.join(d, "o.xml")
        open(g, "w").write(tb(S3)); open(o, "w").write(tb(S1))                 # same text; the gold copy carries a placeholder node
        gt, _ = probe.stream(g); ot, oh = probe.stream(o)
        m = probe.align([w.get("form") for _, w in gt], [w.get("form") for _, w in ot])
        ws = list(probe.sentences(g))[0][2]
        g2 = {w["id"]: i for i, w in enumerate(w for w in ws if not probe.is_artificial(w))}
        self.assertEqual(probe.compare_answer("head", "8", ws, (m, ot, oh, g2)), "7")
        self.assertEqual(probe.compare_answer("case", "7", ws, (m, ot, oh, g2)), "dative")
