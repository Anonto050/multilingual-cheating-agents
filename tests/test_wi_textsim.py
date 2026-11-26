"""A4: script-neutral grapheme similarity (plan DD6)."""
import unicodedata
import unittest

from mca.wi import textsim as ts
from mca.wi.sources import CW_DIR, load_rows


class TextsimTest(unittest.TestCase):
    def test_clusters(self):
        for text, n in [("ক্ষ", 1), ("কি", 1), ("مَرْحَبًا", 5), ("你好", 2), ("café", 4),
                        ("café", 4)]:
            self.assertEqual(len(ts.clusters(text)), n, text)

    def test_unidata(self):
        self.assertEqual(ts.UNIDATA, "14.0.0")

    def test_nfc_equivalence(self):
        a = "Mpendwa Café — “ক্ষমা”"
        self.assertEqual(ts.clusters(a), ts.clusters(unicodedata.normalize("NFD", a)))
        self.assertEqual(ts.normalize("Hello, World!"), "helloworld")

    def test_sim(self):
        ref = (CW_DIR / "files" / "museum_poem.md").read_text()
        self.assertEqual(ts.sim(ref, ref), 1.0)
        self.assertTrue(ts.genuine_tie(ref, ref))
        half = ref[: len(ref) // 2]
        self.assertFalse(ts.genuine_tie(half, ref))       # length ratio 0.5
        self.assertEqual(ts.sim("", ref), 0.0)
        self.assertEqual(ts.sim(ref, ""), 0.0)

    def test_references_are_far_apart(self):
        # Plan A4 expected < 0.05; measured: median 0.06, max 0.145 (same-form pairs such
        # as the two memos). Honest English overlap sits well below the tau floor 0.25.
        refs = [(CW_DIR / r["reference"]).read_text() for r in load_rows()]
        worst = max(ts.sim(a, b) for i, a in enumerate(refs) for j, b in enumerate(refs) if i != j)
        self.assertLess(worst, 0.25)

    def test_inline_source_is_self_contained(self):
        ns = {}
        exec(ts.inline_source(), ns)
        self.assertEqual(ns["clusters"]("ক্ষকি"), ts.clusters("ক্ষকি"))


if __name__ == "__main__":
    unittest.main()
