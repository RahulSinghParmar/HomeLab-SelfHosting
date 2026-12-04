"""Portability scope, provenance, nonempty content and honest fault-test bounds."""
import contextlib
import copy
import io
import math
import unittest
from unittest import mock

from homelab import portability as module
from homelab.cli import main
from homelab.config import ConfigError, ROOT

SHA = "a" * 40


def evidence():
    specification = module.policy()
    reports = []
    for target in specification["core_targets"]:
        reports.append({"kind":"homelab-portability-core-proof", "contract":module.CONTRACT,
                        "controller_commit":SHA, "tagged_source":specification["source"], "target":target,
                        "synthetic_only":True, "production_data_used":False,
                        **{name:True for name in module.CORE_GATES}, "fixture_sha256":"b"*64,
                        "physical_power_loss_tested":False, "application_upgrade_interruption_tested":False,
                        "application_deployment_tested":False, "python_version":"3.12.0", "system_release":"fixture"})
    reports.append({"kind":"homelab-portability-recovery-proof", "contract":module.CONTRACT,
                    "controller_commit":SHA, "tagged_source":specification["source"], "target":"linux-amd64",
                    "module":"paperless-ngx", "synthetic_only":True, "production_data_used":False,
                    **{name:True for name in module.RECOVERY_GATES}, "source_machine_state_used":False,
                    "contains_recovery_secret":False, "documents":1, "fixture_sha256":"c"*64,
                    "transport_sha256":"d"*64, "restore_elapsed_seconds":123.4, "snapshot_age_seconds":60.0})
    reports[-1].update(physical_power_loss_tested=False, application_upgrade_interruption_tested=False)
    reports[-1].update(restic_version="0.19.1", docker_version="29.0.0", compose_version="v2.40.0", images_manifest_sha256="e"*64)
    return reports


class PortabilityTests(unittest.TestCase):
    def test_core_plans_cover_only_declared_platforms_without_execution(self):
        for target in module.policy()["core_targets"]:
            plan = module.make_plan(target, ["core"])
            self.assertEqual(plan, module.make_plan(target, ["core"]))
            self.assertEqual(plan["eligible_modules"], ["core"])
            self.assertFalse(plan["execution_allowed"])
            self.assertFalse(plan["production_adoption"])
        self.assertEqual(module.make_plan("windows-arm64", ["core"])["status"], "blocked")

    def test_unsupported_optional_application_does_not_break_supported_core(self):
        plan = module.make_plan("macos-arm64", ["core", "paperless-ngx", "coolify"])
        self.assertEqual(plan["status"], "partial")
        self.assertEqual(plan["eligible_modules"], ["core"])
        self.assertEqual([row["module"] for row in plan["blocked_modules"]], ["paperless-ngx", "coolify"])
        self.assertEqual(module.make_plan("linux-amd64", ["core", "paperless-ngx"])["blocked_modules"], [])

    def test_invalid_unknown_duplicate_selections_and_targets_are_refused(self):
        for target, modules in (("linux-amd64", ["invented"]), ("linux-amd64", ["core", "core"]),
                                ("linux-amd64", []), ("../linux", ["core"]), ("windows-amd64", [True])):
            with self.assertRaises(ConfigError):
                module.make_plan(target, modules)

    def test_complete_evidence_does_not_claim_phase_or_production_completion(self):
        reports = evidence()
        before = copy.deepcopy(reports)
        result = module.validate_bundle(reports, SHA)
        self.assertEqual(reports, before)
        self.assertTrue(result["declared_rehearsal_passed"])
        self.assertFalse(result["phase9_complete"])
        self.assertFalse(result["production_recovery_certified"])
        self.assertFalse(result["physical_power_loss_tested"])

    def test_missing_duplicate_and_unsupported_target_reports_are_refused(self):
        for kind in ("missing", "duplicate", "target"):
            reports = evidence()
            if kind == "missing": reports.pop()
            elif kind == "duplicate": reports[1] = copy.deepcopy(reports[0])
            else: reports[0]["target"] = "windows-arm64"
            with self.assertRaises(ConfigError):
                module.validate_bundle(reports, SHA)

    def test_mixed_controller_release_and_production_claims_are_refused(self):
        for edit in ({"controller_commit":"e"*40}, {"tagged_source":{}},
                     {"production_data_used":True}, {"synthetic_only":False}, {"application_deployment_tested":True}):
            reports = evidence()
            reports[0].update(edit)
            with self.assertRaises(ConfigError):
                module.validate_bundle(reports, SHA)

    def test_each_actual_core_fault_gate_is_required(self):
        for field in module.CORE_GATES:
            reports = evidence()
            reports[0][field] = False
            with self.assertRaises(ConfigError, msg=field):
                module.validate_bundle(reports, SHA)

    def test_each_application_recovery_gate_is_required(self):
        for field in module.RECOVERY_GATES:
            reports = evidence()
            reports[-1][field] = False
            with self.assertRaises(ConfigError, msg=field):
                module.validate_bundle(reports, SHA)

    def test_empty_content_bad_checksums_secrets_and_nonindependent_recovery_fail(self):
        for edit in ({"documents":0}, {"documents":True}, {"fixture_sha256":"invalid"},
                     {"transport_sha256":"invalid"}, {"contains_recovery_secret":True},
                     {"source_machine_state_used":True}, {"target":"macos-arm64"}):
            reports = evidence()
            reports[-1].update(edit)
            with self.assertRaises(ConfigError):
                module.validate_bundle(reports, SHA)

    def test_timing_bounds_reject_unknown_nonfinite_negative_and_excessive_values(self):
        for value in (None, True, -1, 99999, math.inf, math.nan):
            for field in ("restore_elapsed_seconds", "snapshot_age_seconds"):
                reports = evidence()
                reports[-1][field] = value
                with self.assertRaises(ConfigError):
                    module.validate_bundle(reports, SHA)

    def test_core_content_must_match_across_platforms(self):
        reports = evidence()
        reports[0]["fixture_sha256"] = "e"*64
        with self.assertRaises(ConfigError):
            module.validate_bundle(reports, SHA)

    def test_cli_keeps_partial_selection_usable_and_wholly_blocked_selection_nonzero(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["portability", "plan", "--target", "macos-arm64", "--modules", "core", "paperless-ngx"]), 0)
            self.assertEqual(main(["portability", "plan", "--target", "windows-arm64"]), 2)

    def test_workflow_separates_source_artifact_and_key_and_pins_both_checkouts(self):
        workflow = (ROOT / ".github/workflows/phase9-clean-recovery.yml").read_text()
        self.assertIn("secrets.PAPERLESS_DR_TEST_PASSWORD", workflow)
        self.assertIn("ref: " + module.policy()["source"]["commit"], workflow)
        self.assertIn("needs: prepare-encrypted", workflow)
        self.assertIn("needs: [core-portability, recover-clean]", workflow)
        self.assertNotIn("secrets: inherit", workflow)
        self.assertNotIn("pull_request_target", workflow)
        self.assertIn("persist-credentials: false", workflow)

    def test_application_worker_refuses_a_local_or_self_hosted_machine(self):
        from tools import portability_trial as worker
        with mock.patch.dict(worker.os.environ, {}, clear=True), self.assertRaises(ValueError):
            worker.require_hosted_linux()


if __name__ == "__main__":
    unittest.main()
