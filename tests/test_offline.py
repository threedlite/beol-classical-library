"""Offline tests: no Ollama, no network. Run: python3 -m unittest discover -s tests"""
import json, os, re, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import glossary as G, kit, langs, sources
from util import read_json, read_text, write_json, write_text


def make_work(cfg=None, units=None, gloss_rows=None, root=None):
    d = tempfile.mkdtemp(dir=root)      # `root`: a fresh directory when the test must see no other run beside the work
    os.makedirs(f"{d}/src")
    base = {"title": "Test Work", "author": "Anon", "source_lang": "ar", "source_lang_name": "Arabic"}
    write_json(f"{d}/work.json", {**base, **(cfg or {})})
    write_json(f"{d}/src/units.json", units or [])
    if gloss_rows:
        with open(f"{d}/glossary.tsv", "w", encoding="utf-8") as f:
            f.write("source\tkey\ttarget\taccept\tmode\ttype\n")
            for r in gloss_rows: f.write("\t".join(r) + "\n")
    return d


class TestArabicMatching(unittest.TestCase):
    A = langs.get("ar")

    def count(self, text, term):
        return langs.count_term(self.A.seq(text), self.A.term_key(term))

    def test_clitics_and_article(self):
        self.assertEqual(self.count("وبالعصبية يكون الملك", "عصبية"), 1)
        self.assertEqual(self.count("وبالعصبية يكون الملك", "الملك"), 1)

    def test_possessive_suffix(self):
        self.assertEqual(self.count("إنّ عصبيّتهم قويّة", "عصبية"), 1)

    def test_separately_written_conjunction(self):
        t = "صلّى الله عليه و سلّم ثم صلّى الله عليه وسلّم"
        self.assertEqual(self.count(t, "صلى الله عليه وسلم"), 2)

    def test_no_false_plural_match(self):
        self.assertEqual(self.count("الملوك", "ملك"), 0)

    def test_latin(self):
        L = langs.get("la")
        self.assertEqual(langs.count_term(L.seq("Gallia est omnis divisa"), L.term_key("Gallia")), 1)


class TestChunking(unittest.TestCase):
    def test_headings_and_clause_cuts(self):
        long_sentence = " ".join(["كلمة"] * 200 + ["وقال"] + ["كلمة"] * 300)   # one 501-word sentence
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [
            ["h", "الفصل الأول"], ["p", "نص قصير جدا."], ["h", "الفصل الثاني"], ["p", long_sentence]]}]
        w = kit.Work(make_work(units=units))
        chunks = kit.build_chunks(w)
        for c in chunks:
            self.assertFalse(c["text"].rstrip().split("\n")[-1].startswith("§"), "chunk ends on a heading")
        # the over-long sentence is cut at the clause boundary (the word beginning with و)
        self.assertTrue(any(c["text"].startswith("وقال") for c in chunks))
        self.assertEqual(sum(c["words"] for c in chunks), 2 + 3 + 2 + 501)


class TestMechanical(unittest.TestCase):
    def setUp(self):
        self.w = kit.Work(make_work(cfg={"length_ratio": [0.5, 3.0]}, gloss_rows=[
            ["عصبية", "عصبية", "group solidarity", "solidarity", "hard", "concept"],
            ["ملك", "ملك", "royal authority", "royal;authori", "soft", "concept"],
            ["صلى الله عليه وسلم", "صلي له عليه سلم", "God bless him and grant him peace",
             "god;bless;grant;peace", "count", "formula"]]))

    def test_clean(self):
        ar = "اعلم أنّ العصبيّة بها يكون الملك"
        self.assertEqual(kit.mechanical(self.w, ar, "Know that it is by group solidarity that royal authority comes about.", 0), ([], []))

    def test_hard_and_soft_terms(self):
        hard, soft = kit.mechanical(self.w, "اعلم أنّ العصبيّة بها يكون الملك", "Know that by group feeling comes the kingship of rulers.", 0)
        self.assertTrue(any("عصبية" in h for h in hard))
        self.assertTrue(any("ملك" in s for s in soft))

    def test_formula_omitted_and_added(self):
        ar = "قال النبي صلّى الله عليه و سلّم كذا وكذا في الأمر"
        hard, _ = kit.mechanical(self.w, ar, "The Prophet said such and such in the matter.", 0)
        self.assertTrue(any("formula" in h for h in hard))
        hard, _ = kit.mechanical(self.w, "قال الرجل كذا وكذا في الأمر",
                                 "The man, God bless him and grant him peace, said such and such.", 0)
        self.assertTrue(any("remove it" in h for h in hard))

    def test_names_match_exact_forms_only(self):
        w = kit.Work(make_work(gloss_rows=[["الأبواب", "ابواب", "al-Abwāb", "abwab", "hard", "name"],
                                           ["العمران", "عمران", "social organization (ʿumrān)", "soci;organizat", "hard", "concept"]]))
        self.assertEqual(w.chunk_gloss("مرتبطة على أبوابه"), [])                  # "his gates", not the name
        self.assertEqual(len(w.chunk_gloss("وصل إلى الأبواب")), 1)
        self.assertEqual(len(w.chunk_gloss("وما وراء النهر والأبواب")), 1)      # with conjunction
        self.assertEqual(w.chunk_gloss("في سائر أبواب الإمارة"), [])             # article-less common noun
        w2 = kit.Work(make_work(gloss_rows=[["العبّاس", "عباس", "al-ʿAbbās", "abbas", "hard", "name"],
                                            ["بني العبّاس", "بني عباس", "Banū al-ʿAbbās", "banu;abbas", "hard", "name"]]))
        self.assertEqual([g["src"] for g, _ in w2.chunk_gloss("دولة بني العبّاس")], ["بني العبّاس"])
        self.assertEqual(len(w2.chunk_gloss("بني العبّاس وعمّه العبّاس")), 2)   # a separate occurrence stays
        self.assertIn("social organization\n", w.gloss_block("في العمران") + "\n")  # no "(ʿumrān)" in prompts
        self.assertNotIn("(ʿumrān)", w.gloss_block("في العمران"))

    def test_gloss_block_per_passage(self):
        b = self.w.gloss_block("اعلم أنّ العصبيّة قويّة")
        self.assertIn("group solidarity", b)
        self.assertNotIn("royal authority", b)          # only entries occurring in the passage
        self.assertEqual(self.w.gloss_block("نص بلا مصطلحات"), "")

    def test_script_preamble_length(self):
        hard, _ = kit.mechanical(self.w, "كلمة " * 50, "Here is the translation:\nWord العربية.", 0)
        self.assertTrue(any("script" in h for h in hard))
        self.assertTrue(any("preamble" in h for h in hard))
        self.assertTrue(any("short" in h for h in hard))


class TestReviewMerge(unittest.TestCase):
    def test_agreement(self):
        w = kit.Work(make_work())
        c = {"text": "إنّ جموع رستم الّذين زحف بهم سعد كانوا ستّين ألفا", "n_head": 0}
        a = "- MISTRANSLATION | Arabic: «جموع رستم الّذين زحف بهم سعد» | English: «with whom» | against"
        b = "OK"
        cc = "- MISTRANSLATION | Arabic: «زحف بهم سعد» | English: «with whom Saʿd marched» | against them"
        rec = kit.merge_review_files(w, c, [a, b, cc], "The hosts of Rustam against whom Saʿd marched were sixty thousand.")
        self.assertEqual([i["agree"] for i in rec["issues"]], [2])
        self.assertFalse(rec["passed"])
        rec = kit.merge_review_files(w, c, ["OK", "OK", "OK"], "The hosts of Rustam against whom Saʿd marched were sixty thousand.")
        self.assertTrue(rec["passed"])

    def test_empty_review_is_not_a_pass(self):
        self.assertFalse(kit.review_ok(""))
        self.assertTrue(kit.review_ok("OK."))


class TestGlossaryHelpers(unittest.TestCase):
    def test_agreement_key_ignores_parentheses_and_inflection(self):
        self.assertEqual(G.agree_key("group solidarity (ʿaṣabiyya)"), G.agree_key("Group Solidarity"))
        self.assertTrue(all(s in G.fold("the dynasties") for s in G.stems("dynasty")))

    def test_placeholder_renderings_rejected(self):
        self.assertFalse(G.real_rendering("ambiguous"))
        self.assertFalse(G.real_rendering("n/a"))
        self.assertTrue(G.real_rendering("al-Rashīd"))

    def test_same_name_allows_only_orthography(self):
        self.assertTrue(G.same_name("al-Rashid", "al-Rashīd"))
        self.assertTrue(G.same_name("Mu'awiya", "Muʿāwiya"))
        self.assertTrue(G.same_name("hasan", "al-Ḥasan"))
        self.assertFalse(G.same_name("al-Rashid", "al-Mahdī"))
        self.assertFalse(G.same_name("Umar", "ʿUthmān"))

    def test_parse_json_list(self):
        self.assertEqual(G.parse_json_list('noise [{"term": "x"}] tail'), [{"term": "x"}])
        self.assertEqual(G.parse_json_list("not json"), [])


class TestOutputHandling(unittest.TestCase):
    def test_clean_output(self):
        self.assertEqual(kit.clean_output("**Translation:**\nKnow that"), "Know that")
        self.assertEqual(kit.clean_output("```\nText\n```"), "Text")

    def test_parse_edits(self):
        self.assertEqual(kit.parse_edits('[{"old": "a b", "new": "c d"}]'), [("a b", "c d")])


class TestSources(unittest.TestCase):
    def test_text_adapter(self):
        d = tempfile.mkdtemp()
        f = os.path.join(d, "b.txt")
        write_text(f, "# Book One\n\nFirst paragraph\ncontinues.\n\nCHAPTER II\nSecond.\n")
        sources.from_text(d, [f], r"^CHAPTER [IVX]+$")
        u = read_json(f"{d}/src/units.json")[0]
        self.assertEqual(u["blocks"], [["h", "Book One"], ["p", "First paragraph continues."],
                                       ["h", "CHAPTER II"], ["p", "Second."]])


def fake_repo(author="Marcianus, of Heraclea", title="Periplus maris exteri"):
    repo = tempfile.mkdtemp(); d = f"{repo}/data/tlg4003/tlg001"; os.makedirs(d)
    write_text(f"{repo}/data/tlg4003/__cts__.xml", f'<ti:textgroup xmlns:ti="http://chs.harvard.edu/xmlns/cts" urn="urn:cts:greekLit:tlg4003"><ti:groupname xml:lang="eng">{author}</ti:groupname></ti:textgroup>')
    write_text(f"{d}/__cts__.xml", f'<ti:work xmlns:ti="http://chs.harvard.edu/xmlns/cts" urn="urn:cts:greekLit:tlg4003.tlg001"><ti:title xml:lang="lat">{title}</ti:title></ti:work>')
    return repo


class TestTitleStage(unittest.TestCase):
    """The English names for the front matter and cover (kit.stage_title): the clone's own author and
    title (sources.cts_names) rendered by the synthesis model, kept only when the answer is one JSON
    object with two clean strings, cached by the inputs' hash, written per edition into the cts.json
    entries and from there into the TEI header."""
    URN = "urn:cts:greekLit:tlg4003.tlg001.1st1K-grc1"

    def work(self, repo):
        units = [{"id": "U000", "source": self.URN + ":1", "title": None, "blocks": [["p", "نص " * 30]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9], "source": {"adapter": "cts", "repo": repo, "urns": [self.URN]}}))
        kit.build_chunks(w); c = w.chunks()[0]
        w.wr(c["id"], "final_0.txt", "Text of the opening and so on " * 5)
        return w, c

    def test_cts_names_come_from_the_clones_metadata(self):
        repo = fake_repo()
        self.assertEqual(sources.cts_names(repo, self.URN), ("Marcianus, of Heraclea", "Periplus maris exteri"))
        self.assertEqual(sources.cts_names(repo, "urn:cts:greekLit:tlg9999.tlg001.x"), ("", ""))

    def test_the_names_are_asked_of_two_models_validated_and_written_through(self):
        repo = fake_repo(); w, c = self.work(repo)
        calls = []; orig = kit.ollama
        kit.ollama = lambda w_, model, system, prompt, **k: (calls.append((model, prompt)), '{"author": "Marcian of Heraclea", "title": "Periplus  of the outer Sea"}' if model != w.synth else '{"author": "Marcian of Heraclea", "title": "Periplus of the Outer Sea"}')[1]
        try:
            kit.stage_title(w, [c]); kit.stage_title(w, [c])                               # the second run finds the hash and asks nothing
        finally:
            kit.ollama = orig
        self.assertEqual([m for m, _ in calls], kit.title_models(w)[:2])                   # the synthesis model and one other; they agree but for case and spacing
        self.assertIn("Catalogue title: Periplus maris exteri", calls[0][1]); self.assertIn("Text of the opening", calls[0][1])
        t = read_json(f"{w.dir}/titles.json")[self.URN]
        self.assertEqual((t["author_en"], t["title_en"], t["from"]), ("Marcian of Heraclea", "Periplus of the Outer Sea", {"author": "Marcianus, of Heraclea", "title": "Periplus maris exteri"}))
        kit.write_cts_json(w, {self.URN: {"1": {"ref": "1", "text": "x"}}})
        e = read_json(f"{w.out}/{os.path.splitext(w.cfg['output_name'])[0]}.cts.json")[0]
        self.assertEqual((e["title"], e["author"], e["title_en"], e["author_en"]),
                         ("Periplus maris exteri", "Marcianus, of Heraclea", "Periplus of the Outer Sea", "Marcian of Heraclea"))
        # retiring the stage removes the names so a rerun asks again
        kit.retire_stage(w, "title"); self.assertFalse(os.path.exists(f"{w.dir}/titles.json"))

    def test_a_disagreement_goes_to_a_third_model_and_no_majority_means_no_name(self):
        repo = fake_repo(); w, c = self.work(repo); models = kit.title_models(w); self.assertEqual(len(models), 3)
        answers = {models[0]: '{"author": "Marcian of Heraclea", "title": "Strategems"}', models[1]: '{"author": "Marcian of Heraclea", "title": "Stratagems"}', models[2]: "2"}
        asked = []; orig = kit.ollama
        kit.ollama = lambda w_, model, system, prompt, **k: (asked.append((model, prompt)), answers[model])[1]
        try:
            kit.stage_title(w, [c])
        finally:
            kit.ollama = orig
        t = read_json(f"{w.dir}/titles.json")[self.URN]
        self.assertEqual((t["author_en"], t["title_en"]), ("Marcian of Heraclea", "Stratagems"))        # the judge picked the second
        self.assertEqual([m for m, _ in asked], models); self.assertIn("1. Strategems\n2. Stratagems", asked[2][1])
        self.assertEqual(t["votes"], [{"author": "Marcian of Heraclea", "title": "Strategems"}, {"author": "Marcian of Heraclea", "title": "Stratagems"}])
        answers[models[2]] = "neither"; os.remove(f"{w.dir}/titles.json")
        kit.ollama = lambda w_, model, system, prompt, **k: answers[model]
        try:
            kit.stage_title(w, [c])
        finally:
            kit.ollama = orig
        self.assertEqual(read_json(f"{w.dir}/titles.json")[self.URN]["title_en"], "")                 # no majority: the catalogue's title stays

    def test_an_answer_that_is_not_two_clean_strings_gives_no_names(self):
        repo = fake_repo(); w, c = self.work(repo)
        for ans in ("Sure! Marcian of Heraclea, Periplus", '{"author": "نص", "title": "Periplus"}', '{"author": "", "title": "x\ny"}', '{"title": "' + "a" * 200 + '"}'):
            orig = kit.ollama; kit.ollama = lambda *a, **k: ans
            try:
                if os.path.exists(f"{w.dir}/titles.json"): os.remove(f"{w.dir}/titles.json")
                kit.stage_title(w, [c])
            finally:
                kit.ollama = orig
            t = read_json(f"{w.dir}/titles.json")[self.URN]
            self.assertEqual(t["author_en"], "", ans)
            self.assertIn(t["title_en"], ("", "Periplus"), ans)
        self.assertEqual(kit.parse_names(w, '{"author": " Marcian  of Heraclea ", "title": "Periplus"}'), ("Marcian of Heraclea", "Periplus"))


class TestGlossaryDecisions(unittest.TestCase):
    def test_vote_drop_and_formula_modes(self):
        units = [{"id": "U000", "source": "t", "title": None,
                  "blocks": [["p", "نص " * 240] for _ in range(10)]}]     # 10 chunks
        w = kit.Work(make_work(units=units))
        kit.build_chunks(w)
        b = G.Builder(w, ollama=None, unload=None)
        sel = [{"key": ["عصبية"], "term": "العصبية", "type": "concept", "df": 1, "freq": 9, "models": 3},
               {"key": ["كثير"], "term": "كثير", "type": "name", "df": 1, "freq": 9, "models": 2},
               {"key": ["اللهم"], "term": "اللهم", "type": "formula", "df": 1, "freq": 9, "models": 2},
               {"key": ["صلي", "له", "عليه", "سلم"], "term": "صلى الله عليه وسلم", "type": "formula", "df": 1, "freq": 9, "models": 3}]
        v = lambda r, term=True: {"rendering": r, "ambiguous": False, "is_term": term}
        b.state = {"selected": sel, "votes": {
            "a": {"0": v("group solidarity (ʿaṣabiyya)"), "1": v("many", False), "2": v("O God"), "3": v("God bless him and grant him peace")},
            "b": {"0": v("Group solidarity"), "1": v("Kathīr"), "2": v("O God"), "3": v("God bless him and grant him peace")},
            "c": {"0": v("tribal spirit"), "1": v("much", False), "2": v("O God"), "3": v("peace be upon him")}}}
        b.save = lambda: None
        b.decide(); b.write()
        rows = {r.split("\t")[0]: r.split("\t") for r in read_text(f"{w.dir}/glossary.tsv").splitlines()[2:]}
        self.assertEqual(rows["العصبية"][2], "group solidarity (ʿaṣabiyya)")      # 2/3 vote wins
        self.assertEqual(rows["العصبية"][4], "hard")
        self.assertNotIn("كثير", rows)                                           # judged an ordinary word
        self.assertEqual(rows["اللهم"][4], "soft")                               # one-word "formula"
        self.assertEqual(rows["صلى الله عليه وسلم"][4], "count")                 # multi-word formula


class TestGlossaryCriticAndCollisions(unittest.TestCase):
    def test_critic_redo_and_collision(self):
        units = [{"id": "U000", "source": "t", "title": None,
                  "blocks": [["p", ("العمران الحضارة الأمير " + "نص " * 80)] for _ in range(10)]}]
        w = kit.Work(make_work(units=units))
        kit.build_chunks(w)

        def fake(w_, model, system, prompt):
            if "reviewing terminology" in system:         # critic: object to the 'Commander' entry
                return json.dumps([{"id": n, "ok": "Commander" not in line, "better": "emir" if "Commander" in line else "",
                                    "why": "that is amir al-muminin" if "Commander" in line else ""}
                                   for n, line in enumerate([l for l in prompt.split("\n") if "-> rendering" in l], 1)])
            if "deciding one terminology" in system:      # adjudication follows the critics
                return '{"rendering": "emir"}'
            if "same" in system:                          # collision: make them distinct
                return '[{"id": 1, "rendering": "civilization (ʿumrān)"}, {"id": 2, "rendering": "sedentary culture"}]'
            return "[]"
        b = G.Builder(w, ollama=fake, unload=lambda m: None)
        b.save = lambda: None
        b.state = {"selected": [
            {"key": ["عمران"], "term": "العمران", "type": "concept", "df": 1, "freq": 9, "models": 3},
            {"key": ["حضارة"], "term": "الحضارة", "type": "concept", "df": 1, "freq": 9, "models": 3},
            {"key": ["امير"], "term": "الأمير", "type": "office", "df": 1, "freq": 9, "models": 3}],
            "decisions": {"0": {"rendering": "civilization", "how": "vote 2/3"},
                          "1": {"rendering": "civilization", "how": "vote 2/3"},
                          "2": {"rendering": "Commander of the Faithful", "how": "adjudicated"}}}
        b.critic(); b.collisions()
        d = b.state["decisions"]
        self.assertEqual(d["2"]["rendering"], "emir")
        self.assertNotEqual(G.agree_key(d["0"]["rendering"]), G.agree_key(d["1"]["rendering"]))


class TestDualUseAndFeedback(unittest.TestCase):
    def _work(self):
        units = [{"id": "U000", "source": "t", "title": None, "blocks":
                  [["p", "جاء الحسن بن علي إلى المدينة " + "نص " * 60]] * 5 +
                  [["p", "رجعوا عن الحسن إلى القبيح " + "نص " * 60]] * 5}]
        w = kit.Work(make_work(units=units))
        kit.build_chunks(w)
        return w

    def test_dual_use_name_becomes_soft(self):
        w = self._work()
        def fake(w_, model, system, prompt):          # passages mentioning القبيح are the adjective
            out = []
            for block in prompt.split("\n\n"):
                lines = [l for l in block.split("\n") if l.strip()[:2].rstrip(".").isdigit() and "…" in l]
                out.append({"id": len(out) + 1, "uses": ["القبيح" not in l for l in lines]})
            return json.dumps(out)
        b = G.Builder(w, ollama=fake, unload=lambda m: None); b.save = lambda: None
        b.state = {"selected": [{"key": ["حسن"], "term": "الحسن", "type": "name", "df": 1, "freq": 10, "models": 3}],
                   "decisions": {"0": {"rendering": "al-Ḥasan", "how": "vote 3/3"}}}
        b.dual_use(); b.write()
        row = read_text(f"{w.dir}/glossary.tsv").splitlines()[2].split("\t")
        self.assertEqual(row[4], "soft")

    def test_review_feedback_runs_once_after_round_0(self):
        w = self._work()
        write_text(f"{w.dir}/glossary.tsv", "source\tkey\ttarget\taccept\tmode\ttype\n"
                   "المدينة\tمدينة\tart\tart\thard\tconcept\n")
        w.gloss = w._load_glossary()
        line = "- MISTRANSLATION | Arabic: «إلى المدينة» | English: «to the art» | المدينة is the city"
        for c in w.chunks():
            w.wr(c["id"], "final_0.txt", "to the art " * 20)
            w.wr(c["id"], "review_0.json", json.dumps({"issues": [{"agree": 2, "by": ["a", "b"], "lines": [line]}],
                                                       "mech_hard": [], "mech_soft": [], "passed": False}))
        orig = G.Builder.feedback
        calls = []
        G.Builder.feedback = lambda self, hot: calls.append(sorted(hot)) or len(hot)   # stub: no model calls
        try:
            kit.glossary_feedback(w, w.chunks())
            kit.glossary_feedback(w, w.chunks())            # idempotent: the pass runs once per work
        finally:
            G.Builder.feedback = orig
        fb = read_json(f"{w.work}/glossary_feedback.json")
        self.assertEqual(fb["revised"], ["المدينة"])
        self.assertEqual(calls, [["المدينة"]])
        self.assertFalse(os.path.exists(f"{w.work}/glossary_feedback_final.json"))

    def test_feedback_makes_entry_advisory_even_when_rendering_changes(self):
        w = self._work()
        b = G.Builder(w, lambda *a, **k: "", lambda *a, **k: None)
        b.state = {"selected": [{"key": ["مدينة"], "term": "المدينة", "type": "concept", "models": 3, "freq": 10, "df": 10, "score": 1}],
                   "decisions": {"0": {"rendering": "art", "how": "vote 3/3", "ambiguous": False}}}
        b.adjudicate = lambda r, options, notes="": "city"          # the adjudicator changes its mind
        b.write = lambda: None
        n = b.feedback({"المدينة": ["objection one", "objection two"]})
        d = b.state["decisions"]["0"]
        self.assertEqual((n, d["rendering"], d["ambiguous"]), (1, "city", True))
        self.assertEqual(b.state["feedback"]["0"]["mode"], "soft")
        # a second call for the same term is ignored
        self.assertEqual(b.feedback({"المدينة": ["again"]}), 0)

    def test_rendering_validation(self):
        bad = ["emir / prince; render أمير المؤمنين as Commander of the Faithful",
               "discourse / talk for the first occurrence; hadith for the second",
               "the state (depending on context)", "ambiguous", "al-Ḥasan or good", "a b c d e f g h"]
        good = ["Al\u2011Andalus", "civilization (ḥaḍāra)", "the Abbasid state", "Commander of the Faithful", "al-Ḥusayn"]
        bad[4] = "الحسن"                                              # source script in the rendering field
        for r in bad: self.assertFalse(G.real_rendering(r), r)
        for r in good: self.assertTrue(G.real_rendering(r), r)
        self.assertEqual(G.tidy_rendering(" Al\u2011Andalus. "), "Al-Andalus")
        self.assertEqual(G.tidy_rendering("al\u2013Ḥusayn"), "al-Ḥusayn")


class TestConformance(unittest.TestCase):
    def test_conform_applies_only_term_changes(self):
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "اعلم أنّ العصبيّة بها يكون الغلب " + "نص " * 30]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9]},
                               gloss_rows=[["العصبيّة", "عصبية", "group solidarity", "solidarity", "hard", "concept"]]))
        kit.build_chunks(w)
        c = w.chunks()[0]
        old = "Know that it is through social cohesion that superiority comes about, " + "and so on " * 12
        w.wr(c["id"], "final_0.txt", old)
        orig = kit.ollama
        kit.ollama = lambda *a, **k: old.replace("social cohesion", "group solidarity")
        try:
            kit.stage_conform(w, [c])
        finally:
            kit.ollama = orig
        self.assertTrue(json.loads(w.rd(c["id"], "conform.json"))["accepted"])
        self.assertIn("group solidarity", kit.final_text(w, c["id"]))
        # a rewrite that changes much more than the terms is rejected by the guards
        w.wr(c["id"], "final_0.txt", old); os.remove(w.path(c["id"], "conform.json")); os.remove(w.path(c["id"], "conform.txt"))
        kit.ollama = lambda *a, **k: "Group solidarity yields superiority. " * 6
        try:
            kit.stage_conform(w, [c])
        finally:
            kit.ollama = orig
        self.assertFalse(json.loads(w.rd(c["id"], "conform.json"))["accepted"])
        self.assertEqual(kit.final_text(w, c["id"]), old)

    def _repair_case(self, reviews_after, verify="", rounds=1, min_gain=0.05, edits='[{"old": "the non-Arabs animals", "new": "dumb animals"}]'):
        """A chunk whose final text has a 2/3 objection to a mandated rendering."""
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "وليست السلاح دافعة لعدوان الحيوانات العجم " + "نص " * 30]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9], "repair_rounds": rounds,
                                                 "repair_min_gain": min_gain},
                               gloss_rows=[["العجم", "عجم", "the non-Arabs", "non;arabs", "hard", "name"]]))
        kit.build_chunks(w)
        c = w.chunks()[0]
        old = "Weapons do not repel the aggression of the non-Arabs animals, " + "and so on " * 12
        w.wr(c["id"], "final_0.txt", old)
        line = "- MISTRANSLATION | Arabic: «الحيوانات العجم» | English: «non-Arabs animals» | means dumb animals"
        w.wr(c["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c, [line, line, "OK"], old)))
        calls = []
        def fake(w_, model, system, prompt, **k):
            calls.append((system, prompt))
            if system == w.SYS_REPAIR: return edits
            if system == w.SYS_VERIFY: return verify
            return reviews_after.pop(0) if reviews_after else "OK"
        orig = kit.ollama
        kit.ollama = fake
        try:
            kit.repair(w, [c])
        finally:
            kit.ollama = orig
        return w, c, old, calls

    def test_repair_releases_objected_term_and_applies_exact_edit(self):
        w, c, old, calls = self._repair_case(["OK", "OK", "OK"])
        prompt = [p for s, p in calls if s == w.SYS_REPAIR][0]
        self.assertIn('العجم = usually "the non-Arabs"', prompt)           # released, not mandatory
        self.assertNotIn("Mandatory", prompt.split("[Arabic passage]")[0])
        rj = json.loads(w.rd(c["id"], "repair_1.json"))
        self.assertTrue(rj["accepted"]); self.assertEqual(rj["release"], ["العجم"])
        self.assertEqual(rj["review"]["mech_hard"], [])                  # the released term is not enforced
        text, rec, rel, origin = kit.final_state(w, c["id"])
        self.assertIn("dumb animals", text); self.assertEqual(origin, "repair_1")

    def test_repair_rejected_when_cross_review_not_better(self):
        bad = "- MISTRANSLATION | Arabic: «الحيوانات العجم» | English: «dumb animals» | still wrong"
        w, c, old, calls = self._repair_case([bad, bad, "OK"])
        self.assertFalse(json.loads(w.rd(c["id"], "repair_1.json"))["accepted"])
        self.assertEqual(kit.final_text(w, c["id"]), old)

    def _sense_case(self, answers):
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "ولا يحصل له الدفاع عن النفس " + "نص " * 30]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9], "repair_rounds": 1},
                               gloss_rows=[["النفس", "نفس", "the soul", "soul", "hard", "concept"]]))
        kit.build_chunks(w)
        c = w.chunks()[0]
        text = "Nor would he obtain defense for himself, " + "and so on " * 12
        w.wr(c["id"], "final_0.txt", text)
        w.wr(c["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c, ["OK", "OK", "OK"], text)))
        prompts, it = [], iter(answers)
        def fake(w_, model, system, prompt, **k):
            prompts.append(prompt)
            return next(it) if system == w.SYS_SENSE else "[]"
        orig = kit.ollama
        kit.ollama = fake
        try:
            kit.repair(w, [c])
        finally:
            kit.ollama = orig
        return w, c, text, prompts

    def test_sense_check_majority_no_releases_term(self):
        w, c, text, prompts = self._sense_case(["النفس | NO | means himself"] * 2 + ["النفس | YES | soul"])
        self.assertNotIn(text, prompts[0])                               # the vote sees the source only
        self.assertEqual(json.loads(w.rd(c["id"], "sense.json"))["release"], ["النفس"])
        t, rec, rel, _ = kit.final_state(w, c["id"])
        self.assertEqual(rec["mech_hard"], []); self.assertTrue(rec["passed"]); self.assertEqual(rel, ["النفس"])
        self.assertFalse(w.has(c["id"], "repair_1_edits.json"))          # nothing left to repair

    def test_sense_check_majority_yes_keeps_term_mandatory(self):
        w, c, text, prompts = self._sense_case(["- النفس | YES | soul"] * 2 + ["النفس | NO | self"])
        self.assertEqual(json.loads(w.rd(c["id"], "sense.json"))["release"], [])
        self.assertFalse(kit.final_state(w, c["id"])[1]["passed"])
        self.assertTrue(w.has(c["id"], "repair_1_edits.json"))           # sent to repair

    NEW = "- OMISSION | Arabic: «وليست السلاح» | English: «Weapons» | the negation is weakened"          # elsewhere in the passage
    NEW_IN = "- ADDITION | Arabic: «السلاح» | English: «dumb animals» | 'dumb' has no basis"              # inside the edited words

    def test_repair_gate_verifies_new_single_issues(self):
        # the edit fixes the agreed objection but introduces an error inside the edited words that only one
        # reviewer reports; the other two confirm it, so the edit is rejected
        w, c, old, calls = self._repair_case([self.NEW_IN, "OK", "OK"], verify="1 | VALID | yes")
        rj = json.loads(w.rd(c["id"], "repair_1.json"))
        self.assertFalse(rj["accepted"]); self.assertEqual(rj["agreed_after"], 3)
        self.assertEqual((rj["targeted"], rj["resolved"], rj["persisting"], rj["new_in_edit"]), (1, 1, 0, 1))
        self.assertEqual(kit.final_text(w, c["id"]), old)
        # if the others reject it, it is dismissed and the edit is kept
        w, c, old, calls = self._repair_case([self.NEW_IN, "OK", "OK"], verify="1 | INVALID | no")
        self.assertTrue(json.loads(w.rd(c["id"], "repair_1.json"))["accepted"])
        self.assertTrue(kit.final_state(w, c["id"])[1]["passed"])

    def test_new_agreed_issue_elsewhere_does_not_block_an_edit_that_resolves_its_target(self):
        # the edit resolves the objection it was asked about; the reviewers of the edited text raise a confirmed
        # issue about words the edit did not touch: the edit is kept and the new issue stays in the record
        w, c, old, calls = self._repair_case([self.NEW, "OK", "OK"], verify="1 | VALID | yes")
        rj = json.loads(w.rd(c["id"], "repair_1.json"))
        self.assertTrue(rj["accepted"]); self.assertEqual(rj["agreed_after"], 3)
        self.assertEqual((rj["targeted"], rj["resolved"], rj["persisting"], rj["new_in_edit"]), (1, 1, 0, 0))
        text, rec, rel, origin = kit.final_state(w, c["id"])
        self.assertIn("dumb animals", text); self.assertEqual(origin, "repair_1")
        self.assertFalse(rec["passed"]); self.assertEqual([i["agree"] for i in kit.open_issues(rec)], [3])
        # an edit that resolves nothing it was asked about is rejected even when the passage looks cleaner elsewhere
        bad = "- MISTRANSLATION | Arabic: «الحيوانات العجم» | English: «dumb animals» | still wrong"
        w, c, old, calls = self._repair_case([bad, bad, "OK"])
        rj = json.loads(w.rd(c["id"], "repair_1.json"))
        self.assertFalse(rj["accepted"]); self.assertEqual((rj["resolved"], rj["persisting"]), (0, 1))

    def test_unverified_acceptance_is_regated_and_later_rounds_dropped(self):
        w, c, old, calls = self._repair_case([self.NEW_IN, "OK", "OK"], verify="1 | VALID | yes", rounds=2, min_gain=0)
        cid = c["id"]
        # a decision made by a gate that did not verify the edited text, and a round built on it
        rj = json.loads(w.rd(cid, "repair_1.json")); rj.pop("gate"); rj["accepted"] = True
        w.wr(cid, "repair_1.json", json.dumps(rj))
        for f in ("repair_2_edits.json", "repaired_2.txt", "repair_2.json", "review_r2_a.txt"):
            w.wr(cid, f, "{}")
        kit.drop_repair_rounds(w, cid, 3)                               # nothing at round 3: no-op
        self.assertTrue(w.has(cid, "repaired_2.txt"))
        orig = kit.ollama
        kit.ollama = lambda w_, model, system, prompt, **k: ("1 | VALID | yes" if system == w.SYS_VERIFY else
                                                            "[]" if system == w.SYS_REPAIR else "OK")
        try:
            kit.repair(w, [c])
        finally:
            kit.ollama = orig
        self.assertEqual(json.loads(w.rd(cid, "repair_1.json"))["gate"], "verified")
        self.assertFalse(json.loads(w.rd(cid, "repair_1.json"))["accepted"])
        self.assertFalse(w.has(cid, "repaired_2.txt"))                   # round 2 started from the dropped text
        self.assertEqual(json.loads(w.rd(cid, "repair_2.json"))["reason"], "no edits")   # and was retried
        self.assertEqual(kit.final_text(w, cid), old)

    def test_repair_stops_when_a_round_gains_too_little(self):
        bad = "- MISTRANSLATION | Arabic: «الحيوانات العجم» | English: «dumb animals» | still wrong"
        w, c, old, calls = self._repair_case([bad, bad, "OK"], rounds=4)   # round 1 removes nothing
        self.assertFalse(w.has(c["id"], "repair_2_edits.json"))
        # a round that removes the whole agreed burden continues to the next while one is needed
        w, c, old, calls = self._repair_case(["OK", "OK", "OK"], rounds=4)
        self.assertTrue(json.loads(w.rd(c["id"], "repair_1.json"))["accepted"])
        self.assertFalse(w.has(c["id"], "repair_2_edits.json"))           # nothing left to repair

    def test_rejected_repair_is_retried_with_feedback_by_a_reviewer_who_raised_the_issue(self):
        bad = "- MISTRANSLATION | Arabic: «الحيوانات العجم» | English: «dumb animals» | still wrong"
        w, c, old, calls = self._repair_case([bad, bad, "OK"])          # raised by reviewers a and b
        r1 = json.loads(w.rd(c["id"], "repair_1.json"))
        self.assertFalse(r1["accepted"]); self.assertEqual(r1["model"], w.synth)
        w.repair_rounds, w.repair_min_gain = 2, 0
        calls2 = []
        def fake(w_, model, system, prompt, **k):
            calls2.append((model, system, prompt))
            return '[{"old": "the non-Arabs animals", "new": "mute animals"}]' if system == w.SYS_REPAIR else "OK"
        orig = kit.ollama
        kit.ollama = fake
        try:
            kit.repair(w, [c])
        finally:
            kit.ollama = orig
        model, prompt = [(m, p) for m, s, p in calls2 if s == w.SYS_REPAIR][0]
        self.assertIn("previous correction was rejected", prompt)
        self.assertIn("«dumb animals» | still wrong", prompt)
        # the retry is written by a raiser other than the last writer: b (a's model is the synthesis model)
        self.assertEqual(model, w.reviewers["b"]); self.assertNotEqual(model, w.synth)
        r2 = json.loads(w.rd(c["id"], "repair_2.json"))
        self.assertTrue(r2["accepted"]); self.assertEqual(r2["model"], w.reviewers["b"])
        self.assertIn("mute animals", kit.final_text(w, c["id"]))

    def test_a_chunk_without_edits_is_asked_once_more_by_another_model(self):
        w, c, old, calls = self._repair_case([], rounds=3, min_gain=0, edits="[]")
        r1, r2 = (json.loads(w.rd(c["id"], f"repair_{r}.json")) for r in (1, 2))
        self.assertEqual((r1["reason"], r1["model"]), ("no edits", w.synth))
        self.assertEqual(r2["reason"], "no edits"); self.assertNotEqual(r2["model"], w.synth)
        self.assertFalse(w.has(c["id"], "repair_3_edits.json"))          # two models found nothing: not retried

    def test_a_mandated_rendering_an_edit_removes_goes_to_the_sense_vote(self):
        # the objection is about another phrase; the edit also drops the mandated name rendering
        def run(sense_answers):
            units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "وليست السلاح دافعة لعدوان الحيوانات العجم " + "نص " * 30]]}]
            w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9], "repair_rounds": 1},
                                   gloss_rows=[["العجم", "عجم", "the non-Arabs", "non;arabs", "hard", "name"]]))
            kit.build_chunks(w)
            c = w.chunks()[0]
            old = "Weapons do not repel the aggression of the non-Arabs animals, " + "and so on " * 12
            w.wr(c["id"], "final_0.txt", old)
            line = "- MISTRANSLATION | Arabic: «دافعة لعدوان» | English: «repel the aggression» | means ward off the attack"
            w.wr(c["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c, [line, line, "OK"], old)))
            answers = list(sense_answers); prompts = []
            def fake(w_, model, system, prompt, **k):
                if system == w.SYS_REPAIR: return '[{"old": "repel the aggression of the non-Arabs animals", "new": "ward off the attack of dumb animals"}]'
                if system == w.SYS_SENSE: prompts.append(prompt); return answers.pop(0)
                return "OK"
            orig = kit.ollama; kit.ollama = fake
            try: kit.repair(w, [c])
            finally: kit.ollama = orig
            return w, c, old, prompts
        w, c, old, prompts = run(["العجم | NO | means dumb animals here"] * 2 + ["العجم | YES | the non-Arabs"])
        self.assertEqual(len(prompts), 3); self.assertNotIn("dumb animals", prompts[0])   # the vote sees the source only
        self.assertTrue(all(w.has(c["id"], f"sense_r1_{k}.txt") for k in w.reviewers))
        self.assertEqual(json.loads(w.rd(c["id"], "sense.json"))["release"], ["العجم"])
        rj = json.loads(w.rd(c["id"], "repair_1.json"))
        self.assertTrue(rj["accepted"]); self.assertEqual(rj["release"], ["العجم"]); self.assertEqual(rj["review"]["mech_hard"], [])
        text, rec, rel, origin = kit.final_state(w, c["id"])
        self.assertIn("dumb animals", text); self.assertTrue(rec["passed"])
        # a majority YES keeps the term mandatory, so the edit adds a hard failure and is rejected
        w, c, old, prompts = run(["العجم | YES | the non-Arabs"] * 2 + ["العجم | NO | dumb"])
        self.assertEqual(json.loads(w.rd(c["id"], "sense.json"))["release"], [])
        self.assertFalse(json.loads(w.rd(c["id"], "repair_1.json"))["accepted"])
        self.assertEqual(kit.final_text(w, c["id"]), old)

    def test_verify_dismisses_or_confirms_single_reviewer_issues(self):
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "قال الشيخ وغلطه الطغرائي في ذلك " + "نص " * 30]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9]}))
        kit.build_chunks(w)
        c = w.chunks()[0]
        text = "The shaykh said, and al-Ṭughrāʾī corrected him in that, " + "and so on " * 12
        w.wr(c["id"], "final_0.txt", text)
        l1 = "- MISTRANSLATION | Arabic: «وغلطه الطغرائي» | English: «corrected him» | means he erred"
        l2 = "- OMISSION | Arabic: «قال الشيخ» | English: «» | missing"
        w.wr(c["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c, [l1, l2, "OK"], text)))
        def fake(w_, model, system, prompt, **k):
            self.assertEqual(system, w.SYS_VERIFY)
            if model == w.reviewers["a"]: return "2 | INVALID | present"            # a sees only b's issue (no. 2)
            if model == w.reviewers["b"]: return "1 | VALID | erred, not corrected"  # b checks a's issue
            return "1 | VALID | yes\n2 | INVALID | present"                          # c checks both
        orig = kit.ollama
        kit.ollama = fake
        try:
            kit.stage_verify(w, [c])
        finally:
            kit.ollama = orig
        rec = kit.final_state(w, c["id"])[1]
        conf = [i for i in rec["issues"] if "وغلطه" in i["lines"][0]][0]
        gone = [i for i in rec["issues"] if "قال الشيخ" in i["lines"][0]][0]
        self.assertEqual(conf["agree"], 3); self.assertFalse(conf["dismissed"])
        self.assertTrue(gone["dismissed"]); self.assertEqual(len(kit.open_issues(rec)), 1)
        self.assertFalse(rec["passed"])
        # once only dismissed issues remain, the chunk passes
        w.wr(c["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c, ["OK", l2, "OK"], text)))
        for f in ("verify_round_0.json", "verify_round_0_a.txt", "verify_round_0_b.txt", "verify_round_0_c.txt"):
            os.remove(w.path(c["id"], f))
        kit.ollama = lambda w_, model, system, prompt, **k: "1. INVALID | present"
        try:
            kit.stage_verify(w, [c])
        finally:
            kit.ollama = orig
        self.assertTrue(kit.final_state(w, c["id"])[1]["passed"])

    def test_eval_cache_invalidated_when_final_text_changes(self):
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "نص " * 40]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9]}))
        kit.build_chunks(w)
        c = w.chunks()[0]
        for k in w.drafters: w.wr(c["id"], f"draft_{k}.txt", f"draft {k} text")
        w.wr(c["id"], "final_0.txt", "draft a text")                    # identical to draft a
        n = []
        orig = kit.ollama
        kit.ollama = lambda *a, **k: (n.append(1), "A")[1]
        try:
            kit.evaluate(w, [c]); first = len(n)
            kit.evaluate(w, [c]); self.assertEqual(len(n), first)        # cached
            w.wr(c["id"], "final_0.txt", "a changed final text")
            kit.evaluate(w, [c]); self.assertGreater(len(n), first)      # re-judged
        finally:
            kit.ollama = orig
        # identical texts were scored as a tie without asking the judges (2 rivals × 3 judges × 2 orders)
        self.assertEqual(first, 2 * 3 * 2)



class TestNameSpelling(unittest.TestCase):
    TEXT = ("Abū Bakr met Abu Bakr and Abu Bakr again. Then Muhammad and Muḥammad spoke, and Muhammad's book was read; "
            "Hind went to Hind. al-Rashid and al-Rashīd ruled; the Arabs and the Arabs' land; God and God's word.")

    def test_variant_groups(self):
        groups = {tuple(sorted(x for x, _ in g)) for g in kit.spelling_variants(self.TEXT)}
        self.assertEqual(groups, {("Abu", "Abū"), ("Muhammad", "Muḥammad"), ("Rashid", "Rashīd")})   # no possessives, article kept apart

    def _case(self, answers, gloss_rows=None):
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "نص " * 60]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.01, 99]}, gloss_rows=gloss_rows))
        kit.build_chunks(w)
        c = w.chunks()[0]
        w.wr(c["id"], "final_0.txt", self.TEXT)
        w.wr(c["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c, ["OK"] * 3, self.TEXT)))
        calls = []
        def fake(w_, model, system, prompt, **k):
            calls.append((model, prompt)); return answers(model, prompt)
        orig = kit.ollama; kit.ollama = fake
        try: kit.stage_names(w, [c])
        finally: kit.ollama = orig
        return w, c, calls

    @staticmethod
    def groups_in(prompt):
        return re.findall(r"^(\d+)\. (.*)$", prompt, re.M)

    def test_glossary_vote_and_different_names(self):
        def answers(model, prompt):
            out = []
            for n, body in self.groups_in(prompt):
                if "Muḥammad" in body: out.append({"group": int(n), "same": True, "spelling": "Muḥammad"})
                elif "Rashīd" in body: out.append({"group": int(n), "same": model != "granite4.1:30b", "spelling": "Rashīd"})
            return json.dumps(out)
        w, c, calls = self._case(answers, gloss_rows=[["أبو بكر", "ابو بكر", "Abū Bakr", "abu;bakr", "hard", "name"]])
        self.assertFalse(any('"Abu"' in body for _, p in calls for _, body in self.groups_in(p)))   # glossary decides, no vote
        text = kit.final_text(w, c["id"])
        self.assertIn("Abū Bakr met Abū Bakr and Abū Bakr again", text)
        self.assertIn("Muḥammad and Muḥammad spoke, and Muḥammad's book", text)              # possessive kept
        nj = read_json(f"{w.work}/names.json")
        how = {tuple(sorted(d["variants"])): d["how"] for d in nj["groups"]}
        self.assertEqual(how[("Abu", "Abū")], "glossary")
        self.assertEqual(how[("Muhammad", "Muḥammad")], "vote 3/3")
        self.assertEqual(how[("Rashid", "Rashīd")], "vote 2/3")                                # majority SAME (2 of 3) wins
        self.assertIn("al-Rashīd and al-Rashīd", text)
        kit.assemble(w, [c])
        self.assertIn("Abū Bakr met Abū Bakr", read_text(f"{w.out}/translation.md"))
        self.assertIn("Name spelling — variant groups: 3 · unified: 3", read_text(f"{w.out}/QUALITY_REPORT.md"))

    def test_majority_different_and_adjudication_guard(self):
        def answers(model, prompt):
            if "Spellings proposed by independent translators" in prompt:                   # adjudication
                return '{"spelling": "Rasheed"}' if "Rash" in prompt else '{"spelling": "Muḥammad"}'
            out = []
            for n, body in self.groups_in(prompt):
                if "Abū" in body: out.append({"group": int(n), "same": model == "gemma4:31b", "spelling": "Abū"})
                elif "Muḥammad" in body:                                                     # 3 different proposals
                    sp = {"gemma4:31b": "Muḥammad", "muse-glimmer:latest": "Muhammad", "granite4.1:30b": "Mohammed"}[model]
                    out.append({"group": int(n), "same": True, "spelling": sp})
                elif "Rashīd" in body:
                    sp = {"gemma4:31b": "Rashīd", "muse-glimmer:latest": "Rashid", "granite4.1:30b": "al-Rashīd"}[model]
                    out.append({"group": int(n), "same": True, "spelling": sp})
            return json.dumps(out)
        w, c, calls = self._case(answers)
        text = kit.final_text(w, c["id"])
        nj = read_json(f"{w.work}/names.json")
        how = {tuple(sorted(d["variants"])): d for d in nj["groups"]}
        self.assertEqual(how[("Abu", "Abū")]["how"], "not the same name")                  # only 1 of 3 said SAME
        self.assertIn("Abu Bakr again", text)
        self.assertEqual(how[("Rashid", "Rashīd")]["how"], "vote 2/3")                      # "al-Rashīd" counts as Rashīd
        self.assertIn("al-Rashīd and al-Rashīd", text)
        d = how[("Muhammad", "Muḥammad")]
        self.assertEqual(d["how"], "adjudicated"); self.assertEqual(d["spelling"], "Muḥammad")   # Mohammed (other letters) never valid
        self.assertNotIn("Mohammed", text); self.assertNotIn("Rasheed", text)


class TestRetest(unittest.TestCase):
    def test_a_second_review_is_matched_by_place_against_the_first(self):
        """Chunk 1: the first review's agreed issue is raised again at the same place (matched); chunk 2: the
        first had none, the second raises a new agreed one; the all-reviewer rates come out per 1,000 words."""
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "وليست السلاح دافعة لعدوان الحيوانات العجم " + "نص " * 30]]},
                 {"id": "U001", "source": "t", "title": None, "blocks": [["p", "كلام كثير عن الملك " + "كلمة " * 30]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9]})); kit.build_chunks(w); a, b = w.chunks()
        ta = "Weapons do not repel the aggression of the dumb animals, " + "and so on " * 12
        tb = "Much talk about the king, " + "and more words " * 10
        same = "- MISTRANSLATION | Arabic: «الحيوانات العجم» | English: «dumb animals» | means mute animals"
        new = "- OMISSION | Arabic: «عن الملك» | English: «about the king» | the king's title is dropped"
        w.wr(a["id"], "final_0.txt", ta); w.wr(a["id"], "review_0.json", json.dumps(kit.merge_review_files(w, a, [same, same, same], ta)))
        w.wr(b["id"], "final_0.txt", tb); w.wr(b["id"], "review_0.json", json.dumps(kit.merge_review_files(w, b, ["OK", "OK", "OK"], tb)))
        answers = {a["id"]: [same, same, "OK"], b["id"]: [new, "OK", "OK"]}; calls = []   # b: one reviewer's issue, verified by the other two
        def fake(w_, model, system, prompt, **k):
            cid = next(c["id"] for c in (a, b) if c["text"] in prompt)
            if "[Objections]" in prompt: calls.append("verify"); return "1. VALID"
            calls.append(cid); return answers[cid].pop(0)
        orig = kit.ollama; kit.ollama = fake
        try: res = kit.retest(w, [a, b])
        finally: kit.ollama = orig
        self.assertEqual(len(calls), 8); self.assertEqual(calls.count("verify"), 2)   # 3 reviewers x 2 chunks, once each, then b's single issue put to the other two
        self.assertTrue(w.has(b["id"], "verify_retest.json"))
        self.assertEqual((res["agreed"]["first"], res["agreed"]["second"], res["agreed"]["matched"]), (1, 2, 1))
        self.assertEqual((res["all_reviewers"]["first"], res["all_reviewers"]["second"], res["all_reviewers"]["matched"]), (1, 1, 0))   # b's confirmed single counts as all-reviewer
        self.assertEqual(res["source_words"], a["words"] + b["words"]); self.assertEqual(res["passed"], {"first": 1, "second": 0})
        self.assertTrue(res["final_sha"]); self.assertEqual(res["final_sha"], kit.final_sha(w, [a, b]))   # the exporter uses the reading only while this is the book's digest
        w.wr(a["id"], "final_0.txt", ta + " Changed."); self.assertNotEqual(kit.final_sha(w, [a, b]), res["final_sha"]); w.wr(a["id"], "final_0.txt", ta)
        self.assertTrue(os.path.exists(f"{w.out}/RETEST.md")); self.assertIn("Jaccard 0.5", read_text(f"{w.out}/RETEST.md"))
        kit.ollama = lambda *x, **k: (_ for _ in ()).throw(AssertionError("no second call: cached by the text's hash"))
        try: kit.retest(w, [a, b])
        finally: kit.ollama = orig

class TestBareHeading(unittest.TestCase):
    def test_a_heading_line_without_text_is_a_hard_failure_and_a_titled_one_is_not(self):
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["h", "فصل"], ["p", "نص " * 30]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9]})); kit.build_chunks(w); c = w.chunks()[0]
        good = "## Chapter\n\n" + "and so on " * 15
        self.assertFalse([h for h in kit.mechanical(w, c["text"], good, c["n_head"])[0] if "without text" in h])
        for bad in ("## Chapter\n\n" + "and so on " * 15 + "\n\n##", "##\n\n## Chapter\n\n" + "and so on " * 15, "## Chapter\n\n" + "and so on " * 15 + "\n###  \n"):
            self.assertTrue([h for h in kit.mechanical(w, c["text"], bad, c["n_head"])[0] if "without text" in h], bad[-12:])

class TestRetire(unittest.TestCase):
    def test_retire_draft_removes_only_the_chunks_the_current_checks_reject(self):
        """A stricter check applies to finished work by retiring what fails it: that chunk is translated again
        from the start, the chunk that passes keeps its files."""
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "نص " * 30]]},
                 {"id": "U001", "source": "t", "title": None, "blocks": [["p", "كلام " * 30]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9]})); kit.build_chunks(w); a, b = w.chunks()
        w.wr(a["id"], "final_0.txt", "and so on " * 15 + "\n\n##"); w.wr(b["id"], "final_0.txt", "words and more " * 10)
        n = kit.retire_stage(w, "draft")
        self.assertGreaterEqual(n, 1); self.assertFalse(os.path.isdir(f"{w.work}/{a['id']}")); self.assertTrue(w.has(b["id"], "final_0.txt"))
        self.assertIn("fails a hard check", read_text(f"{w.dir}/run.log"))

    def test_retire_repair_drops_the_rounds_and_reports_and_a_rerun_redoes_them(self):
        """A finished work set back to before repair keeps the stages before it (the final text, its review,
        the first sense check's result) and loses the rounds, the reports and the export copies; a rerun
        writes the rounds again, so a fixed repair stage can be applied to a finished work without editing it."""
        tr = TestConformance(); w, c, old, calls = tr._repair_case(["OK", "OK", "OK"])
        self.assertTrue(w.has(c["id"], "repair_1.json") and w.has(c["id"], "repaired_1.txt"))
        w.wr(c["id"], "sense.json", json.dumps({"checked": ["x"], "votes": {}, "release": ["x"]}))   # a passage judgement: stays
        kit.assemble(w, [c]); self.assertTrue(os.path.exists(f"{w.dir}/out/QUALITY_REPORT.md"))
        os.makedirs(f"{w.dir}/export"); write_text(f"{w.dir}/export/x.xml", "<x/>"); write_text(f"{w.dir}/STATUS.txt", "done")
        n = kit.retire_stage(w, "repair")
        left = sorted(os.listdir(f"{w.work}/{c['id']}"))
        self.assertGreaterEqual(n, 2); self.assertFalse([f for f in left if kit.REPAIR_FILE.match(f)])
        self.assertIn("final_0.txt", left); self.assertIn("review_0.json", left); self.assertIn("sense.json", left)
        self.assertEqual(kit.final_state(w, c["id"])[3], "round_0")                   # the text before repair is final again
        for f in ("out", "export", "STATUS.txt"): self.assertFalse(os.path.exists(f"{w.dir}/{f}"))
        self.assertIn("retire repair", read_text(f"{w.dir}/run.log"))
        with self.assertRaises(SystemExit): kit.retire_stage(w, "drafts")
        orig = kit.ollama; kit.ollama = lambda w_, m, system, prompt, **k: '[{"old": "the non-Arabs animals", "new": "dumb animals"}]' if system == w.SYS_REPAIR else "OK"
        try: kit.repair(w, [c])
        finally: kit.ollama = orig
        self.assertTrue(json.loads(w.rd(c["id"], "repair_1.json"))["accepted"])      # the rounds are made again by the current code
        self.assertEqual(kit.final_state(w, c["id"])[3], "repair_1")

class TestRepairChecksOnly(unittest.TestCase):
    def test_no_edits_chunk_is_retried_on_failing_checks_alone(self):
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "نص " * 40]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [1.0, 9], "repair_rounds": 3}))
        kit.build_chunks(w)
        c = w.chunks()[0]
        short = "Only twenty words here " * 5                      # 20 words for 40: fails the length check
        w.wr(c["id"], "final_0.txt", short)
        w.wr(c["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c, ["OK"] * 3, short)))
        prompts = []
        def fake(w_, model, system, prompt, **k):
            if system == w.SYS_REPAIR:
                prompts.append(prompt)
                return "[]" if len(prompts) == 1 else json.dumps([{"old": "Only twenty words here " * 5,
                                                                   "new": "Now there are many more words in this text " * 5}])
            return "OK"
        orig = kit.ollama; kit.ollama = fake
        try: kit.repair(w, [c])
        finally: kit.ollama = orig
        self.assertEqual(len(prompts), 2)                           # no edits, then asked again about the check alone
        self.assertNotIn("A previous correction proposed no edit", prompts[0])
        self.assertIn("A previous correction proposed no edit", prompts[1])
        self.assertIn("[automatic check]", prompts[1])
        e1, r1 = (json.loads(w.rd(c["id"], f"repair_1{x}.json")) for x in ("_edits", ""))
        self.assertTrue(e1["checks_only"]); self.assertTrue(r1["accepted"])
        self.assertTrue(kit.final_state(w, c["id"])[1]["passed"])
        self.assertFalse(w.has(c["id"], "repair_2_edits.json"))     # nothing left to repair


class TestUncertaintyNotes(unittest.TestCase):
    def test_note_follows_doubtful_passages_only(self):
        units = [{"id": "U000", "source": "t", "title": None, "blocks": [["p", "نص " * 40]]},
                 {"id": "U001", "source": "t", "title": None, "blocks": [["p", "كلام " * 40]]}]
        w = kit.Work(make_work(units=units, cfg={"length_ratio": [0.1, 9]}))
        kit.build_chunks(w)
        c1, c2 = w.chunks()
        good, bad = "Fine text " * 20, "Doubtful text " * 20
        w.wr(c1["id"], "final_0.txt", good); w.wr(c2["id"], "final_0.txt", bad)
        w.wr(c1["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c1, ["OK"] * 3, good)))
        line = "- MISTRANSLATION | Arabic: «كلام كلام» | English: «Doubtful text» | means speech"
        single = "- OMISSION | Arabic: «آخر» | English: «text» | one reviewer only"
        w.wr(c2["id"], "review_0.json", json.dumps(kit.merge_review_files(w, c2, [line, line, single], bad)))
        kit.assemble(w, [c1, c2])
        book = read_text(f"{w.out}/translation.md")
        self.assertEqual(book.count("> *Uncertain passage"), 1)
        self.assertIn("possible mistranslation at «Doubtful text» (flagged by 2 of 3 reviewers)", book)
        self.assertNotIn("one reviewer only", book)                 # 1/3 issues do not mark the book
        self.assertLess(book.index("Doubtful text"), book.index("> *Uncertain passage"))
        self.assertIn("marked uncertain in the book: 1", read_text(f"{w.out}/QUALITY_REPORT.md"))
        self.assertIn("Open issues by reviewer agreement: 3/3: 0, 2/3: 1, 1/3: ", read_text(f"{w.out}/QUALITY_REPORT.md"))   # zeros written, never left out


class TestSampleAndCache(unittest.TestCase):
    def test_a_short_work_is_sampled_whole_with_no_chunk_twice(self):
        w = kit.Work(make_work())
        for n, want in ((16, 16), (6, 6), (2, 2), (1, 1), (40, 32)):            # 8 blocks of 4: at most the work, each chunk once
            write_json(f"{w.dir}/chunks.json", [{"id": f"U000.{i:03d}"} for i in range(n)])
            ids = [c["id"] for c in w.chunks(sample=8)]
            self.assertEqual(len(ids), want); self.assertEqual(ids, sorted(set(ids)))
        self.assertEqual([c["id"] for c in w.chunks(sample=2)][:4], ["U000.000", "U000.001", "U000.002", "U000.003"])

    def test_parallel_writers_of_one_record_never_collide(self):
        w = kit.Work(make_work())
        import concurrent.futures as cf
        with cf.ThreadPoolExecutor(8) as ex:
            list(ex.map(lambda i: w.wr("U000.000", "judge_a_b.json", json.dumps({"i": i})), range(400)))
        self.assertIn(json.loads(w.rd("U000.000", "judge_a_b.json"))["i"], range(400))
        self.assertEqual([f for f in os.listdir(f"{w.work}/U000.000") if f.endswith(".tmp")], [])


if __name__ == "__main__":
    unittest.main()

class TestCallLedger(unittest.TestCase):
    def test_record_and_summary(self):
        w = kit.Work(make_work())
        w.stage = "draft_a"
        kit.record_call(w, "m1", {"prompt_eval_count": 100, "eval_count": 50, "eval_duration": 1e9, "total_duration": 2e9, "done_reason": "stop"})
        kit.record_call(w, "m1", {"prompt_eval_count": 100, "eval_count": 150, "eval_duration": 3e9, "total_duration": 4e9, "done_reason": "length"})
        w.stage = "review_0_b"
        kit.record_call(w, "m2", {"prompt_eval_count": 10, "eval_count": 10, "eval_duration": 0.5e9, "total_duration": 1e9, "done_reason": "stop"})
        rows = kit.call_summary(w)
        self.assertEqual([(r["stage"], r["model"], r["calls"]) for r in rows], [("draft_a", "m1", 2), ("review_0_b", "m2", 1)])
        self.assertEqual((rows[0]["gen_tokens"], rows[0]["stop_length"]), (200, 1))
        self.assertAlmostEqual(rows[0]["tok_s"], 50.0)
        self.assertAlmostEqual(rows[0]["gpu_h"], 6 / 3600)


class TestReviewBatch(unittest.TestCase):
    def _work(self, batch):
        units = [{"id": "U000", "source": "t", "title": None,
                  "blocks": [["p", "اعلم أنّ العصبيّة بها يكون الغلب " + f"نص{i} " * 180] for i in range(4)]}]
        w = kit.Work(make_work(units=units, cfg={"review_batch": batch}))
        kit.build_chunks(w)
        for c in w.chunks(): w.wr(c["id"], "final_0.txt", "Know that it is through group solidarity that superiority comes. " + "text " * 30)
        return w

    def test_batched_review_writes_one_file_per_passage(self):
        w = self._work({"b": 2})
        calls = []
        def fake(w_, model, system, prompt):
            calls.append((model, prompt))
            if model == w.reviewers["b"]:
                return "## PASSAGE 1\nOK\n## PASSAGE 2\n- OMISSION | Arabic: «الغلب» | English: «superiority» | missing word"
            return "OK"
        orig = kit.ollama; kit.ollama = fake
        try:
            kit.stage_review(w, w.chunks(), 0)
        finally:
            kit.ollama = orig
        chunks = w.chunks(); n = len(chunks)
        self.assertGreaterEqual(n, 2)
        self.assertEqual(sum(1 for m, _ in calls if m == w.reviewers["b"]), (n + 1) // 2)   # 2 per call
        self.assertEqual(sum(1 for m, _ in calls if m == w.reviewers["a"]), n)              # unbatched reviewer
        self.assertEqual(w.rd(chunks[0]["id"], "review_0_b.txt"), "OK")
        self.assertIn("OMISSION", w.rd(chunks[1]["id"], "review_0_b.txt"))
        for c in chunks: self.assertTrue(w.has(c["id"], "review_0.json"))
        self.assertIn("PASSAGE 2", [p for m, p in calls if m == w.reviewers["b"]][0])

    def test_missing_section_falls_back_to_single_review(self):
        w = self._work({"b": 2})
        seen = []
        def fake(w_, model, system, prompt):
            seen.append(prompt)
            if "PASSAGE 2" in prompt and "independent passages" in prompt: return "## PASSAGE 1\nOK"     # section 2 missing, twice
            return "- ADDITION | Arabic: «x» | English: «y» | single"
        orig = kit.ollama; kit.ollama = fake
        try:
            outs = kit.ask_review_batch(w, w.reviewers["b"], [("s1", "t1"), ("s2", "t2")])
        finally:
            kit.ollama = orig
        self.assertEqual(outs[0], "OK")
        self.assertIn("ADDITION", outs[1])
        self.assertEqual(len(seen), 3)                                                   # 2 batch attempts + 1 single


class TestOptionsByModel(unittest.TestCase):
    def test_small_window_used_only_when_prompt_fits(self):
        w = kit.Work(make_work(cfg={"options_by_model": {"granite4.1:30b": {"num_ctx": 8192}}}))
        short = kit.call_options(w, "granite4.1:30b", "sys", "x" * 1000)
        self.assertEqual(short["num_ctx"], 8192)
        self.assertEqual(short["num_predict"], w.cfg["ollama_options"]["num_predict"])      # other options kept
        # 8192*0.8 = 6553 tokens; num_predict 4096 counts, so a prompt estimated above ~2457 tokens falls back
        big = kit.call_options(w, "granite4.1:30b", "sys", "x" * int(2600 * kit.CTX_CHARS_PER_TOKEN))
        self.assertEqual(big["num_ctx"], w.cfg["ollama_options"]["num_ctx"])
        other = kit.call_options(w, "gemma4:31b", "sys", "x" * 1000)
        self.assertEqual(other, w.cfg["ollama_options"])                                    # untouched models unchanged

    def test_ledger_records_window_and_warns_near_limit(self):
        w = kit.Work(make_work()); w.stage = "t"
        kit.record_call(w, "m", {"prompt_eval_count": 7000, "eval_count": 500, "eval_duration": 1e9, "total_duration": 1e9, "done_reason": "stop"}, 8192)
        rows = kit.call_summary(w)
        self.assertEqual(rows[0]["calls"], 1)
        self.assertIn("WARNING", read_text(f"{w.dir}/run.log"))


class TestRegisterPlaceholders(unittest.TestCase):
    def test_register_fills_source_and_target_names(self):
        """The queue's verse/drama registers name both languages; the kit fills {SRC} and {TGT}."""
        import kit
        d = make_work({"register": "One {TGT} line for each {SRC} line.", "target_lang_name": "English"})
        w = kit.Work(d)
        self.assertIn("One English line for each Arabic line.", w.SYS_DRAFT)
