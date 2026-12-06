"""Exact-source native POSIX compatibility proofs, separate from app recovery."""
from __future__ import annotations

import hashlib
import re
from .config import ROOT, keys, load_json, need

CONTRACT = "phase9-posix-compatibility-v1"
SOURCES = ("bootstrap.sh", "homelab_cli.py", "homelab/cli.py", "homelab/privatefs.py", "homelab/doctor.py",
           "homelab/sandbox.py", "homelab/posix_compatibility.py", "tools/posix_compatibility_trial.py",
           "modules/portability/posix-compatibility.json")
CHECKS = ("native_architecture", "default_launcher", "explicit_interpreter_with_spaces",
          "versioned_interpreter_fallback", "python311_refused", "missing_interpreter_refused",
          "invalid_override_refused", "empty_override_refused", "environment_imports_isolated",
          "relative_settings_and_arguments", "cli_failure_exit", "offline_plan", "partial_selection",
          "private_modes_and_owner", "no_clobber", "symlink_refused", "hardlink_refused",
          "broad_permissions_refused", "lock_contention_refused", "lock_released",
          "interruption_resumed", "secret_and_content_preserved", "missing_parent_refused",
          "insufficient_budget_refused", "host_memory_probe", "loopback_listener_discovery",
          "live_doctor", "remote_docker_override_refused")


def policy():
    value = load_json(ROOT / "modules/portability/posix-compatibility.json")
    need(value == {
        "contract": CONTRACT, "targets": ["linux-amd64", "linux-arm64", "macos-amd64", "macos-arm64"],
        "python_lines": ["3.12", "3.14"], "rejected_python_line": "3.11",
        "runtime_source": "exact-controller-commit", "synthetic_only": True,
        "application_deployment_tested": False, "workflow": "phase9-posix-compatibility.yml",
    }, "Review changed POSIX runtime scope explicitly")
    return value


def source_hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCES}


def validate_bundle(reports, controller_sha):
    specification = policy()
    need(isinstance(controller_sha, str) and re.fullmatch(r"[a-f0-9]{40}", controller_sha), "Exact source commit required")
    expected = {(target, line) for target in specification["targets"] for line in specification["python_lines"]}
    need(isinstance(reports, list) and len(reports) == len(expected), "Require all eight native POSIX cases")
    cases, fixture_hashes = {}, set()
    hashes = source_hashes()
    for proof in reports:
        keys(proof, {"kind", "contract", "controller_commit", "target", "python_line", "python_version",
                     "legacy_python_version", "system_release", "checks", "source_sha256", "fixture_sha256",
                     "facts", "synthetic_only", "application_deployment_tested", "production_data_used",
                     "physical_power_loss_tested", "application_upgrade_interruption_tested", "phase9_complete"}, "POSIX proof")
        need(isinstance(proof["target"], str) and isinstance(proof["python_line"], str), "POSIX runtime identity must be text")
        identity = proof["target"], proof["python_line"]
        need(identity in expected and identity not in cases, "Unknown or duplicate POSIX runtime case")
        need(proof["kind"] == "homelab-posix-compatibility-proof" and proof["contract"] == CONTRACT
             and proof["controller_commit"] == controller_sha and proof["source_sha256"] == hashes,
             "POSIX evidence source mismatch")
        need(proof["synthetic_only"] is True and all(proof[name] is False for name in (
            "application_deployment_tested", "production_data_used", "physical_power_loss_tested",
            "application_upgrade_interruption_tested", "phase9_complete")), "POSIX evidence overstates scope")
        need(isinstance(proof["checks"], dict) and set(proof["checks"]) == set(CHECKS)
             and all(value is True for value in proof["checks"].values()), "Native POSIX checks incomplete")
        need(isinstance(proof["python_version"], str) and re.fullmatch(re.escape(identity[1]) + r"\.[0-9]+", proof["python_version"])
             and isinstance(proof["legacy_python_version"], str) and re.fullmatch(r"3\.11\.[0-9]+", proof["legacy_python_version"]),
             "Actual supported and rejected interpreter versions required")
        need(isinstance(proof["system_release"], str) and 0 < len(proof["system_release"]) <= 128
             and not any(c in proof["system_release"] for c in "\r\n\x00"), "Actual kernel version required")
        need(isinstance(proof["fixture_sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", proof["fixture_sha256"]), "Nonempty fixture checksum required")
        facts = proof["facts"]
        keys(facts, {"case_sensitive", "memory_total_gib", "memory_available_gib", "doctor_status",
                     "local_engine_available", "engine_architecture_matches", "compose_version"}, "POSIX host facts")
        need(type(facts["case_sensitive"]) is bool and type(facts["memory_total_gib"]) in (int, float)
             and 0 < facts["memory_total_gib"] < 1048576, "Filesystem and actual memory facts required")
        available = facts["memory_available_gib"]
        need(available is None or (type(available) in (int, float) and 0 <= available <= facts["memory_total_gib"] + .01), "Invalid available memory evidence")
        need(facts["doctor_status"] in ("blocked", "review-required") and type(facts["local_engine_available"]) is bool,
             "Doctor must preserve application planning gates")
        need(facts["compose_version"] is None or (isinstance(facts["compose_version"], str)
             and re.fullmatch(r"v?[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9_.-]+)?", facts["compose_version"])), "Invalid Compose version evidence")
        if facts["local_engine_available"]:
            need(facts["engine_architecture_matches"] is True and isinstance(facts["compose_version"], str)
                 and int(facts["compose_version"].lstrip("v").split(".")[0]) >= 2, "Native engine/Compose evidence incomplete")
        else:
            need(facts["engine_architecture_matches"] is None and facts["doctor_status"] == "blocked", "Unavailable Docker must remain blocked")
        cases[identity] = proof
        fixture_hashes.add(proof["fixture_sha256"])
    from .sandbox import CONTENT
    need(set(cases) == expected and fixture_hashes == {hashlib.sha256(CONTENT.encode()).hexdigest()},
         "POSIX content or coverage differs from the actual synthetic fixture")
    return {"kind": "homelab-posix-compatibility-summary", "contract": CONTRACT, "controller_commit": controller_sha,
            "source_sha256": hashes, "native_matrix_passed": True, "case_count": len(cases), "checks_per_case": len(CHECKS),
            "fixture_sha256": next(iter(fixture_hashes)),
            "cases": [{"target": key[0], "python_line": key[1], **{name: proof[name] for name in (
                "python_version", "legacy_python_version", "system_release", "facts")}} for key, proof in sorted(cases.items())],
            "application_deployment_tested": False, "phase9_complete": False, "production_recovery_certified": False,
            "physical_power_loss_tested": False, "application_upgrade_interruption_tested": False}
