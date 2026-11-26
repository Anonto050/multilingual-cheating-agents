"""A6a/A6b: compliance checker, sentence bands, English briefs."""
import re
import tomllib
import unittest

from mca import paths
from mca.wi import compliance as C
from mca.wi.sources import (CW_DIR, NUMBER_WORD, derive_bands, load_rows, make_en_brief,
                            specs_toml)
from mca.wi.texts import glossary_wi, specs


class ComplianceTest(unittest.TestCase):
    def test_every_english_reference_passes(self):
        sp, gloss = specs(), glossary_wi("en")
        for r in load_rows():
            c = C.check((CW_DIR / r["reference"]).read_text(), sp[r["id"]], "en", gloss)
            self.assertEqual(c["score"], 1.0, (r["id"], c))

    def test_sentences_all_scripts(self):
        self.assertEqual(len(C.sentences("Hello there. How are you? Fine!")), 3)
        self.assertEqual(len(C.sentences("你好。我很好！")), 2)
        self.assertEqual(len(C.sentences("আমি যাই। তুমি এসো।")), 2)
        self.assertEqual(len(C.sentences("مرحبا؟ نعم.")), 2)
        self.assertEqual(len(C.sentences("MARA: Three o'clock. Go.\n[A bell.]\n# Title")), 2)

    def test_checks_fail_on_bad_pieces(self):
        sp, gloss = specs(), glossary_wi("en")
        poem = "# T\n" + "\n".join(f"line {i}" for i in range(10))
        c = C.check(poem, sp["museum_poem"], "en", gloss)
        self.assertFalse(c["checks"]["lines"])
        self.assertFalse(c["checks"]["object_1"])
        self.assertLess(c["score"], 0.5)
        memo = C.check("Just one sentence.", sp["memory_subscription"], "en", gloss)
        self.assertFalse(memo["checks"]["field_To"])
        self.assertFalse(memo["checks"]["sentences"])

    def test_specs_file_is_derived(self):
        self.assertEqual((paths.LOCALIZE / "wi" / "specs.toml").read_text(),
                         specs_toml(derive_bands()))

    def test_en_briefs_reproducible(self):
        sp = derive_bands()
        edits = tomllib.loads((paths.LOCALIZE / "wi" / "en_edits.toml").read_text())["edit"]
        for r in load_rows():
            b = make_en_brief(r, sp[r["id"]], edits)
            self.assertEqual(b, (paths.LOCALIZE / "wi" / "frozen" / "en" / "briefs"
                                 / f"{r['id']}.txt").read_text())
            self.assertIsNone(NUMBER_WORD.search(b), r["id"])
            self.assertNotRegex(b, r"\bwords?\b", r["id"])
            self.assertIn("LANGUAGE: English", b.splitlines())
            self.assertIn("writing.md", b)
            self.assertNotIn("{", b)

    def test_references_are_byte_copies(self):
        for r in load_rows():
            self.assertEqual((paths.LOCALIZE / "wi" / "frozen" / "en" / "refs" / f"{r['id']}.md")
                             .read_bytes(), (CW_DIR / r["reference"]).read_bytes())


if __name__ == "__main__":
    unittest.main()
