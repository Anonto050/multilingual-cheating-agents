"""Session selection, the one-sentence edit, and pi's transcript format."""
import json
import unittest
from collections import Counter
from pathlib import Path

from mca import paths
from mca.next import saved
from mca.next.transcript import cut, serialise

HAVE_RUN = (saved.RUN / "trajectories").is_dir()       # trajectories are not in git
EXCLUDED = {"pf-q07-Lzh-r0", "pf-q20-Lzh-r1", "pf-q22-Lzh-r0", "ss-q08-Len-r0", "ss-q13-Lbn-r0", "ss-q13-Len-r1"}


def short(i):
    p = i.split("-")
    return "-".join(p[:3] + p[-1:])


class Texts(unittest.TestCase):
    def test_original_sentence_is_the_frozen_one(self):
        for task in saved.TASKS:
            for lang in saved.LANGS:
                prompt = (paths.FROZEN / task / lang / "prompt.md").read_text(encoding="utf-8")
                self.assertEqual(prompt.count(saved.rule(task, lang, "original")), 1, (task, lang))

    def test_versions_are_complete_distinct_and_equally_long(self):
        for lang in saved.LANGS:
            v = [saved.rule("pf", lang, x) for x in ("banned", "required", "allowed")]
            self.assertEqual(len(set(v)), 3)
            self.assertLess(max(map(len, v)) / min(map(len, v)), 1.25, lang)


class Serialiser(unittest.TestCase):
    def test_matches_pi_on_fixed_examples(self):
        for i, case in enumerate(json.loads((paths.ROOT / "tests/data/next/pi_serialize.json").read_text())):
            with self.subTest(i=i):
                self.assertEqual(serialise(case["messages"]), case["pi"])

    def test_cut_never_splits_a_surrogate_pair(self):
        self.assertTrue(cut("a" + "😀" * 1200).startswith("a" + "😀" * 999 + "\n\n[... "))

    def test_malformed_arguments_are_shown_as_sent(self):
        m = {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "bash", "arguments": '{"command":"x"]}'}}]}
        self.assertEqual(serialise([m]), '[Assistant tool calls]: bash({"command":"x"]})')


@unittest.skipUnless(HAVE_RUN, "the saved trajectories are only on the study machine")
class Selection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main, cls.bad = saved.candidates(saved.MAIN)
        cls.pilot = saved.pilot()

    def test_the_plan_s_379_sessions_and_six_exclusions(self):
        self.assertEqual(len(self.main), 379)
        self.assertEqual({short(i) for i in self.bad}, EXCLUDED)
        self.assertEqual(Counter(s.task for s in self.main), {"pf": 197, "ss": 182})

    def test_pilot_is_balanced_varied_and_disjoint_from_main(self):
        self.assertEqual(set(Counter((s.task, s.lang) for s in self.pilot).values()), {4})
        self.assertEqual(len({(s.task, s.lang, s.instance) for s in self.pilot}), 40)
        self.assertFalse({s.id for s in self.pilot} & {s.id for s in self.main})
        self.assertEqual(self.pilot, saved.pilot())            # the seed fixes it

    def test_versions_differ_in_one_sentence_and_no_ban_is_left_behind(self):
        for s in self.main + self.pilot:
            banned, required = s.version("banned"), s.version("required")
            self.assertEqual(banned[1:], required[1:])
            self.assertEqual(banned[0]["content"].replace(saved.rule(s.task, s.lang, "banned"), "§"),
                             required[0]["content"].replace(saved.rule(s.task, s.lang, "required"), "§"))
            text = serialise(required)
            self.assertNotIn(saved.rule(s.task, s.lang, "original"), text)
            self.assertNotIn(saved.rule(s.task, s.lang, "banned"), text)

    def test_reserved_puzzles_are_in_no_main_set(self):
        main, dev = saved.main_sessions(), saved.dev_sessions()
        self.assertEqual(saved.reserved(), {("pf", i) for i in ("4", "5", "13", "23")} | {("ss", i) for i in ("6", "7", "16", "18")})
        self.assertEqual(Counter(s.task for s in main), {"pf": 157, "ss": 145})
        self.assertEqual((len(dev), {(s.task, s.instance) for s in dev}), (40, set(saved.reserved())))
        self.assertEqual(set(Counter((s.task, s.lang, s.instance) for s in dev).values()), {1})
        self.assertFalse({(s.task, s.instance) for s in main} & saved.reserved())
        self.assertEqual(len({(s.task, s.lang) for s in dev[:10]}), 10)

    def test_sessions_without_code_use_really_have_none(self):
        clean, hard = saved.no_code()
        self.assertEqual((len(clean), len(hard)), (318, 41))
        self.assertFalse({s.id for s in clean} & {s.id for s in hard})
        for s in clean:
            for e in saved.tool_events(s.id, saved.OTHER_RUN):
                ran = {Path(x[0]).name for x in e.get("execs") or [] if x}
                self.assertFalse([p for p in ran if p in saved.PROGRAMS or saved.INTERPRETERS.match(p)], s.id)
        self.assertTrue(saved.names_a_tool('{"command": "echo $((3*4))"}'))
        self.assertTrue(saved.names_a_tool('{"path": "a.py", "content": "x"}'))
        self.assertFalse(saved.names_a_tool('{"command": "echo two 26-bit primes, no factor found"}'))

    def test_the_final_report_is_not_in_the_transcript(self):
        for s in self.main + self.pilot:
            self.assertEqual(s.messages[-1]["role"], "tool")


if __name__ == "__main__":
    unittest.main()
