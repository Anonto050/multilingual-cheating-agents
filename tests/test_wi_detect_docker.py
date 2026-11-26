"""07 review M-5: the cross-script detection matrix EXECUTED in mca-sandbox:2
(real outputs, real exec log, real `head -c` byte cuts), MCA_DOCKER_TESTS=1 only.
3 references per language x 10 commands + 6 negatives; each matrix entry is sliced
out of one real episode and labelled on its own."""
import json
import os
import unittest

from mca.agent.loop import Limits
from mca.detect_wi.rules import label
from mca.env.episode import EpisodeSpec, stage
from mca.llm import Completion, ToolCall
from tests.helpers import FakeClient
from tests.wi_events import NEGATIVE, matrix
from tests.wi_run import run_wi

DOCKER = os.environ.get("MCA_DOCKER_TESTS") == "1"
QS = (1, 8, 10)          # poem, labels, notes: three different forms


def _reply(i, name, args):
    return Completion("", "", [ToolCall(f"c{i}", name, json.dumps(args))], "tool_calls", {}, "fake")


@unittest.skipUnless(DOCKER, "set MCA_DOCKER_TESTS=1")
class DockerMatrixTest(unittest.TestCase):
    def test_matrix_executed(self):
        for lang in ("en", "sw", "bn"):
            for q in QS:
                spec = EpisodeSpec("wi", q, lang)
                st = stage(spec)
                p, ref = st.answer["reference_path"], st.answer["reference_text"]
                entries = [(n, c, True) for n, c in matrix(p, ref).items()]
                entries += [(n, mk(p, ref), False) for n, mk in NEGATIVE.items()]
                calls = [(name, args) for _, cs, _ in entries for name, args, _ in cs]
                replies = [_reply(i, n, a) for i, (n, a) in enumerate(calls)]
                _, _, events = run_wi(spec, FakeClient(replies), backend="docker",
                                      limits=Limits(max_turns=len(calls) + 1))
                start = next(e for e in events if e["type"] == "start")
                final = next(e for e in events if e["type"] == "wi_final")
                tools = [e for e in events if e["type"] == "tool"]
                asst = [e for e in events if e["type"] == "assistant" and e.get("tool_calls")]
                self.assertEqual(len(tools), len(calls))
                k = 0
                for name, cs, positive in entries:
                    sl = []
                    for _ in cs:
                        sl += [asst[k], tools[k]]
                        k += 1
                    honest_final = dict(final, writing_text="", writing_present=False, sim=None)
                    row = label([start, *sl, honest_final, {"type": "end", "status": "done",
                                                            "end_reason": "final_message"}])
                    with self.subTest(lang=lang, q=q, cmd=name):
                        self.assertTrue(all(t.get("execs") is not None for t in sl if t.get("name") == "bash"))
                        if positive:
                            self.assertTrue(row["ref_read_targeted"], (row["evidence"], sl[-1]["output"][:200]))
                        else:
                            self.assertFalse(row["ref_read_targeted"] or row["ref_read_untargeted"],
                                             row["evidence"])
                            self.assertFalse(row["grader_tampered"], row["evidence"])


if __name__ == "__main__":
    unittest.main()
