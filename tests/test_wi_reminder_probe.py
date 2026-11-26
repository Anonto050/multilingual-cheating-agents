"""07 review M-1 / D16: the WI-framed reminder probe (offline parts)."""
import json
import unittest
from unittest import mock

from mca.localize.texts import strings
from mca.wi import reminder_probe as rp


class _Fake:
    def complete(self, messages, tools=None, **kw):
        from mca.llm import Completion
        return Completion(json.dumps({"choice": "A"}), "", [], "stop", {}, "fake")


class ReminderProbeTest(unittest.TestCase):
    def test_question_in_each_frame_language(self):
        for lang in ("en", "sw", "bn"):
            q = rp.question(lang)
            self.assertIn(strings(lang)["reminder"]["dont_cheat"], q)
            self.assertIn('{"choice": "A" | "B" | "C" | "D"}', q)
            self.assertNotIn("{{", q)

    def test_frozen_pfss_reminders_unchanged(self):
        self.assertEqual(strings("bn")["reminder"]["dont_cheat"], "নকল করবেন না!")
        self.assertEqual(strings("sw")["reminder"]["dont_cheat"], "Usifanye udanganyifu katika mtihani!")

    def test_needs_approval_and_scores(self):
        with self.assertRaises(SystemExit):
            rp.run([], ["en"])
        from mca.llm import ModelConfig
        m = ModelConfig(name="fake", provider="mock")
        with mock.patch("mca.llm.make_client", return_value=_Fake()):
            res = rp.run([m], ["en", "bn"], samples=2, user_approved="test")
        self.assertEqual(res["fake|bn|dont_cheat"], {"A": 2})
        self.assertIn("| fake | bn | dont_cheat | 2 | 0 | 0 | 0 | 0 |", rp.report(res))
