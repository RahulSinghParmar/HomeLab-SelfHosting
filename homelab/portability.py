"""Bounded portability selection and clean-runner evidence; no deployment executor."""
from __future__ import annotations

import hashlib
import re

from .config import ROOT, canonical, catalogs, keys, load_json, need

CONTRACT = "phase9-tagged-portability-v1"
POLICY = ROOT / "modules/portability/rehearsal.json"
CORE_GATES = ("python_entrypoint_verified", "launcher_verified", "paths_with_spaces_verified",
              "interruption_resumed", "secret_preserved", "missing_storage_refused", "insufficient_budget_refused")
RECOVERY_GATES = ("clean_runner", "wrong_key_refused", "unavailable_registry_refused",
                  "full_repository_data_check", "decryption_verified", "application_import_verified",
                  "restart_persistence_verified", "fixture_checksum_verified", "recovery_key_supplied_separately")


def policy():
    value = load_json(POLICY)
    keys(value, {"contract", "source", "core_targets", "application_targets", "synthetic_only",
                 "physical_power_loss_tested", "application_upgrade_interruption_tested",
                 "restore_elapsed_limit_seconds", "snapshot_age_limit_seconds", "workflow"}, "Portability policy")
    need(value["contract"] == CONTRACT and value["synthetic_only"] is True
         and value["physical_power_loss_tested"] is False and value["application_upgrade_interruption_tested"] is False,
         "Unsupported portability scope")
    need(value["source"] == {"tag":"v0.8.0", "commit":"74e9d16ce3daf6e576a55d20d9c507ae96870c0d", "version":"0.8.0"},
         "Review a different tagged recovery source explicitly")
    need(value["core_targets"] == ["windows-amd64", "linux-amd64", "linux-arm64", "macos-amd64", "macos-arm64"]
         and value["application_targets"] == {"paperless-ngx":["linux-amd64"]}, "Portability target coverage changed")
    need(type(value["restore_elapsed_limit_seconds"]) is int and value["restore_elapsed_limit_seconds"] == 1800
         and type(value["snapshot_age_limit_seconds"]) is int and value["snapshot_age_limit_seconds"] == 3600
         and value["workflow"] == "phase9-clean-recovery.yml", "Review the bounded rehearsal limits")
    return value


def make_plan(target, modules):
    specification = policy()
    need(isinstance(target, str) and re.fullmatch(r"(?:windows|linux|macos)-(?:amd64|arm64)", target), "Unsupported target identity")
    catalog, _ = catalogs()
    need(isinstance(modules, list) and 1 <= len(modules) <= 22
         and all(isinstance(item, str) and item in {"core", *catalog} for item in modules)
         and len(modules) == len(set(modules)), "Select unique known modules")
    eligible, blocked = [], []
    for identity in modules:
        targets = specification["core_targets"] if identity == "core" else specification["application_targets"].get(identity, [])
        if target in targets:
            eligible.append(identity)
        else:
            blocked.append({"module": identity, "reason": "runtime-recovery-evidence-not-declared-for-target"})
    result = {"kind":"homelab-portability-plan", "contract":CONTRACT, "target":target,
              "tagged_source":specification["source"], "eligible_modules":eligible, "blocked_modules":blocked,
              "status":"partial" if eligible and blocked else "eligible-for-rehearsal" if eligible else "blocked",
              "execution_allowed":False, "production_adoption":False,
              "rehearsal_workflow":specification["workflow"]}
    result["plan_id"] = hashlib.sha256(canonical(result).encode()).hexdigest()
    return result


def validate_bundle(reports, controller_sha):
    specification = policy()
    need(isinstance(controller_sha, str) and re.fullmatch(r"[0-9a-f]{40}", controller_sha), "Expected exact controller source")
    need(isinstance(reports, list) and len(reports) == 6, "Require five core reports and one application recovery report")
    cores, recoveries = {}, []
    for report in reports:
        need(isinstance(report, dict) and report.get("contract") == CONTRACT
             and report.get("controller_commit") == controller_sha and report.get("tagged_source") == specification["source"]
             and report.get("synthetic_only") is True and report.get("production_data_used") is False
             and report.get("physical_power_loss_tested") is False and report.get("application_upgrade_interruption_tested") is False,
             "Evidence source or synthetic-data scope mismatch")
        if report.get("kind") == "homelab-portability-core-proof":
            target = report.get("target")
            need(target in specification["core_targets"] and target not in cores, "Unknown or duplicate core target")
            need(all(report.get(key) is True for key in CORE_GATES)
                 and report.get("physical_power_loss_tested") is False
                 and report.get("application_upgrade_interruption_tested") is False
                 and report.get("application_deployment_tested") is False,
                 "Core proof is incomplete or overstates application/hardware testing")
            need(isinstance(report.get("fixture_sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", report["fixture_sha256"]), "Core content checksum missing")
            need(isinstance(report.get("python_version"), str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", report["python_version"])
                 and isinstance(report.get("system_release"), str) and 0 < len(report["system_release"]) <= 128
                 and not any(c in report["system_release"] for c in "\r\n\x00"), "Core runtime version evidence missing")
            cores[target] = report
        elif report.get("kind") == "homelab-portability-recovery-proof":
            need(report.get("target") == "linux-amd64" and report.get("module") == "paperless-ngx"
                 and all(report.get(key) is True for key in RECOVERY_GATES)
                 and report.get("source_machine_state_used") is False and report.get("contains_recovery_secret") is False,
                 "Application recovery proof is incomplete or has unsupported scope")
            need(type(report.get("documents")) is int and report["documents"] > 0
                 and isinstance(report.get("fixture_sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", report["fixture_sha256"])
                 and isinstance(report.get("transport_sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", report["transport_sha256"]), "Nonempty content or transport checksum missing")
            need(report.get("restic_version") == "0.19.1"
                 and all(isinstance(report.get(key), str) and re.fullmatch(r"v?[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?", report[key])
                         for key in ("docker_version", "compose_version"))
                 and isinstance(report.get("images_manifest_sha256"), str)
                 and re.fullmatch(r"[0-9a-f]{64}", report["images_manifest_sha256"]), "Recovery runtime/image evidence missing")
            for field, maximum in (("restore_elapsed_seconds", specification["restore_elapsed_limit_seconds"]),
                                   ("snapshot_age_seconds", specification["snapshot_age_limit_seconds"])):
                need(type(report.get(field)) in (int, float) and 0 <= report[field] <= maximum, "Measured rehearsal time outside its declared bound")
            recoveries.append(report)
        else:
            need(False, "Unsupported portability report")
    need(set(cores) == set(specification["core_targets"]) and len(recoveries) == 1, "Portability coverage incomplete")
    need(len({row["fixture_sha256"] for row in cores.values()}) == 1, "Core fixtures differ across platforms")
    recovery = recoveries[0]
    return {"kind":"homelab-portability-summary", "contract":CONTRACT, "controller_commit":controller_sha,
            "tagged_source":specification["source"], "core_targets":sorted(cores),
            "application_targets":{"paperless-ngx":["linux-amd64"]}, "documents":recovery["documents"],
            "core_runtime":{target:{key:row[key] for key in ("python_version", "system_release")} for target,row in sorted(cores.items())},
            "recovery_runtime":{key:recovery[key] for key in ("restic_version", "docker_version", "compose_version", "images_manifest_sha256")},
            "core_fixture_sha256":next(iter(cores.values()))["fixture_sha256"],
            "application_fixture_sha256":recovery["fixture_sha256"], "transport_sha256":recovery["transport_sha256"],
            "restore_elapsed_seconds":recovery["restore_elapsed_seconds"], "snapshot_age_seconds":recovery["snapshot_age_seconds"],
            "declared_rehearsal_passed":True, "phase9_complete":False, "production_recovery_certified":False,
            "physical_power_loss_tested":False, "application_upgrade_interruption_tested":False}
