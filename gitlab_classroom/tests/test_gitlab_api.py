"""ensure_job_hook: webhook джобов студенческого проекта -> функция оценок."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from gitlab_classroom.gitlab_api import JOB_HOOK, GitLab  # noqa: E402

URL = "https://functions.yandexcloud.net/hook"


class FakeGitLab(GitLab):
    def __init__(self, hooks):
        super().__init__("https://git.example", "t")
        self.hooks, self.calls = hooks, []

    def get_all(self, path, **params):
        return [dict(h) for h in self.hooks]

    def post(self, path, json=None, **params):
        self.calls.append(("POST", path, json))
        self.hooks.append({"id": 7, **json})
        return self.hooks[-1]

    def put(self, path, json=None, **params):
        self.calls.append(("PUT", path, json))
        self.hooks[0].update(json)
        return self.hooks[0]


class JobHook(unittest.TestCase):
    def test_added_with_only_job_events(self):
        gl = FakeGitLab([])
        self.assertEqual(gl.ensure_job_hook(489, URL), "added")
        method, path, body = gl.calls[0]
        self.assertEqual((method, path), ("POST", "/projects/489/hooks"))
        self.assertEqual(body, {"url": URL, **JOB_HOOK})
        self.assertTrue(body["job_events"])
        self.assertFalse(body["push_events"] or body["merge_requests_events"] or body["pipeline_events"])

    def test_kept_when_in_place(self):
        gl = FakeGitLab([{"id": 3, **JOB_HOOK, "url": URL}])
        self.assertEqual(gl.ensure_job_hook(489, URL), "kept")
        self.assertEqual(gl.calls, [])

    def test_updated_when_drifted(self):
        gl = FakeGitLab([{"id": 3, **JOB_HOOK, "url": URL, "job_events": False, "push_events": True}])
        self.assertEqual(gl.ensure_job_hook(489, URL), "updated")
        self.assertEqual(gl.calls, [("PUT", "/projects/489/hooks/3", {"job_events": True, "push_events": False})])
        self.assertTrue(gl.hooks[0]["job_events"])


if __name__ == "__main__":
    unittest.main()
