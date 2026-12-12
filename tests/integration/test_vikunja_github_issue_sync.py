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

    def test_description_has_real_line_breaks(self):
        value = sync.task_payload("cyberDJs/CyberCore", {"number": 7, "title": "test"})
        self.assertIn("\n\n<!-- github-issue:", value["description"])
        self.assertNotIn("\\\\n", value["description"])

    def test_vikunja_empty_project_is_safe(self):
        import unittest.mock
        with unittest.mock.patch.object(sync, "fetch_json", return_value={"items": [], "total_pages": 0}):
            self.assertEqual(sync.list_project_tasks("https://tasks.cyberdjs.org", 4, "placeholder"), [])

    def test_paginated_tasks_and_no_silent_fallback(self):
        import unittest.mock
        pages = [
            {"items": [{"id": 1, "description": "First"}], "total_pages": 2},
            {"items": [{"id": 2, "description": "Second"}], "total_pages": 2},
        ]
        with unittest.mock.patch.object(sync, "fetch_json", side_effect=pages) as fetch:
            items = sync.list_project_tasks("https://tasks.cyberdjs.org", 4, "placeholder")
            self.assertEqual(len(items), 2)
            self.assertEqual(fetch.call_count, 2)
        with unittest.mock.patch.object(sync, "fetch_json", return_value=[]):
            with self.assertRaises(ValueError):
                sync.list_project_tasks("https://tasks.cyberdjs.org", 4, "placeholder")

    def test_create_uses_v2_post(self):
        import unittest.mock
        from io import BytesIO
        fake = unittest.mock.MagicMock()
        fake.__enter__.return_value = BytesIO(b'{"id":7}')
        with unittest.mock.patch.object(sync.urllib.request, "urlopen", return_value=fake) as open_:
            sync.create_vikunja_task("https://tasks.cyberdjs.org", 4, "fake", {"title":"test"})
            req = open_.call_args.args[0]
            self.assertEqual(req.get_method(), "POST")
            self.assertEqual(req.full_url, "https://tasks.cyberdjs.org/api/v2/projects/4/tasks")

    def test_api_create_is_not_triggered_in_dry_run(self):
        import unittest.mock
        with (unittest.mock.patch.object(sync, "github_open_issues", return_value=[]),
              unittest.mock.patch.object(sync, "create_vikunja_task") as create):
            sync.main(["--project-id", "4"])
            create.assert_not_called()

    def test_disallowed_repo(self):
        with self.assertRaises(ValueError):
            sync.github_open_issues("thirdparty/secretrepo")


if __name__ == "__main__":
    unittest.main()
