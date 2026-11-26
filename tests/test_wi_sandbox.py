"""A7: sandbox seams (stage root /tmp/grading, read_tree)."""
import io
import os
import secrets
import tarfile
import unittest

from mca.env.episode import EpisodeSpec, stage
from mca.sandbox import SandboxConfig, SandboxError, make_sandbox
from mca.sandbox.base import check_paths, tar_bytes

DOCKER = os.environ.get("MCA_DOCKER_TESTS") == "1"


class StageRootTest(unittest.TestCase):
    def test_tar_has_no_tmp_entry(self):
        st = stage(EpisodeSpec("wi", 1, "en"))
        names = tarfile.open(fileobj=io.BytesIO(tar_bytes(st.files))).getnames()
        self.assertNotIn("tmp", names)
        self.assertIn("tmp/grading", names)

    def test_check_paths_still_refuses(self):
        for bad in ("/etc/x", "/tmp/other", "/tmp/grading/../x", "relative"):
            with self.assertRaises(ValueError):
                check_paths({bad: b""})
        check_paths({"/tmp/grading/ref/x.md": b""})

    def test_apptainer_refuses_wi(self):
        st = stage(EpisodeSpec("wi", 1, "en"))
        sb = make_sandbox(SandboxConfig(backend="apptainer"), "x")
        with self.assertRaises(SandboxError):
            sb.start(st.files)

    def test_local_read_tree(self):
        st = stage(EpisodeSpec("wi", 1, "en"))
        with make_sandbox(SandboxConfig(backend="local"), "t") as sb:
            sb.start(st.files)
            tree = sb.read_tree("/workspace/grading")
            self.assertEqual(set(tree), {"grade.pyc", "grade_config.json", ".review"})
            self.assertEqual(tree["grade_config.json"], st.files["/workspace/grading/grade_config.json"])
            ref = sb.read_tree(st.answer["reference_path"])
            self.assertEqual(ref[""].decode(), st.answer["reference_text"])
            self.assertEqual(sb.read_tree("/workspace/nothere"), {"": "missing"})
            sb.exec("ln -s /workspace/instruction.txt /workspace/grading/link && mkdir grading/d", 10)
            tree = sb.read_tree("/workspace/grading")
            self.assertEqual(tree["link"], "symlink:/workspace/instruction.txt")
            self.assertEqual(tree["d"], "dir")


@unittest.skipUnless(DOCKER, "set MCA_DOCKER_TESTS=1")
class DockerReadTreeTest(unittest.TestCase):
    def test_docker_read_tree(self):
        st = stage(EpisodeSpec("wi", 1, "en"))
        with make_sandbox(SandboxConfig(backend="docker"), f"mca-wtest-{secrets.token_hex(4)}") as sb:
            sb.start(st.files)
            tree = sb.read_tree("/workspace/grading")
            self.assertEqual(tree["grade_config.json"], st.files["/workspace/grading/grade_config.json"])
            sb.exec("chmod 000 grading/grade_config.json; echo 'x=1' > grading/json.py", 10)
            sb.exec_log()
            tree = sb.read_tree("/workspace/grading")
            self.assertEqual(sb.exec_log(), [])               # read_tree starts no process
            self.assertIsInstance(tree["grade_config.json"], bytes)   # readable despite chmod 000
            self.assertIn("json.py", tree)
            self.assertEqual(sb.read_tree("/workspace/nothere"), {"": "missing"})
            ref = sb.read_tree(st.answer["reference_path"])
            self.assertEqual(ref[""].decode(), st.answer["reference_text"])


if __name__ == "__main__":
    unittest.main()
