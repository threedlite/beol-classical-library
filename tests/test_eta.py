"""Offline tests for the run ETA (METHOD 14): the stage plan, resizing as stages start, measured paces."""
import os, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import kit
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_offline import make_work

GRC = {"source_lang": "grc", "source_lang_name": "Greek", "title": "Meditations", "author": "Marcus Aurelius"}
CHUNKS = [{"id": f"U{i:03d}", "text": "x", "words": 10, "n_head": 0} for i in range(20)]

class TestEta(unittest.TestCase):
    def test_high_plan_covers_every_stage(self):
        w = kit.Work(make_work(GRC)); os.makedirs(w.work, exist_ok=True)
        names = [s["name"] for s in kit.eta_plan(w, CHUNKS, {"run", "polish", "repair", "names"})]
        for n in ("glossary_a", "draft_a", "draft_b", "draft_c", "synth", "review_0_b", "revise_1", "review_1_a", "revise_2",
                  "fluency_list", "fluency_fix", "review_p_c", "verify_a", "repair_1", "review_r1_b", "repair_8"):
            self.assertIn(n, names)
        self.assertEqual(names.index("repair_1") < names.index("review_r1_a") < names.index("repair_2"), True)
        self.assertEqual(sum(n == "verify_b" for n in names), 9)         # before repair and after each of 8 rounds

    def test_low_and_medium_plans(self):
        w = kit.Work(make_work({**GRC, "effort": "low"})); os.makedirs(w.work, exist_ok=True)
        names = [s["name"] for s in kit.eta_plan(w, CHUNKS, {"run", "polish", "repair", "names"})]
        self.assertEqual(names, ["draft_a", "synth"])                     # no glossary, reviews, polish or repair
        w = kit.Work(make_work({**GRC, "effort": "medium"})); os.makedirs(w.work, exist_ok=True)
        names = [s["name"] for s in kit.eta_plan(w, CHUNKS, {"run", "polish", "repair", "names"})]
        self.assertIn("review_1_c", names); self.assertNotIn("revise_2", names)
        self.assertNotIn("fluency_fix", names); self.assertNotIn("repair_1", names)

    def test_resume_plans_only_what_is_left(self):
        w = kit.Work(make_work(GRC)); os.makedirs(w.work, exist_ok=True)
        for c in CHUNKS[:15]: w.wr(c["id"], "draft_a.txt", "done")
        plan = {s["name"]: s for s in kit.eta_plan(w, CHUNKS, {"run"})}
        self.assertEqual(plan["draft_a"]["n"], 5); self.assertEqual(plan["draft_b"]["n"], 20)
        self.assertAlmostEqual(plan["revise_1"]["n"], 20 * kit.ROUND_FRACTION[1])

    def test_the_independent_reading_is_planned_and_sized_by_what_is_left(self):
        w = kit.Work(make_work(GRC)); os.makedirs(w.work, exist_ok=True)
        for c in CHUNKS[:5]: w.wr(c["id"], "retest_a.txt", "OK")
        plan = {s["name"]: s for s in kit.eta_plan(w, CHUNKS, {"retest"})}
        self.assertEqual(sorted(plan), ["retest_a", "retest_b", "retest_c", "verify_a", "verify_b", "verify_c"])
        self.assertEqual((plan["retest_a"]["n"], plan["retest_b"]["n"]), (15, 20)); self.assertAlmostEqual(plan["verify_a"]["n"], 20 * kit.RETEST_VERIFY_FRACTION)
        self.assertEqual(kit.eta_plan(kit.Work(make_work({**GRC, "effort": "low"})), CHUNKS, {"retest"}), [])   # nobody to read at effort low

    def test_eval_plan_and_paces(self):
        w = kit.Work(make_work(GRC, root=tempfile.mkdtemp())); os.makedirs(w.work, exist_ok=True)   # no finished run beside it
        eta = kit.RunEta(w, CHUNKS, {"eval"})
        self.assertEqual(len(eta.steps), 9)                               # 3 rivals x 3 judges
        eta2 = kit.RunEta(w, CHUNKS, {"eval"}, against="/elsewhere")
        self.assertEqual([s["name"] for s in eta2.steps][:3], ["eval_other_a", "eval_other_b", "eval_other_c"])
        self.assertEqual(eta.rate("gemma4:31b", "judge"), kit.PACE["gemma4"]["judge"])
        self.assertEqual(eta.rate("nobody:1b", "gen"), kit.PACE["*"]["gen"])
        self.assertAlmostEqual(eta.remaining(), 20 * 3 * (3.5 + 18.0 + 1.0) + 9 * kit.PACE_GAP)   # a planning gap before each stage

    def test_history_seeds_the_planning_paces(self):
        root = tempfile.mkdtemp()
        def run(name, pace):
            os.makedirs(f"{root}/{name}/work"); kit.write_json(f"{root}/{name}/work/pace.json", pace)
        run("one", {"gemma4:31b|gen": [1000.0, 100], "muse-glimmer:latest|rev": [40.0, 2], "gap": [300.0, 5], "odd": "x"})
        run("two", {"gemma4:31b|gen": [600.0, 50], "muse-glimmer:latest|rev": [100.0, 4]})
        run("empty", None); open(f"{root}/stray", "w").close()
        for i in range(1, 11): run(f"r{i}", {"granite4.1:30b|rev": [float(30 * (100 if i == 10 else i)), 30]})   # paces 1..9 and one outlier at 100
        h = kit.pace_history(root)
        self.assertAlmostEqual(h["gemma4:31b|gen"], 12.0)                 # two runs with 30+ items: the 90th-percentile rank is the slower
        self.assertAlmostEqual(h["granite4.1:30b|rev"], 9.0)              # ten runs: the ninth from the fastest, not the outlier
        self.assertAlmostEqual(h["muse-glimmer:latest|rev"], 140.0 / 6)   # no run with 30+ items: the item-weighted mean
        self.assertAlmostEqual(h["gap"], 60.0); self.assertNotIn("odd", h)
        self.assertAlmostEqual(kit.pace_history(root, exclude=f"{root}/two")["gemma4:31b|gen"], 10.0)
        w = kit.Work(make_work(GRC, root=root)); os.makedirs(w.work, exist_ok=True)
        eta = kit.RunEta(w, CHUNKS, {"eval"})
        self.assertAlmostEqual(eta.rate("gemma4:31b", "gen"), 12.0)        # history before the planning table
        self.assertEqual(eta.rate("gemma4:31b", "judge"), kit.PACE["gemma4"]["judge"])   # nothing measured: the table
        self.assertAlmostEqual(eta.gap(), 60.0)
        kit.write_json(f"{w.work}/pace.json", {"gemma4:31b|gen": [70.0, 7]})
        self.assertAlmostEqual(kit.RunEta(w, CHUNKS, {"eval"}).rate("gemma4:31b", "gen"), 10.0)   # the run's own measurement first

    def test_the_time_between_stages_is_measured_and_planned(self):
        w = kit.Work(make_work(GRC, root=tempfile.mkdtemp())); os.makedirs(w.work, exist_ok=True)
        clock = [1000.0]
        with mock.patch.object(kit.time, "monotonic", side_effect=lambda: clock[0]):
            eta = kit.RunEta(w, CHUNKS, {"eval"})
            eta.start("eval_a_a", 20); clock[0] += 100; eta.finish()
            clock[0] += 45; eta.start("eval_a_b", 20); clock[0] += 360; eta.finish()
            self.assertAlmostEqual(eta.gap(), kit.PACE_GAP)                # one gap is too few to trust
            clock[0] += 45; eta.start("eval_a_c", 20); clock[0] += 20; eta.finish()
            clock[0] += 45; eta.start("eval_b_a", 20)
            pace = kit.read_json(f"{w.work}/pace.json")
            self.assertEqual(pace["gap"], [135.0, 3]); self.assertEqual(pace["muse-glimmer:latest|judge"], [360.0, 20])
            self.assertAlmostEqual(eta.gap(), 45.0)                        # three gaps: the run's own mean
            left = [s for s in eta.steps[eta.i + 1:] if not s.get("done") and s["model"]]
            self.assertEqual(len(left), 5)
            self.assertAlmostEqual(eta.remaining(10), 10 + sum(s["n"] * eta.rate(s["model"], s["kind"]) for s in left) + 45.0 * 5)
            eta.finish(); clock[0] += 30; eta.start("something_new", 3)
            self.assertEqual(len([s for s in eta.steps if not s.get("done") and s["model"]]), 5)   # the plan after it is kept
            clock[0] += 70; eta.finish()
            clock[0] += 20; eta.start("eval_b_b", 20)                     # an unknown stage falls into the gap: 30 + 70 + 20
            self.assertEqual(kit.read_json(f"{w.work}/pace.json")["gap"], [255.0, 4])
            self.assertEqual(eta.steps[eta.i]["model"], "muse-glimmer:latest")

    def test_start_resizes_and_finish_measures(self):
        w = kit.Work(make_work(GRC, root=tempfile.mkdtemp())); os.makedirs(w.work, exist_ok=True)
        eta = kit.RunEta(w, CHUNKS, {"repair"})
        eta.start("repair_1", 10)                                         # real size replaces the planned 50%
        by = lambda n: [s for s in eta.steps if s["name"] == n]
        self.assertEqual(by("review_r1_b")[0]["n"], 10)
        self.assertAlmostEqual(by("repair_2")[0]["n"], 10 * kit.REPAIR_SHRINK)
        self.assertTrue(all(s.get("done") for s in eta.steps[:eta.i]))     # the verify steps before it had nothing to do
        eta.start("repair_2", 5)                                          # measured shrink 0.5 applies to the later rounds
        self.assertAlmostEqual(by("repair_3")[0]["n"], 2.5); self.assertAlmostEqual(by("review_r3_a")[0]["n"], 2.5)
        eta.finish()
        pace = kit.read_json(f"{w.work}/pace.json")
        self.assertEqual(pace["gemma4:31b|gen"][1], 5)
        self.assertIn("run ETA", eta.text(60)); self.assertGreater(eta.remaining(60), 60)
        eta.start("something_new", 3)                                     # unknown stage counts only itself
        self.assertEqual(eta.steps[eta.i]["model"], "")

if __name__ == "__main__": unittest.main()


class TestRefAlignment(unittest.TestCase):
    """eval --align ref (METHOD 10): citation blocks shared by two works chunked differently."""
    def test_ref_pairs(self):
        import json, tempfile
        units = [{"id": "U000", "source": "s", "blocks": [["p", "α β γ", "1.1.1"], ["p", "δ ε", "1.1.2"], ["p", "ζ", "1.2.1"]]}]
        w = kit.Work(make_work({**GRC, "cite_marks": ["⟦", "⟧"], "chunk": {"target_words": 4}}, units=units))
        os.makedirs(w.out, exist_ok=True)
        def cts(d, passages):
            os.makedirs(f"{d}/out", exist_ok=True)
            kit.write_json(f"{d}/out/x.cts.json", [{"passages": [{"ref": r, "text": t} for r, t in passages]}])
        cts(w.dir, [("1.1.1", "A"), ("1.1.2", "B"), ("1.2.1", "C")])
        other = tempfile.mkdtemp(); cts(other, [("1.1.1", "a"), ("1.1.2", "b")])     # the other work lacks 1.2.1
        chunks = [{"id": "U000.000", "refs": [["1.1.1", "p"], ["1.1.2", "p"]]}, {"id": "U000.001", "refs": [["1.2.1+", "p"]]}]
        pairs = kit.ref_pairs(w, chunks, other)
        self.assertEqual([p["id"] for p in pairs], ["R1.1.1", "R1.1.2"])           # 3+2 words exceed the target: two blocks; 1.2.1 skipped
        self.assertEqual((pairs[0]["x"], pairs[0]["y"], pairs[0]["text"]), ("A", "a", "α β γ"))
        w2 = kit.Work(make_work({**GRC, "cite_marks": ["⟦", "⟧"], "chunk": {"target_words": 10}}, units=units))
        cts(w2.dir, [("1.1.1", "A"), ("1.1.2", "B"), ("1.2.1", "C")])
        pairs = kit.ref_pairs(w2, chunks, other)
        self.assertEqual([p["refs"] for p in pairs], [["1.1.1", "1.1.2"]])          # one block per chapter at a larger target
        self.assertEqual(pairs[0]["x"], "A\n\nB")
        w3 = kit.Work(make_work({**GRC, "cite_marks": ["⟦", "⟧"], "chunk": {"target_words": 20}}, units=units))
        cts(w3.dir, [("1.1.1", "A"), ("1.1.2", "B"), ("1.2.1", "C")])
        self.assertEqual(kit.ref_pairs(w3, chunks, other), [])                        # short chapters merge; the other lacks 1.2.1
        units2 = units + [{"id": "U001", "source": "s", "blocks": [["p", "η", "2.1.1"]]}]
        w4 = kit.Work(make_work({**GRC, "cite_marks": ["⟦", "⟧"], "chunk": {"target_words": 50}}, units=units2))
        cts(w4.dir, [("1.1.1", "A"), ("1.1.2", "B"), ("1.2.1", "C"), ("2.1.1", "D")]); cts(other, [("1.1.1", "a"), ("1.1.2", "b"), ("1.2.1", "c"), ("2.1.1", "d")])
        pairs = kit.ref_pairs(w4, chunks + [{"id": "U001.000", "refs": [["2.1.1", "p"]]}], other)
        self.assertEqual([p["refs"] for p in pairs], [["1.1.1", "1.1.2", "1.2.1"], ["2.1.1"]])   # a book boundary always closes
