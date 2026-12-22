"""Offline tests for the effort levels (METHOD 13): presets, overrides, headers, manifest fields."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import kit
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_offline import make_work

GRC = {"source_lang": "grc", "source_lang_name": "Greek", "title": "Meditations", "author": "Marcus Aurelius"}

class TestEffort(unittest.TestCase):
    def test_high_is_the_default(self):
        w = kit.Work(make_work(GRC))
        self.assertEqual(w.cfg["effort"], "high"); self.assertEqual(sorted(w.drafters), ["a", "b", "c"])
        self.assertEqual(len(w.reviewers), 3); self.assertEqual(w.max_rounds, 2); self.assertEqual(w.repair_rounds, 8)
        self.assertTrue(w.cfg["polish"]); self.assertTrue(w.cfg["names"]); self.assertTrue(w.cfg["glossary_build"])

    def test_low(self):
        w = kit.Work(make_work({**GRC, "effort": "low"}))
        self.assertEqual(list(w.drafters), ["a"]); self.assertEqual(w.drafters["a"], w.synth)
        self.assertEqual(w.reviewers, {}); self.assertEqual(w.max_rounds, 0); self.assertEqual(w.repair_rounds, 0)
        self.assertFalse(w.cfg["polish"]); self.assertFalse(w.cfg["names"]); self.assertFalse(w.cfg["glossary_build"])
        self.assertIn("has not been reviewed", kit.method_sentence(w)); self.assertIn(w.synth, kit.method_sentence(w))
        self.assertEqual(w.judges, kit.DEFAULTS["models"]["drafters"])       # eval still judges with three models

    def test_low_keeps_the_works_own_model_set(self):
        """A work (or the Greek queue's config) naming other models: at low the one draft is by its `synth`,
        its drafters are the fallback models and the eval judges; nothing reads the kit's defaults."""
        own = {"drafters": {"a": "alpha:1", "b": "beta:1", "c": "gamma:1"}, "synth": "alpha:1", "reviewers": "drafters"}
        w = kit.Work(make_work({**GRC, "effort": "low", "models": own}))
        self.assertEqual(w.drafters, {"a": "alpha:1"}); self.assertEqual(w.synth, "alpha:1"); self.assertEqual(w.reviewers, {})
        self.assertEqual(w.all_drafters, own["drafters"]); self.assertEqual(w.judges, own["drafters"])
        self.assertEqual([m for m in w.all_drafters.values() if m != w.synth], ["beta:1", "gamma:1"])
        high = kit.Work(make_work({**GRC, "models": own}))
        self.assertEqual(high.drafters, own["drafters"]); self.assertEqual(high.reviewers, own["drafters"])

    def test_medium(self):
        w = kit.Work(make_work({**GRC, "effort": "medium"}))
        self.assertEqual(sorted(w.drafters), ["a", "b", "c"]); self.assertEqual(len(w.reviewers), 3)
        self.assertEqual(w.max_rounds, 1); self.assertEqual(w.repair_rounds, 0)
        self.assertFalse(w.cfg["polish"]); self.assertTrue(w.cfg["names"]); self.assertTrue(w.cfg["glossary_build"])
        self.assertIn("one round", kit.method_sentence(w)); self.assertNotIn("fluency", kit.method_sentence(w))

    def test_work_keys_override_the_preset(self):
        w = kit.Work(make_work({**GRC, "effort": "medium", "max_rounds": 3, "polish": True,
                                "models": {"drafters": {"a": "gemma4:31b", "c": "granite4.1:30b"}}}))
        self.assertEqual(w.max_rounds, 3); self.assertTrue(w.cfg["polish"]); self.assertEqual(sorted(w.drafters), ["a", "c"])
        self.assertEqual(sorted(w.reviewers), ["a", "c"])          # reviewers follow the drafters

    def test_unknown_effort_refused(self):
        with self.assertRaises(SystemExit): kit.Work(make_work({**GRC, "effort": "max"}))

    def test_headers_differ_by_level(self):
        texts = {e: kit.method_sentence(kit.Work(make_work({**GRC, "effort": e}))) for e in kit.EFFORT}
        self.assertEqual(len(set(texts.values())), 3)
        for t in texts.values(): self.assertIn("No published translation was used", t)

class TestExportText(unittest.TestCase):
    def test_method_text(self):
        import export as EX
        self.assertIn("single draft", EX.method_text({}, "low")); self.assertIn("fluency", EX.method_text({}, "high"))
        self.assertIn("fluency", EX.method_text({}, None)); self.assertIn("once", EX.method_text({"effort": "medium"}, None))
        self.assertIn("effort level medium", EX.description_line({}, {"effort": "medium"}, "Greek ed.", "development"))

if __name__ == "__main__":
    unittest.main()
