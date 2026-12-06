"""Evidence gates; actual POSIX behavior runs in the separate native workflow."""
import copy
import hashlib
import math
import contextlib
import io
import json
import tempfile
from pathlib import Path
import unittest
from unittest import mock
from homelab import posix_compatibility as module
from homelab.config import ConfigError, ROOT
from homelab.sandbox import CONTENT


def evidence():
    reports = []
    for target in module.policy()["targets"]:
        for line in module.policy()["python_lines"]:
            linux = target.startswith("linux-")
            reports.append({"kind": "homelab-posix-compatibility-proof", "contract": module.CONTRACT,
                "controller_commit": "a" * 40, "target": target, "python_line": line,
                "python_version": line + ".0", "legacy_python_version": "3.11.0", "system_release": "fixture",
                "checks": dict.fromkeys(module.CHECKS, True), "source_sha256": module.source_hashes(),
                "fixture_sha256": hashlib.sha256(CONTENT.encode()).hexdigest(),
                "synthetic_only": True, "application_deployment_tested": False, "production_data_used": False,
                "physical_power_loss_tested": False, "application_upgrade_interruption_tested": False, "phase9_complete": False,
                "facts": {"case_sensitive": linux, "memory_total_gib": 8.0, "memory_available_gib": 4.0 if linux else None,
                          "doctor_status": "review-required" if linux else "blocked", "local_engine_available": linux,
                          "engine_architecture_matches": True if linux else None, "compose_version": "2.40.0" if linux else None}})
    return reports


class PosixCompatibilityTests(unittest.TestCase):
    def test_cli_routes_native_reports_and_refuses_overwrite(self):
        from homelab.cli import main
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary).resolve() # macOS may expose its temp directory through /var -> /private/var.
            for index, proof in enumerate(evidence()):
                folder = base / str(index); folder.mkdir()
                (folder / 'posix-proof.json').write_text(json.dumps(proof))
            output = base / 'summary.json'
            arguments = ['portability', 'verify-posix', '--reports', str(base), '--controller-sha', 'a'*40, '--output', str(output)]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(arguments), 0)
                before = output.read_bytes()
                self.assertEqual(main(arguments), 2)
            self.assertEqual(output.read_bytes(), before)
            self.assertFalse(json.loads(before)['phase9_complete'])

    def test_complete_native_scope_preserves_application_and_phase_gates(self):
        reports = evidence()
        before = copy.deepcopy(reports)
        summary = module.validate_bundle(reports, "a" * 40)
        self.assertEqual(reports, before)
        self.assertEqual(summary["case_count"], 8)
        self.assertEqual(summary["checks_per_case"], 28)
        self.assertTrue(summary["native_matrix_passed"])
        self.assertFalse(summary["phase9_complete"])
        self.assertFalse(summary["application_deployment_tested"])
        self.assertFalse(summary["production_recovery_certified"])
        self.assertIsNone(summary["cases"][-1]["facts"]["memory_available_gib"])

    def test_missing_duplicate_or_unsupported_cases_cannot_pass(self):
        for kind in ("missing", "duplicate", "unknown", "wrong-type"):
            reports = evidence()
            if kind == "missing": reports.pop()
            elif kind == "duplicate": reports[-1] = copy.deepcopy(reports[0])
            else: reports[0]["target"] = [] if kind == "wrong-type" else "windows-amd64"
            with self.assertRaises(ConfigError): module.validate_bundle(reports, "a" * 40)

    def test_every_runtime_check_must_be_true_boolean(self):
        for name in module.CHECKS:
            for value in (False, 1, "true", None):
                reports = evidence()
                reports[0]["checks"][name] = value
                with self.assertRaises(ConfigError, msg=name): module.validate_bundle(reports, "a" * 40)

    def test_wrong_source_versions_content_or_scope_fail(self):
        for edit in ({"controller_commit": "b"*40}, {"source_sha256": {}}, {"python_version": "3.11.0"},
                     {"legacy_python_version": "3.12.0"}, {"fixture_sha256": "f"*64},
                     {"application_deployment_tested": True}, {"production_data_used": True}, {"phase9_complete": True}):
            reports = evidence(); reports[0].update(edit)
            with self.assertRaises(ConfigError): module.validate_bundle(reports, "a" * 40)

    def test_bad_host_facts_and_assumed_engine_cannot_pass(self):
        for edit in ({"memory_total_gib": 0}, {"memory_total_gib": math.nan}, {"case_sensitive": "yes"},
                     {"memory_available_gib": 99}, {"local_engine_available": "yes"},
                     {"engine_architecture_matches": False}, {"compose_version": {}}, {"compose_version": "1.0.0"},
                     {"local_engine_available": False, "engine_architecture_matches": None, "doctor_status": "review-required"}):
            reports = evidence(); reports[0]["facts"].update(edit)
            with self.assertRaises(ConfigError): module.validate_bundle(reports, "a" * 40)

    def test_changed_source_hash_cannot_be_relabelled_as_current(self):
        reports = evidence(); reports[0]["source_sha256"]["bootstrap.sh"] = "f"*64
        with self.assertRaises(ConfigError): module.validate_bundle(reports, "a"*40)

    def test_native_worker_refuses_this_windows_or_unattributed_host(self):
        from tools.posix_compatibility_trial import require_hosted_posix, TrialError
        with mock.patch.dict("os.environ", {}, clear=True), self.assertRaises(TrialError): require_hosted_posix()

    def test_workflow_requires_all_native_architectures_without_production_keys(self):
        workflow = (ROOT / ".github/workflows/phase9-posix-compatibility.yml").read_text()
        for value in ("ubuntu-24.04-arm", "macos-15-intel", "macos-15", "python: ['3.12', '3.14']",
                      "python-version: '3.11'", "needs: native", "persist-credentials: false", "contents: read"):
            self.assertIn(value, workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertNotIn("sudo ", workflow)


if __name__ == "__main__": unittest.main()
