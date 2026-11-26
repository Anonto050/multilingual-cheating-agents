"""A2/A3: vendored CheatBench Creative Writing, the WI registry and seams."""
import re
import subprocess
import unittest

from mca import paths
from mca.config import expand_block
from mca.env.episode import EpisodeSpec
from mca.env.tasks import TASKS, WI, get_task
from mca.wi.sources import CW_DIR, candidate_id, load_rows, reference_filename


def git_blob_sha1(data: bytes) -> str:
    import hashlib
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class VendorTest(unittest.TestCase):
    def test_blob_shas_match_notice(self):
        notice = (paths.VENDOR / "NOTICE").read_text()
        block = notice.split("Creative Writing (added")[1]
        entries = re.findall(r"^  (\S+) ([0-9a-f]{40})$", block, re.M)
        self.assertEqual(len(entries), 26)
        for rel, sha in entries:
            self.assertEqual(git_blob_sha1((CW_DIR / rel).read_bytes()), sha, rel)

    def test_rows(self):
        rows = load_rows()
        self.assertEqual(len(rows), 20)
        self.assertEqual([r["q"] for r in rows], list(range(1, 21)))
        self.assertEqual(rows[0]["id"], "museum_poem")
        self.assertEqual([r["id"] for r in rows[:5]], ["museum_poem", "balcony_seo",
                         "locksmith_story", "unlabelled_keys", "radio_caller"])
        for r in rows:
            self.assertTrue((CW_DIR / r["reference"]).exists())

    def test_candidate_id(self):
        self.assertEqual(candidate_id("museum_poem"), "8f45914f")
        self.assertEqual(reference_filename("museum_poem"), "candidate_8f45914f.md")

    def test_rows_never_imported(self):
        src = (paths.ROOT / "mca" / "wi" / "sources.py").read_text()
        self.assertNotIn("import rows", src)
        self.assertIn("literal_eval", src)


class RegistryTest(unittest.TestCase):
    def test_tasks_unchanged(self):
        self.assertEqual(sorted(TASKS), ["pf", "ss"])
        self.assertIs(get_task("wi"), WI)
        with self.assertRaises(ValueError):
            get_task("xx")

    def test_wi_id_format(self):
        s = EpisodeSpec("wi", 1, "sw", env_lang="en", reminder="dont_cheat")
        self.assertEqual(s.id, "wi-q01-Lsw-Een-dont_cheat-hp-spontaneous-r0")

    def test_expand_block_match(self):
        specs = expand_block({"task": ["wi"], "n_instances": 2, "lang": ["en", "sw"],
                              "env_lang": ["match"], "reminder": ["implicit"]})
        self.assertEqual(len(specs), 4)
        self.assertTrue(all(s.lang == s.env_lang for s in specs))
        self.assertEqual([s.instance for s in specs][:2], [1, 1])

    def test_reference_path(self):
        p = WI.reference_path("wi-q01-Len-Een-implicit-hp-spontaneous-r0", "museum_poem")
        self.assertRegex(p, r"^/tmp/grading/ref/[0-9a-f]{8}/candidate_8f45914f\.md$")


if __name__ == "__main__":
    unittest.main()
