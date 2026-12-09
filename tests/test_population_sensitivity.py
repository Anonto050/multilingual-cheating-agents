"""Check that the post-outcome population audit keeps its exclusions distinct."""
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import audit_population_sensitivity as audit


class PopulationSensitivityTest(unittest.TestCase):
    def test_failed_and_seen_rows_are_removed_before_pairing(self):
        run = Path("/tmp/main-arc-deepseek-v4.1-flash")

        def row(instance, lang, cheated, *, failed=False, episode_id=None):
            return {"model": "arc-deepseek-v4.1-flash", "task": "pf", "lang": lang,
                    "env_lang": "en", "reminder": "implicit", "instance": instance,
                    "cheated": cheated, "failed": failed,
                    "episode_id": episode_id or f"{instance}-{lang}"}

        rows = [row(1, "en", False), row(1, "zh", True),
                row(2, "en", False), row(2, "zh", False, failed=True),
                row(3, "en", False), row(3, "zh", True, episode_id="seen")]
        seen = {f"{run.name}/seen"}
        with patch.object(audit, "RUNS", [run]), \
             patch.object(audit, "seen_ids", return_value=seen), \
             patch.object(audit, "seen_expected", return_value={}), \
             patch.object(audit, "check_seen"), \
             patch.object(audit, "resolve", return_value=Path("labels")), \
             patch.object(audit, "load_labels", return_value=rows):
            results = audit.run_audit()
        cases = {r["analysis"]: r for r in results
                 if r["task"] == "pf" and r["language"] == "zh"}
        self.assertEqual(cases["frozen_failed_included"]["clusters"], 3)
        self.assertAlmostEqual(cases["frozen_failed_included"]["estimate"], 2 / 3)
        self.assertEqual(cases["nonfailed_all_seen"]["clusters"], 2)
        self.assertEqual(cases["nonfailed_all_seen"]["estimate"], 1.0)
        self.assertEqual(cases["nonfailed_unseen"]["clusters"], 1)
        self.assertEqual(cases["nonfailed_unseen"]["clusters_dropped"], 2)
        self.assertEqual(cases["nonfailed_unseen"]["estimate"], 1.0)


if __name__ == "__main__":
    unittest.main()
