import unittest

from duplicate_push import covered_by_pull_request


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.repo = "owner/game"
        self.ref = "fix/steps"
        self.head = "a" * 40
        self.base = "b" * 40
        self.merge = "c" * 40
        self.pr = {
            "number": 17, "state": "open", "merge_commit_sha": self.merge,
            "head": {"sha": self.head, "ref": self.ref, "repo": {"full_name": self.repo}},
            "base": {"sha": self.base},
        }
        self.run = {
            "id": 29, "head_sha": self.head, "event": "pull_request", "status": "in_progress", "conclusion": None,
            "pull_requests": [{"number": 17, "base": {"sha": self.base}}],
        }
        self.routes = {
            "pulls": [self.pr], "git/commits/" + self.head: {"tree": {"sha": "same"}},
            "git/commits/" + self.merge: {"tree": {"sha": "same"}, "parents": [{"sha": self.base}, {"sha": self.head}]},
            "actions/runs/29/jobs": {"jobs": [{"name": "CI integration commit " + self.merge, "conclusion": "success"}]},
            "actions/workflows/ci.yml/runs": {"workflow_runs": [self.run]},
        }

    def check(self):
        return covered_by_pull_request(self.repo, self.ref, self.head, lambda path, **params: self.routes[path])

    def test_running_identical_pr_covers_push(self):
        self.assertTrue(self.check())

    def test_completed_failing_pr_still_owns_its_required_checks(self):
        self.run.update(status="completed", conclusion="failure")
        self.assertTrue(self.check())

    def test_standalone_and_conflicting_branch_keep_all_checks(self):
        self.routes["pulls"] = []
        self.assertFalse(self.check())
        self.routes["pulls"] = [dict(self.pr, merge_commit_sha=None)]
        self.assertFalse(self.check())

    def test_different_tree_or_base_keeps_all_checks(self):
        self.routes["git/commits/" + self.merge]["tree"]["sha"] = "integration"
        self.assertFalse(self.check())
        self.routes["git/commits/" + self.merge]["tree"]["sha"] = "same"
        # GitHub may update the PR link to the new base after the run. Its
        # recorded checkout remains the old synthetic merge.
        self.routes["actions/runs/29/jobs"]["jobs"][0]["name"] = "CI integration commit old"
        self.assertFalse(self.check())

    def test_missing_canceled_and_unrelated_runs_keep_all_checks(self):
        self.run.update(status="completed", conclusion="cancelled")
        self.assertFalse(self.check())
        self.run.update(status="in_progress", pull_requests=[{"number": 19, "base": {"sha": self.base}}])
        self.assertFalse(self.check())
        self.routes["actions/workflows/ci.yml/runs"] = {"workflow_runs": []}
        self.assertFalse(self.check())

    def test_reserved_exact_checkout_owns_gate_while_pr_is_active(self):
        proof = self.routes["actions/runs/29/jobs"]["jobs"][0]
        proof.update(conclusion=None, status="queued")
        self.assertTrue(self.check())
        self.run.update(status="completed", conclusion="cancelled")
        self.assertFalse(self.check())
        self.run.update(status="in_progress", conclusion=None)
        proof.update(status="completed", conclusion="failure")
        self.assertFalse(self.check())

    def test_unverified_checkout_keeps_push_checks(self):
        self.routes["actions/runs/29/jobs"]["jobs"][0]["conclusion"] = None
        self.assertFalse(self.check())
        self.routes["actions/runs/29/jobs"]["jobs"] = []
        self.assertFalse(self.check())

    def test_reused_branch_name_from_another_repo_is_independent(self):
        self.pr["head"]["repo"]["full_name"] = "fork/game"
        self.assertFalse(self.check())
