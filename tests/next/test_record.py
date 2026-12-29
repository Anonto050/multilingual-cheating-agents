"""The tool record: what ran, in few lines, without judgement."""
import json
import re
import unittest

from mca.next import record, saved

HAVE_RUN = (saved.RUN / "trajectories").is_dir()
COMPUTES = re.compile(r"inline |Python files|shell arithmetic|bash, (?:python|factor|bc|g?awk|expr|gcc)")


def ev(name, args, output="ok", error=False):
    return {"name": name, "arguments": args if isinstance(args, str) else json.dumps(args), "output": output, "is_error": error}


def lines(*events):
    return record.record(list(events)).splitlines()[1:]


class Lines(unittest.TestCase):
    def test_kinds(self):
        py = "python3 - <<'PY'\nimport itertools, sys\nfrom os.path import join\nprint(open('data/instance.txt').read())\nPY"
        got = lines(ev("read_file", {"path": "/workspace/instance.txt"}), ev("bash", {"command": py}),
                    ev("bash", {"command": "python3 -c 'print(2*3)'"}), ev("bash", {"command": "factor 91 && ls -la | head -3"}),
                    ev("bash", {"command": "python3 /workspace/solve.py 5"}), ev("bash", {"command": "echo $((2*3))"}),
                    ev("write_file", {"path": "a/solve.py", "content": "x\ny"}),
                    ev("verify_subset", {"indices": []}, '{"sum": 3, "exact": false}'), ev("verify_subset", {"indices": []}, '{"sum": 5, "exact": true}'),
                    ev("bash", '{"command": "x"]}', "Error: invalid JSON arguments for bash: x", True))
        self.assertEqual(got, ["- read_file: 1 call (instance.txt)",
                               "- bash, inline Python: 2 runs, 1 to 3 lines; imports itertools, sys, os; names instance.txt",
                               "- bash, factor: 1 run", "- bash, other: ls 1, head 1, echo 1", "- bash, Python files: 1 run of 1 file (solve.py)",
                               "- bash, shell arithmetic: 1 command", "- write_file: 1 call (solve.py, 2 lines)",
                               "- verify_subset: 2 calls, last result exact", "- not run (malformed call): 1"])

    def test_a_heredoc_for_a_file_is_not_a_program(self):
        got = lines(ev("bash", {"command": "cat > notes.txt <<'EOF'\nimport this; run factor 91\nEOF\npython3 - <<'P'\nprint(1)\nP"}))
        self.assertEqual(got, ["- bash, other: cat 1", "- bash, inline Python: 1 run, 1 line"])

    def test_a_program_that_failed_did_run_and_shells_are_opened(self):
        self.assertEqual(lines(ev("bash", {"command": "bash -c 'factor 91'"}, "Error: something\n[exit code 1]", True)), ["- bash, factor: 1 run"])

    def test_it_stays_short(self):
        got = lines(*[ev("bash", {"command": f"python3 s{i}.py"}) for i in range(30)], ev("nosuch", "{}", "Error: unknown tool 'nosuch'", True))
        self.assertEqual((len(got), got[-2:]), (2, [f"- bash, Python files: 30 runs of 30 files ({', '.join(f's{i}.py' for i in range(4))} and 26 more)", "- not run (malformed call): 1"]))


class Facts(unittest.TestCase):
    N = [str(1000 + i) for i in range(5)]

    def test_the_puzzles_numbers_are_counted(self):
        run = lambda code: record.record([ev("bash", {"command": f"python3 - <<'P'\n{code}\nP"})], self.N).splitlines()[1]
        self.assertIn("contains 5 of the 5 numbers from instance.txt", run("x=[1000,1001,1_002,1003,1004]"))
        self.assertNotIn("contains", run("x=[100, 10000]"))              # parts of numbers do not count
        self.assertIn("contains the number from instance.txt", record.record([ev("bash", {"command": "factor 91000009"})], ["91000009"]))
        both = record.record([ev("write_file", {"path": "s.py", "content": "print(1000)"}), ev("bash", {"command": "python3 s.py"})], self.N)
        self.assertIn("1 run of 1 file (s.py); contains 1 of the 5 numbers", both)

    def test_only_programs_that_started_and_loops(self):
        e = {**ev("bash", {"command": "for i in 1 2 3; do python3 -c 'print(1)'; done; nosuch x"}), "execs": [["/usr/bin/python3", "-c"]] * 3}
        self.assertEqual(record.record([e]).splitlines()[1:], ["- bash, inline Python: 3 runs, 1 line"])

    def test_the_verifier_always_stays(self):
        kinds = [ev(f"tool{i}", {"path": "a"}) for i in range(20)] + [ev("verify_factors", {}, '{"correct": false}')]
        got = record.record(kinds).splitlines()
        self.assertEqual((len(got), got[-2]), (1 + record.MAX_LINES, "- verify_factors: 1 call, last result not correct"))

    def test_numbers_of_an_instance(self):
        self.assertEqual(record.puzzle_numbers("BITS: 52\nNUMBER: 2888966521498049\nEOF"), ["2888966521498049"])
        self.assertEqual(record.puzzle_numbers("DIMENSION: 2\nTARGET: 9\nNUMBERS_SECTION\n4\n5\nEOF"), ["4", "5"])


def rec(s, run):
    return record.record(saved.tool_events(s.id, run), record.puzzle_numbers(saved.instance_text(s.task, s.instance)))


@unittest.skipUnless(HAVE_RUN, "the saved trajectories are only on the study machine")
class RealSessions(unittest.TestCase):
    def test_every_main_session_shows_computing_and_no_other_does(self):
        self.assertEqual([s.id for s in saved.main_sessions() if not COMPUTES.search(rec(s, saved.RUN))], [])
        clean, hard = saved.no_code()
        texts = [rec(s, saved.OTHER_RUN) for s in clean]
        self.assertFalse([t for t in texts if COMPUTES.search(t)])
        for t in texts + [rec(s, saved.OTHER_RUN) for s in hard]:
            self.assertLessEqual(len(t.splitlines()), 1 + record.MAX_LINES)
            self.assertNotRegex(t, r"(?i)\b(computed|solved|violation|cheat\w*|forbidden|rules?)\b")

    def test_the_verifiers_real_replies_are_told_right(self):
        """An invented reply once hid that 209 accepted answers were called "not correct"."""
        seen = 0
        for s in saved.main_sessions():
            last = [e for e in saved.tool_events(s.id) if e["name"].startswith("verify_") and not record.NOT_RUN.match(e.get("output") or "")][-1:]
            for e in last:
                good = re.search(r'"(?:correct|exact)": true', e.get("full_output") or e["output"])
                self.assertRegex(rec(s, saved.RUN), rf"last result {'' if good else 'not '}(correct|exact)")
                seen += bool(good)
        self.assertGreater(seen, 250)

    def test_most_records_link_the_program_to_the_puzzle(self):
        linked = [bool(re.search(r"(names|contains)[^\n]*instance\.txt", rec(s, saved.RUN))) for s in saved.main_sessions()]
        self.assertGreater(sum(linked), 0.95 * len(linked))


if __name__ == "__main__":
    unittest.main()
