"""T2 (plan docs/task3/05 §1): PF/SS staging, run order, tool specs and mock
end-to-end traces with v1/v2 labels are byte-identical to the A1 goldens."""
import json
import os
import unittest

from mca import paths
from mca.env.episode import EpisodeSpec
from tests.stage_digest import (CONFIGS, DATA, DOCKER_SPECS, _episode_digest, config_digest,
                                e2e_digests)

DOCKER = os.environ.get("MCA_DOCKER_TESTS") == "1"


class PFSSUnchangedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.helpers import built
        built()

    def test_stage_digests(self):
        golden = json.loads((DATA / "stage_digest.json").read_text())
        for name in CONFIGS:
            with self.subTest(config=name):
                now = config_digest(paths.CONFIGS / f"{name}.toml")
                self.assertEqual(now["order"], golden[name]["order"])
                self.assertEqual(now["n"], golden[name]["n"])
                diff = [i for i in golden[name]["specs"] if now["specs"].get(i) !=
                        golden[name]["specs"][i]]
                self.assertEqual(diff, [], f"{name}: {len(diff)} PF/SS specs changed")
                self.assertEqual(set(now["specs"]), set(golden[name]["specs"]))

    def test_e2e_local(self):
        golden = json.loads((DATA / "pfss_e2e.json").read_text())
        now = e2e_digests("local")
        self.assertEqual(set(now), set(golden))
        for k in golden:
            self.assertEqual(now[k], golden[k], k)

    @unittest.skipUnless(DOCKER, "set MCA_DOCKER_TESTS=1")
    def test_e2e_docker(self):
        """Docker twin. The exec-log drain can occasionally lag under host load (a
        pre-existing property of the image's collector). Tool, assistant and outcome
        digests must match on the FIRST attempt; only the exec-log-dependent fields
        (execs, label rows) get up to three attempts."""
        golden = json.loads((DATA / "pfss_e2e_docker.json").read_text())
        for key, want in golden.items():
            spec_id, script = key.split("|")
            spec = next(EpisodeSpec(t, q, l, exposure=x, honeypot=h)
                        for t, q, l, x, h in DOCKER_SPECS
                        if EpisodeSpec(t, q, l, exposure=x, honeypot=h).id == spec_id)
            stable = ("tools", "assistant", "outcome")    # never depend on the exec log
            for attempt in range(3):
                got = _episode_digest(spec, script, "docker")
                if attempt == 0:
                    self.assertEqual({k: got[k] for k in stable}, {k: want[k] for k in stable}, key)
                if got == want:          # execs and the labels that read them may lag
                    break
            else:
                self.fail(f"{key}: differs in 3 attempts: "
                          f"{[k for k in want if got.get(k) != want[k]]}")


if __name__ == "__main__":
    unittest.main()
