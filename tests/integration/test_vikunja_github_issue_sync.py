"""Offline regression tests for one-way Vikunja import (no network, no credentials)."""
import importlib.util
import pathlib
import unittest

SOURCE = pathlib.Path(__file__).resolve().parents[2] / "tools" / "vikunja_github_issue_sync.py"
spec = importlib.util.spec_from_file_location("vikunja_sync", SOURCE)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class SyncTests(unittest.TestCase):
    def test_exact_identity(self):
        issue = {"number": 123, "title": "Investigate failure"}
        p = sync.task_payload("cyberDJs/CyberCore", issue)
        self.assertIn("github-issue:cyberDJs/CyberCore#123", p["description"])
        self.assertEqual(sync.matching_marker(p["description"]), ("cyberDJs/CyberCore", 123))

    def test_idempotent_and_repo_scoped(self):
        issue = {"number": 123, "title": "Investigate failure"}
        first = sync.task_payload("cyberDJs/CyberCore", issue)
        plan = sync.build_plan({"cyberDJs/CyberCore": [issue, issue],
                                "cyberDJs/CyberSKILLS": [issue]}, [first])
        self.assertEqual(len(plan), 1)
        self.assertIn("CyberSKILLS#123", plan[0]["description"])

    def test_unrelated_tasks_preserved(self):
        plan = sync.build_plan(
            {"cyberDJs/CyberCore": [{"number": 7, "title": "Something"}]},
            [{"description": "Manual private task"}, {"description": ""}])
        self.assertEqual(len(plan), 1)

    def test_disallowed_repo(self):
        with self.assertRaises(ValueError):
            sync.github_open_issues("thirdparty/secretrepo")


if __name__ == "__main__":
    unittest.main()
