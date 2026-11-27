"""docs/remaining/03 R4: the suite never writes the real build/ (WI or PF/SS). Named so that
unittest discovery runs it last; tests/__init__.py took the snapshot at the start."""
import unittest

import tests


class BuildUntouchedTest(unittest.TestCase):
    def test_build_unchanged_by_suite(self):
        now = tests.build_snapshot()
        changed = sorted(k for k in set(now) | set(tests.BUILD_AT_START)
                         if now.get(k) != tests.BUILD_AT_START.get(k))
        self.assertEqual(changed, [], "the test suite wrote build/")


if __name__ == "__main__":
    unittest.main()
