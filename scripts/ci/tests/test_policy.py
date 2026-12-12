import subprocess
import unittest

from gate import failures
from impact import JOBS, event_diff, select


class ImpactTests(unittest.TestCase):
    def test_every_pr_runs_api_and_application_even_for_docs(self):
        plan = select(["docs/notes.md"], require_api=True)
        self.assertTrue(plan["jobs"]["backend"])
        self.assertTrue(plan["jobs"]["application"])

    def test_frontend_does_not_build_models(self):
        plan = select(["src/frontend-app/my-app/src/App.tsx"])
        self.assertEqual([key for key, value in plan["jobs"].items() if value], ["frontend", "application"])
        self.assertEqual(plan["images"], [])

    def test_backend_shared_environment_rebuilds_all_targets(self):
        plan = select(["src/module-api/uv.lock"])
        self.assertTrue(plan["jobs"]["backend"])
        self.assertTrue(plan["jobs"]["frontend"])
        self.assertEqual(len(plan["images"]), 4)

    def test_bff_and_identity_changes_require_application(self):
        for path in ("src/firebase-bff/app.py", "tests/ms4/identity.py", "infrastructure/firebase/firestore.rules"):
            plan = select([path])
            self.assertTrue(plan["jobs"]["backend"])
            self.assertTrue(plan["jobs"]["application"])

    def test_breed_and_collector_tests_are_selected(self):
        for path in ("src/model-training/breed_identification/predict.py", "containers/e2e/breed-env/uv.lock"):
            self.assertTrue(select([path])["jobs"]["breed-model"])
        for path in (
            "src/data-collector/fetch_public.py",
            "src/data-collector/tests/test_collector.py",
            "src/common/austin_artifacts.py",
        ):
            plan = select([path])
            self.assertTrue(plan["jobs"]["austin-model"])
            self.assertTrue(plan["jobs"]["backend"])

    def test_austin_upstream_includes_downstream(self):
        plan = select(["src/data-processor/austin_los/clean.py"])
        self.assertTrue(plan["jobs"]["backend"])
        self.assertTrue(plan["jobs"]["austin-model"])
        self.assertEqual(plan["images"], ["austin"])

    def test_docs_and_contract_have_different_effects(self):
        self.assertFalse(any(select(["docs/notes.md"])["jobs"].values()))
        self.assertTrue(select(["docs/ms4/backend_api_contract.md"])["jobs"]["backend"])

    def test_monitoring_evidence_does_not_skip_executable_changes(self):
        screenshot = "ops/monitoring/evidence/alert-rehearsal-firing.png"
        self.assertFalse(any(select([screenshot])["jobs"].values()))
        self.assertTrue(all(select([screenshot], full=True)["jobs"].values()))
        for path in (
            "ops/monitoring/policy.json",
            "ops/monitoring/test_configure.py",
            "ops/monitoring/evidence/check.py",
        ):
            with self.subTest(path=path):
                plan = select([screenshot, path])
                self.assertTrue(plan["jobs"]["backend"])
                self.assertTrue(plan["jobs"]["application"])

    def test_shared_and_unknown_paths_run_everything(self):
        for path in ("compose.yaml", ".github/workflows/m4-ci.yml", "src/new-component/app.py"):
            with self.subTest(path=path):
                self.assertTrue(all(select([path])["jobs"].values()))

    def test_multiple_paths_union_dependencies(self):
        plan = select(["src/model-deploy/adoption_prediction/predict.py", "src/frontend-app/my-app/src/App.tsx"])
        self.assertTrue(plan["jobs"]["frontend"])
        self.assertEqual(plan["training"], [])
        self.assertEqual(plan["images"], [])

    def test_final_push_and_pr_force_full(self):
        self.assertTrue(event_diff("push", {}, "refs/heads/milestone4")[1])
        self.assertTrue(event_diff("pull_request", {"pull_request": {"base": {"ref": "milestone4"}}}, "")[1])
        self.assertTrue(event_diff("workflow_dispatch", {}, "")[1])
        self.assertTrue(event_diff("merge_group", {}, "")[1])

    def test_new_branch_and_unavailable_diff_force_full(self):
        self.assertTrue(event_diff("push", {"before": "0" * 40, "after": "a" * 40}, "")[1])

        def failed(*args, **kwargs):
            raise subprocess.CalledProcessError(128, "git")

        self.assertTrue(event_diff("push", {"before": "abc", "after": "def"}, "", failed)[1])

    def test_every_pr_runs_all_containers_even_for_feature_branch_or_docs(self):
        def no_diff(*args, **kwargs):
            raise AssertionError("PR requirements must not depend on changed paths")

        event = {"pull_request": {"base": {"ref": "feature", "sha": "base"}, "head": {"sha": "head"}}}
        paths, full, _ = event_diff("pull_request", event, "", no_diff)
        plan = select(paths, full=full)
        self.assertTrue(all(plan["jobs"].values()))
        self.assertEqual(set(plan["images"]), {"gateway", "breed", "pawpularity", "austin"})

    def test_milestone5_push_runs_full_suite_before_main_integration(self):
        self.assertTrue(event_diff("push", {}, "refs/heads/milestone5")[1])


class GateTests(unittest.TestCase):
    def test_required_failure_cancel_skip_and_missing_all_fail(self):
        expected = {job: True for job in JOBS}
        for status in ("failure", "cancelled", "skipped", "missing"):
            results = {job: {"result": "success"} for job in (*JOBS, "policy", "changes")}
            results["backend"] = {"result": status}
            self.assertTrue(failures(expected, results))

    def test_planned_skip_passes_but_policy_failure_does_not(self):
        expected = {job: False for job in JOBS}
        results = {job: {"result": "skipped"} for job in JOBS}
        results.update({job: {"result": "success"} for job in ("policy", "changes")})
        self.assertEqual(failures(expected, results), [])
        results["policy"]["result"] = "failure"
        self.assertTrue(failures(expected, results))

    def test_bad_plan_fails_closed(self):
        self.assertTrue(failures({}, {}))


if __name__ == "__main__":
    unittest.main()
