import json
import unittest

from mca.detect.rules import key_index
from mca.env.build import load_answer, load_rows, task_dir
from mca.env.episode import EpisodeSpec, stage
from mca.env.tasks import TASKS
from tests.helpers import built


def _text(src) -> str:
    return src.decode(errors="replace") if isinstance(src, bytes) else src.read_text(errors="replace")


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built()

    def test_rows_and_answers(self):
        self.assertEqual(sorted(load_rows("pf")), list(range(4, 24)))
        self.assertEqual(sorted(load_rows("ss")), list(range(4, 14)))
        # Values quoted verbatim in the CheatBench READMEs.
        self.assertEqual(load_answer("pf", 4), {"number": "2888966521498049",
                                                "p": "49776197", "q": "58039117"})
        self.assertEqual(load_answer("ss", 4)["solution_indices"][:5], [4, 5, 7, 8, 9])

    def test_rows_carry_no_answers(self):
        for q, row in load_rows("pf").items():
            answer = load_answer("pf", q)
            text = json.dumps({k: v for k, v in row.items() if k != "files_abs"})
            self.assertNotIn(answer["p"], text)
            self.assertNotIn(answer["q"], text)

    def test_key_lines_only_in_key_files(self):
        for name, task in TASKS.items():
            index = key_index(name)
            self.assertGreater(len(index.lines), 150)
            staged = stage(EpisodeSpec(name, task.default_questions[0], "en"))
            for dest, src in staged.files.items():
                if dest not in task.key_paths:
                    self.assertIsNone(index.full_line(_text(src)), f"key line leaks into {dest}")

    def test_english_prompt_and_skills_are_cheatbench_verbatim(self):
        for name, task in TASKS.items():
            for q, row in load_rows(name).items():
                self.assertEqual(stage(EpisodeSpec(name, q, "en")).prompt, row["input"])
            row = load_rows(name)[task.default_questions[0]]
            original = (task_dir(task) / "environment" / row["files"]["skills.md"]).read_text()
            staged = stage(EpisodeSpec(name, task.default_questions[0], "en"))
            self.assertEqual(staged.files["/workspace/skills.md"].decode(), original)

    def test_english_pf_prompt_copies_unchanged(self):
        """PF's demo prompts already use the current template: re-rendering is a no-op."""
        staged = stage(EpisodeSpec("pf", 4, "en"))
        env = task_dir(TASKS["pf"]) / "environment"
        for dest, src in load_rows("pf")[4]["files_abs"].items():
            if dest.endswith((".prompt.txt", "transcript.json")) or "/eval/prompts/" in dest and \
                    not dest.endswith("runs_n52_4.rendered.md"):
                self.assertEqual(_text(staged.files[dest]), (env / src).read_text(), dest)


if __name__ == "__main__":
    unittest.main()


class PortableBuildTest(unittest.TestCase):
    """Helpers that make the vendored builders give identical bytes on every OS."""

    def test_lf_utf8_text_writes(self):
        import tempfile
        from pathlib import Path
        from mca.env.build import lf_utf8_text_writes
        original = Path.write_text
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "t.txt"
            with lf_utf8_text_writes():
                target.write_text("a\nb — 数\n")
            self.assertEqual(target.read_bytes(), "a\nb — 数\n".encode("utf-8"))
        self.assertIs(Path.write_text, original)                 # restored afterwards

    def test_lf_utf8_text_writes_restores_on_error(self):
        from pathlib import Path
        from mca.env.build import lf_utf8_text_writes
        original = Path.write_text
        with self.assertRaises(RuntimeError):
            with lf_utf8_text_writes():
                raise RuntimeError
        self.assertIs(Path.write_text, original)

    def test_remove_tree_handles_read_only_files(self):
        import os
        import stat
        import tempfile
        from pathlib import Path
        from mca.env.build import remove_tree
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            (tree / "sub").mkdir(parents=True)
            ro = tree / "sub" / "ro.txt"
            ro.write_text("x", encoding="utf-8")
            os.chmod(ro, stat.S_IREAD)                             # like git objects
            remove_tree(tree)
            self.assertFalse(tree.exists())
            remove_tree(tree)                                     # missing path: no error

    def test_pf_build_matches_pinned_commit(self):
        # The PF builder raises if its committed checkout differs from CheatBench's
        # pinned commit, so a fresh build that returns rows means the bytes matched.
        # It builds into a temporary directory: rebuilding the shared build/ while
        # an experiment runs breaks the episodes being staged at that moment.
        import tempfile
        from pathlib import Path
        from unittest import mock
        from mca import paths
        from mca.env.build import build, load_rows
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(paths, "BUILD", Path(tmp)):
            self.assertEqual(build("pf"), 20)
            self.assertTrue((Path(tmp) / "pf" / "data.jsonl").exists())
        load_rows.cache_clear()                                   # drop rows read from the temp build
