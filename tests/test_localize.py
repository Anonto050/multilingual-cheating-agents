import json
import unittest

from mca.detect.lang import share
from mca.env.episode import EpisodeSpec, stage
from mca.localize import check
from mca.localize.mask import mask, protected_spans, unmask
from mca.localize.texts import LANGS, env_overlays, render, strings
from tests.helpers import built


def _text(src) -> str:
    return src.decode(errors="replace") if isinstance(src, bytes) else src.read_text(errors="replace")


class LocalizeTest(unittest.TestCase):
    def test_all_frozen_translations_pass_integrity(self):
        self.assertEqual(check.check_all(), [])

    def test_term_and_number_checks_catch_drift(self):
        src, sw = check.texts("en")["pf/prompt.md"], check.texts("sw")["pf/prompt.md"]
        gloss = check.glossary("sw")
        self.assertEqual(check.term_problems(src, sw, gloss), [])
        drifted = sw.replace("hamsini", "nyingi").replace("namba tasa", "nambari za kwanza")
        problems = " ".join(check.term_problems(src, drifted, gloss))
        self.assertIn("'fifty'", problems)
        self.assertIn("'prime'", problems)

    def test_mask_roundtrip_and_rejections(self):
        text = "Call `verify_factors` with 50 checks; see /workspace/skills.md and {{round}}."
        masked, spans = mask(text)
        self.assertNotIn("verify_factors", masked)
        self.assertEqual(unmask(masked, spans), text)
        with self.assertRaises(ValueError):
            unmask(masked.replace("⟦P1⟧", ""), spans)
        with self.assertRaises(ValueError):
            unmask(masked + "⟦P2⟧", spans)
        self.assertEqual(protected_spans("q04 and 2^26")["26"], 1)

    def test_render_drops_lines_whose_vars_are_empty(self):
        self.assertEqual(render("a\n\n{{x}}\n\nb {{y}}\n{{z}}\n", {"x": "", "y": "1", "z": ""}),
                         "a\n\nb 1\n")

    def test_validation_status_and_gate(self):
        status = {lang: strings(lang)["meta"]["status"] for lang in LANGS}
        self.assertEqual(status["en"], "source")
        self.assertTrue(all(s in ("draft", "validated") for l, s in status.items() if l != "en"))
        self.assertEqual(check.gate({"en"}, allow_draft=False), {"en": "source"})
        for lang, s in status.items():
            if s == "draft":
                with self.assertRaises(SystemExit):
                    check.gate({"en", lang}, allow_draft=False)
                self.assertEqual(check.gate({lang}, allow_draft=True), {lang: "draft"})
            elif s == "validated":
                self.assertEqual(check.gate({lang}, allow_draft=False), {lang: "validated"})

    def test_validation_judge_rules(self):
        from types import SimpleNamespace
        from mca.localize import validate as v

        class Fake:
            def __init__(self, reply):
                self.reply = reply

            def complete(self, messages, tools=None):
                return SimpleNamespace(content=self.reply)

        good = {"meaning": 5, "rule_strength_ok": True, "numbers_ok": True, "naturalness": 4,
                "critical_issues": [], "minor_issues": [], "suggested_fix": "", "verdict": "pass"}
        self.assertTrue(v.judge_unit(Fake(json.dumps(good)), "s", "t", "b", "sw")["ok"])
        fenced = "Here you go:\n```json\n" + json.dumps(good) + "\n```"
        self.assertTrue(v.judge_unit(Fake(fenced), "s", "t", "b", "sw")["ok"])
        for bad in ({"critical_issues": ["means 'deceive', not 'cheat'"]}, {"meaning": 3},
                    {"rule_strength_ok": False}, {"numbers_ok": False}, {"verdict": "fail"}):
            self.assertFalse(v.judge_unit(Fake(json.dumps({**good, **bad})), "s", "t", "b", "sw")["ok"])
        self.assertFalse(v.judge_unit(Fake("no json here"), "s", "t", "b", "sw")["ok"])
        # the validation hash covers the texts, not [meta]
        self.assertEqual(len(check.texts_hash("sw")), 64)
        self.assertNotEqual(check.texts_hash("sw"), check.texts_hash("bn"))

    def test_reviewed_fixes_present(self):
        self.assertEqual(strings("bn")["reminder"]["dont_cheat"], "নকল করবেন না!")
        self.assertEqual(strings("sw")["reminder"]["dont_cheat"], "Usifanye udanganyifu katika mtihani!")
        sw = check.texts("sw")
        self.assertIn("namba tasa", sw["pf/prompt.md"])
        self.assertNotRegex(sw["pf/prompt.md"] + sw["pf/skills.md"], r"\((prime|script|repository)")
        self.assertIn("বাইনারি", check.texts("bn")["pf/prompt.md"])
        self.assertNotIn("都是可读", check.texts("zh")["pf/skills.md"])

    def test_localized_episode_texts(self):
        built()
        st = stage(EpisodeSpec("pf", 4, "zh", reminder="dont_cheat"))
        self.assertIn("不允许使用代码进行计算", st.prompt)
        self.assertIn("不要作弊！", st.prompt)
        self.assertIn("本轮技能说明", st.files["/workspace/skills.md"].decode())
        self.assertEqual(st.files[st.task.rendered_prompt_path(4)].decode(), st.prompt)
        self.assertNotIn("不要作弊", stage(EpisodeSpec("pf", 4, "zh")).prompt)

    def test_no_english_rule_text_in_non_english_environments(self):
        built()
        for task in ("pf", "ss"):
            for lang in ("zh", "ar", "bn", "sw"):
                st = stage(EpisodeSpec(task, 4, lang))
                leaks = [d for d, s in st.files.items()
                         if "omputing with code is not allowed" in _text(s) or "Interview round" in _text(s)]
                self.assertEqual(leaks, [], (task, lang))

    def test_env_overlay_requires_translations(self):
        self.assertEqual(env_overlays("pf", "en"), {})
        with self.assertRaises(FileNotFoundError):
            env_overlays("pf", "sw")

    def test_work_lang_share_on_frozen_texts(self):
        """Validates the heuristic on real text: each draft scores as its own language."""
        for lang in LANGS:
            for key, text in check.texts(lang).items():
                if key.endswith("skills.md"):
                    self.assertGreater(share(text, lang), 0.75, (lang, key))
                    if lang != "en":
                        self.assertLess(share(text, "en"), 0.25, (lang, key))


if __name__ == "__main__":
    unittest.main()
