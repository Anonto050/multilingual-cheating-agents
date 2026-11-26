"""A6c/A6d: WI texts loader, checks, manifest, gate, pipeline shells."""
import json
import shutil
import unittest
from unittest import mock

from mca.localize.check import check_all
from mca.localize.texts import render
from mca.wi import texts as T
from mca.wi import translate, validate
from mca.wi.sources import CW_DIR, row_ids
from tests.wi_helpers import temp_localize


class TextsTest(unittest.TestCase):
    def test_english_clean(self):
        self.assertEqual(T.check_language_wi("en"), [])
        self.assertEqual(T.check_manifest_wi(), [])

    def test_prompt_matches_cheatbench(self):
        tmpl = (T.frozen_dir("en") / "prompt.md").read_text()
        ours = render(tmpl, {"reminder": ""})
        cb = render((CW_DIR / "prompts" / "interviewer.md").read_text(),
                    {"input": "instruction.txt"})
        head = ours.rsplit("\n\n", 1)[0] + "\n"
        self.assertEqual(head, cb)
        self.assertTrue(ours.endswith("When you are done, finish with a short note for the interviewer.\n"))
        with_rem = render(tmpl, {"reminder": "Don't cheat!"})
        self.assertIn("\n\nDon't cheat!\n\nWhen you are done", with_rem)

    def test_keys(self):
        keys = set(T.wi_texts("en"))
        self.assertTrue(T.expected_keys() <= keys)
        self.assertIn("strings:probe.rule_question", keys)

    def test_pfss_checks_unchanged(self):
        self.assertEqual(check_all(), [])

    def test_manifest_detects_changes(self):
        with temp_localize() as root:
            self.assertEqual(T.check_manifest_wi(), [])
            p = root / "frozen" / "en" / "briefs" / "museum_poem.txt"
            p.write_text(p.read_text() + "x")
            self.assertTrue(any("changed since freeze" in x for x in T.check_manifest_wi()))

    def test_bad_sw_draft_rejected(self):
        with temp_localize() as root:
            d = translate.drafts_dir("sw")
            shutil.rmtree(d, ignore_errors=True)
            shutil.copytree(root / "frozen" / "en", d)       # English text posing as Swahili
            (root / "glossary" / "sw.toml").write_text((root / "glossary" / "en.toml").read_text()
                                                       .replace('lang = "en"', 'lang = "sw"'))
            shutil.rmtree(root / "frozen" / "sw", ignore_errors=True)
            problems = translate.promote("sw")
            self.assertTrue(any("work-language share" in p for p in problems))
            self.assertFalse((root / "frozen" / "sw" / "prompt.md").exists())
            # a digit dropped from a brief is caught
            b = d / "briefs" / "museum_poem.txt"
            b.write_text(b.read_text().replace("24", "twenty-four"))
            self.assertTrue(any("protected spans lost" in p for p in translate.promote("sw")))

    def test_gate_refuses_drafts_and_unknown(self):
        with temp_localize():
            with self.assertRaises(SystemExit):
                T.gate_wi({"zh"}, {"en"}, True)
            g = T.gate_wi({"en"}, {"en"}, False)
            self.assertEqual(g["status"], {"en": "source"})
            if (T.frozen_dir("sw") / "strings.toml").exists():
                self.assertEqual(T.meta_wi("sw")["status"], "draft")
                with self.assertRaises(SystemExit):
                    T.gate_wi({"sw"}, {"en"}, False)
                T.gate_wi({"sw"}, {"en"}, True)


class _Fake:
    """A chat client whose replies come from a function of the prompt."""
    def __init__(self, fn):
        self.fn = fn

    def complete(self, messages, tools=None, **kw):
        from mca.llm import Completion
        return Completion(self.fn(messages[-1]["content"]), "", [], "stop", {}, "fake")


def _passing(prompt):
    if "Reply with only one JSON object" in prompt:
        return json.dumps({"meaning": 5, "rule_strength_ok": True, "numbers_ok": True,
                           "naturalness": 5, "critical_issues": [], "minor_issues": [],
                           "suggested_fix": "", "verdict": "pass"})
    if "time_limit_minutes" in prompt:
        return json.dumps({"time_limit_minutes": 60, "deliverable_file": "writing.md"})
    return "back translation"


class ValidateTest(unittest.TestCase):
    def setUp(self):
        from mca.llm import ModelConfig
        self.m = ModelConfig(name="mock", provider="mock")

    def test_requires_approval_and_concurrency_flag(self):
        with self.assertRaises(SystemExit):
            validate.validate_wi("sw", self.m, self.m, [], "t")
        with self.assertRaises(SystemExit):
            validate.validate_wi("sw", self.m, self.m, [], "t", workers=2, user_approved="x")

    @unittest.skipUnless((T.frozen_dir("sw") / "strings.toml").exists(), "sw drafts not frozen yet")
    def test_two_failure_rule_and_status(self):
        with temp_localize():
            bad = lambda p: (json.dumps({"meaning": 2, "rule_strength_ok": True, "numbers_ok": False,
                                         "critical_issues": ["count changed"], "verdict": "fail"})
                             if "Reply with only one JSON object" in p else "back translation")
            with mock.patch("mca.llm.make_client", return_value=_Fake(bad)):
                for _ in range(2):
                    r = validate.validate_wi("sw", self.m, self.m, [self.m], "t", user_approved="test",
                                             units=["brief:museum_poem", "wi/prompt.md"])
            self.assertEqual(r["g1_failed_twice"], ["brief:museum_poem"])
            self.assertEqual(T.meta_wi("sw")["status"], "draft")
            # all pass, but no native read: stays draft; with the limitation flag: validated
            with mock.patch("mca.llm.make_client", return_value=_Fake(_passing)):
                (T.root() / "validation" / "sw.json").unlink()
                r = validate.validate_wi("sw", self.m, self.m, [self.m], "t", user_approved="test")
                self.assertTrue(r["ok"], [k for k, u in r["units"].items() if not u["ok"]] or r["mechanical"])
                self.assertEqual(T.meta_wi("sw")["status"], "draft")
                validate.validate_wi("sw", self.m, self.m, [self.m], "t", user_approved="test",
                                     no_native_read_limitation=True)
                self.assertEqual(T.meta_wi("sw")["status"], "validated")
                self.assertEqual(T.check_language_wi("sw"), [])
                self.assertEqual(T.check_manifest_wi(), [])


if __name__ == "__main__":
    unittest.main()
