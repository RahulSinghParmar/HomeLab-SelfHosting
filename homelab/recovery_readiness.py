"""Evidence-backed Phase 9 review; unavailable hardware never becomes a pass."""
from __future__ import annotations

import hashlib
import json
import platform
import re
from pathlib import Path
from .config import ROOT, keys, load_json, need

CONTRACT = "phase9-recovery-review-v1"
FAULT_CHECKS = ("ownership_verified", "immutable_source", "healthy_nonempty_baseline", "backup_verified",
                "corrupt_dump_refused", "corrupt_file_preserved", "mismatched_images_refused", "missing_backup_refused",
                "occupied_target_refused", "postgres_durability_enabled", "database_sigkill_observed",
                "postgres_crash_recovery_observed", "uncommitted_transaction_lost", "committed_transaction_preserved",
                "document_preserved_after_crash", "application_sigkill_observed", "application_recovered_after_crash",
                "interrupted_restore_recorded", "interrupted_restore_resume_refused", "fresh_root_restore_verified",
                "recovered_restart_verified", "restored_volumes_distinct")


def policy():
    value = load_json(ROOT / "modules/portability/readiness.json")
    keys(value, {"contract", "application_source", "image_manifest_sha256", "baseline_assets", "unverified_gates",
                 "fault_workflow", "synthetic_only", "owner_hardware_evidence_available"}, "Phase 9 review policy")
    need(value["contract"] == CONTRACT and value["synthetic_only"] is True
         and value["owner_hardware_evidence_available"] is False, "Owner hardware evidence requires an explicit implemented review")
    need(value["application_source"] == {"tag":"v0.10.0-alpha.3", "commit":"b71a9554b6591e2265f579d393693fbe207492e4"}
         and value["image_manifest_sha256"] == "03d0b1f7ac9efc42176a7889d09df2eb340a901e75a621e9e8ad84fd491612ca",
         "Review a changed application source/runtime explicitly")
    need(value["fault_workflow"] == "phase9-failure-recovery.yml" and value["unverified_gates"] == [
        "fresh-windows-desktop-content-restore-and-reboot", "macos-docker-application-recovery",
        "linux-arm64-application-recovery", "interrupted-database-upgrade-and-rollback",
        "physical-power-loss-and-replaced-drive-identity"], "Unverified acceptance gates cannot be silently removed")
    need(set(value["baseline_assets"]) == {"posix-compatibility-summary.json", "portability-summary.json",
         "phase9-compatibility-evidence.json", "windows-bootstrap-summary.json"}
         and all(isinstance(item,str) and re.fullmatch(r"[a-f0-9]{64}",item) for item in value["baseline_assets"].values()),
         "Locked published baseline assets required")
    return value


def load_baseline(root: Path):
    specification = policy()
    need(root.is_absolute() and root.is_dir(), "Select the downloaded public baseline directory")
    result = {}
    for name, expected in specification["baseline_assets"].items():
        path = root / name
        need(path.is_file() and not path.is_symlink() and path.stat().st_size <= 1000000, "Missing or invalid baseline asset")
        payload = path.read_bytes()
        need(hashlib.sha256(payload).hexdigest() == expected, "Published baseline SHA256 mismatch")
        result[name] = json.loads(payload)
    return result


def validate_fault_proof(proof, controller_sha):
    specification = policy()
    keys(proof, {"kind", "contract", "controller_commit", "application_source", "image_manifest_sha256", "target",
                 "checks", "documents", "fixture_sha256", "elapsed_seconds", "synthetic_only", "production_data_used",
                 "physical_power_loss_tested", "database_upgrade_interruption_tested", "same_runner_independent_root",
                 "phase9_complete"}, "Failure-recovery proof")
    need(isinstance(controller_sha,str) and re.fullmatch(r"[a-f0-9]{40}",controller_sha)
         and proof["controller_commit"] == controller_sha and proof["contract"] == CONTRACT
         and proof["kind"] == "homelab-failure-recovery-proof", "Failure proof controller mismatch")
    need(proof["application_source"] == specification["application_source"]
         and proof["image_manifest_sha256"] == specification["image_manifest_sha256"]
         and proof["target"] == "linux-amd64", "Unreviewed failure-test source or target")
    need(isinstance(proof["checks"],dict) and set(proof["checks"]) == set(FAULT_CHECKS)
         and all(value is True for value in proof["checks"].values()), "Incomplete actual failure tests")
    need(type(proof["documents"]) is int and proof["documents"] > 0
         and isinstance(proof["fixture_sha256"],str) and re.fullmatch(r"[a-f0-9]{64}",proof["fixture_sha256"])
         and type(proof["elapsed_seconds"]) in (int,float) and 0 < proof["elapsed_seconds"] <= 1800,
         "Nonempty content and bounded actual elapsed time required")
    need(proof["synthetic_only"] is True and proof["same_runner_independent_root"] is True
         and all(proof[name] is False for name in ("production_data_used", "physical_power_loss_tested",
                      "database_upgrade_interruption_tested", "phase9_complete")), "Failure proof overstates physical/migration testing")
    return proof


def hardware_snapshot():
    from .doctor import diagnose
    report = diagnose()
    statuses = {row["name"]: row["status"] for row in report["checks"]}
    ready = all(statuses.get(name) == "pass" for name in ("platform", "architecture", "python", "memory-probe",
                   "docker-context", "docker-engine", "docker-architecture", "compose"))
    return {"kind":"homelab-hardware-compatibility-snapshot", "contract":CONTRACT,
            "status":"review-required" if ready else "blocked",
            "kernel_release":platform.release(), "facts":report["facts"], "checks":report["checks"],
            "local_runtime_prerequisites_observed":ready, "execution_allowed":False,
            "gpu_workload_tested":False, "storage_identity_verified":False, "mutations_performed":False,
            "production_recovery_certified":False, "phase9_complete":False}


def assess(baseline_root, fault_proof, controller_sha):
    baseline = load_baseline(Path(baseline_root))
    failure = validate_fault_proof(fault_proof, controller_sha)
    specification = policy()
    native = baseline["posix-compatibility-summary.json"]
    recovery = baseline["portability-summary.json"]
    windows = baseline["windows-bootstrap-summary.json"]
    rows = []
    for target in ("windows-amd64", "linux-amd64", "linux-arm64", "macos-amd64", "macos-arm64"):
        rows.append({"target":target, "role":"core-cli-and-private-filesystem", "status":"validated",
                     "evidence_release":"v0.10.0-alpha.3", "scope":"declared hosted/reference core checks only"})
    rows += [
        {"target":"windows-amd64", "role":"private-python-bootstrap", "status":"validated", "evidence_release":"v0.10.0-alpha.2"},
        {"target":"linux-amd64", "role":"paperless-independent-encrypted-recovery", "status":"validated",
         "application_source":recovery["tagged_source"], "documents":recovery["documents"]},
        {"target":"linux-amd64", "role":"paperless-process-crash-and-restore-guards", "status":"validated",
         "application_source":failure["application_source"], "scope":"same-runner independent-root restore; no power-loss or migration certification"},
    ]
    for target in ("windows-amd64", "linux-arm64", "macos-amd64", "macos-arm64"):
        rows.append({"target":target,"role":"fresh-machine-application-recovery","status":"unverified","execution_allowed":False})
    return {"kind":"homelab-phase9-readiness-review", "contract":CONTRACT, "controller_commit":controller_sha,
            "status":"incomplete", "available_automated_checks_passed":True,
            "baseline_asset_sha256":specification["baseline_assets"],
            "baseline_sources":{"native":native["controller_commit"],"recovery":recovery["controller_commit"],
                                "windows_bootstrap":windows["controller_commit"]},
            "failure_checks_passed":len(FAULT_CHECKS), "support_matrix":rows,
            "blocking_gates":[{"id":name,"status":"unverified"} for name in specification["unverified_gates"]],
            "phase9_complete":False, "ready_for_phase10":False, "production_recovery_certified":False,
            "automatic_waivers_accepted":False}
