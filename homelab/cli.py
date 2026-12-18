"""Application planning and separately gated synthetic-only execution."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .config import ConfigError, catalogs, load_json, validate_config
from .doctor import diagnose
from .io import write_private
from .planner import create_plan
from .wizard import configure


def display(value: dict, json_output: bool) -> None:
    if json_output:
        print(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True))
        return
    if value.get("kind") == "homelab-doctor":
        print("Doctor: " + value["status"] + " - deployment disabled")
        for check in value["checks"]:
            print(f"[{check['status'].upper()}] {check['name']}: {check['detail']}")
        return
    print("Review plan " + value["plan_id"][:16] + " - NO DEPLOYMENT")
    print("Services: " + ", ".join(row["id"] for row in value["services"]))
    print(f"Provisional allowance: {value['resources']['allowance_memory_mib']} MiB / {value['resources']['allowance_cpu_millicores'] / 1000:g} CPUs")
    print("Storage values redacted; configuration and catalog hashes bind this review to its inputs.")
    for port in value["ports"]:
        extent = str(port["first"]) if port["first"] == port["last"] else f"{port['first']}-{port['last']}"
        print(f"Proposed {port['key']}: {port['bind']}:{extent}/{port['protocol']}")
    for issue in value["issues"]:
        print("[BLOCK] " + issue["detail"])
    for warning in value["warnings"]:
        print("[REVIEW] " + warning)
    if "host_report" in value:
        display(value["host_report"], False)
    else:
        print("Host not checked. Use doctor --config or plan --check-host for live read-only checks.")


def main(arguments=None) -> int:
    parser = argparse.ArgumentParser(prog="homelab", description="Plan applications and run separately bounded module adapters.")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    start = sub.add_parser("start", help="Choose apps, review local plans and start confirmed projects")
    start.add_argument("--apps", help="Comma-separated app IDs. Omit for the interactive menu.")
    start.add_argument("--root", type=Path, help="New private folder outside Git")
    start.add_argument("--port", action="append", default=[], help="Override a local port with APP=NUMBER")
    start.add_argument("--plan-only", action="store_true", help="Check Docker and save plans without starting apps")
    start.add_argument("--resume", action="store_true", help="Use saved, unstarted plans with --apps and --root")
    listing = sub.add_parser("catalog", help="List local start options and separate module guides")
    listing.add_argument("--json", action="store_true")
    wizard = sub.add_parser("configure", help="Save settings through wizard or validated file input")
    wizard.add_argument("--output", type=Path, required=True)
    wizard.add_argument("--from", dest="source", type=Path, help="Validate/copy a settings example instead of running the wizard")
    validate = sub.add_parser("validate", help="Validate settings without probing the host")
    validate.add_argument("--config", type=Path, required=True)
    doctor = sub.add_parser("doctor", help="Read-only prerequisite checks, optionally against settings")
    doctor.add_argument("--config", type=Path)
    plan = sub.add_parser("plan", help="Create an offline deterministic review plan")
    plan.add_argument("--config", type=Path, required=True)
    plan.add_argument("--check-host", action="store_true", help="Attach a separate changing, read-only host report")
    for command in (doctor, plan):
        command.add_argument("--json", action="store_true")
        command.add_argument("--output", type=Path, help="Save redacted report outside Git; never overwrite")
    release = sub.add_parser('release', help='Assess production blockers or prepare tracked-source prerelease artifacts')
    release_actions = release.add_subparsers(dest='action', required=True)
    for verb in ('assess', 'package'):
        action = release_actions.add_parser(verb)
        action.add_argument('--recovery-review', type=Path, required=True, help='Published v0.10.0-rc.1 phase9-readiness.json')
        if verb == 'assess':
            action.add_argument('--output', type=Path, required=True)
        else:
            action.add_argument('--output-dir', type=Path, required=True)
    verification = release_actions.add_parser('verify-first-run')
    verification.add_argument('--reports', type=Path, required=True)
    verification.add_argument('--controller-sha', required=True)
    verification.add_argument('--output', type=Path, required=True)
    security_check = release_actions.add_parser('verify-security')
    security_check.add_argument('--reports', type=Path, required=True)
    security_check.add_argument('--controller-sha', required=True)
    security_check.add_argument('--output', type=Path, required=True)
    walkthrough_check = release_actions.add_parser('verify-walkthrough')
    walkthrough_check.add_argument('--report', type=Path, required=True)
    walkthrough_check.add_argument('--controller-sha', required=True)
    walkthrough_check.add_argument('--output', type=Path, required=True)
    private_directory = sub.add_parser('private-dir', help='Create one new owner-restricted directory outside Git')
    private_directory.add_argument('--path', type=Path, required=True)
    sandbox = sub.add_parser("sandbox", help="Synthetic local files only; no Docker or real applications")
    actions = sandbox.add_subparsers(dest="action", required=True)
    proposal = actions.add_parser("plan", help="Propose dedicated synthetic storage; save private plan")
    for name in ("root", "data-root", "backup-root", "output"):
        proposal.add_argument("--" + name, type=Path, required=True)
    for verb in ("apply", "status", "retire"):
        action = actions.add_parser(verb)
        action.add_argument("--plan", type=Path, required=True)
        if verb != "status":
            action.add_argument("--confirm", required=True, help="Exact full plan ID from the reviewed plan")
    glance = sub.add_parser("glance", help="Experimental isolated Glance deployment; no existing-state adoption")
    glance_actions = glance.add_subparsers(dest="action", required=True)
    glance_plan = glance_actions.add_parser("plan")
    glance_plan.add_argument("--root", type=Path, required=True)
    glance_plan.add_argument("--port", type=int, default=18081)
    glance_plan.add_argument("--output", type=Path, required=True)
    glance_plan.add_argument("--restore-config", type=Path)
    for verb in ("up", "status", "stop", "remove", "export"):
        action = glance_actions.add_parser(verb)
        action.add_argument("--plan", type=Path, required=True)
        if verb in ("up", "stop", "remove"):
            action.add_argument("--confirm", required=True)
        if verb == "export":
            action.add_argument("--output", type=Path, required=True)
    glance_layout = sub.add_parser("glance-layout", help="Render a certified reusable Glance layout; no deployment")
    layout_actions = glance_layout.add_subparsers(dest="action", required=True)
    layout_actions.add_parser("list")
    layout_render = layout_actions.add_parser("render")
    layout_render.add_argument("--profile", default="operations")
    layout_render.add_argument("--output", type=Path, required=True)
    glance_collector = sub.add_parser("glance-collector", help="Validate or sample privacy-filtered Glance host metrics")
    collector_actions = glance_collector.add_subparsers(dest="action", required=True)
    for verb in ("validate", "sample"):
        action = collector_actions.add_parser(verb)
        action.add_argument("--config", type=Path, required=True)
    kuma = sub.add_parser('kuma', help='Experimental isolated Kuma; no adoption of existing monitors')
    kuma_actions = kuma.add_subparsers(dest='action', required=True)
    kuma_plan = kuma_actions.add_parser('plan')
    kuma_plan.add_argument('--root', type=Path, required=True)
    kuma_plan.add_argument('--port', type=int, default=13001)
    kuma_plan.add_argument('--output', type=Path, required=True)
    kuma_plan.add_argument('--restore-backup', type=Path)
    kuma_validate_config = kuma_actions.add_parser('validate-config', help='Validate and redact desired monitor/notification state')
    kuma_validate_config.add_argument('--config', type=Path, required=True)
    for verb in ('apply-config', 'inspect-config', 'test-notifications'):
        action = kuma_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        action.add_argument('--config', type=Path, required=True)
        action.add_argument('--secrets', type=Path)
        if verb != 'inspect-config':
            action.add_argument('--confirm', required=True)
    for verb in ('up', 'status', 'stop', 'remove', 'seed', 'inspect-monitors', 'fixture-down', 'fixture-up', 'backup'):
        action = kuma_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb not in ('status', 'inspect-monitors'):
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    stirling = sub.add_parser('stirling', help='Experimental isolated Stirling-PDF; no existing-state adoption')
    stirling_actions = stirling.add_subparsers(dest='action', required=True)
    stirling_plan = stirling_actions.add_parser('plan')
    stirling_plan.add_argument('--root', type=Path, required=True)
    stirling_plan.add_argument('--port', type=int, default=19000)
    stirling_plan.add_argument('--output', type=Path, required=True)
    stirling_plan.add_argument('--restore-backup', type=Path)
    for verb in ('up', 'status', 'stop', 'remove', 'exercise', 'backup'):
        action = stirling_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb != 'status':
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    portainer = sub.add_parser('portainer', help='Experimental Portainer with isolated nested Docker control only')
    portainer_actions = portainer.add_subparsers(dest='action', required=True)
    portainer_plan = portainer_actions.add_parser('plan')
    portainer_plan.add_argument('--root', type=Path, required=True)
    portainer_plan.add_argument('--port', type=int, default=19443)
    portainer_plan.add_argument('--grant-docker-control', required=True,
                                help='Must be exactly isolated-engine-only')
    portainer_plan.add_argument('--output', type=Path, required=True)
    portainer_plan.add_argument('--restore-backup', type=Path)
    for verb in ('up', 'status', 'stop', 'remove', 'exercise', 'backup'):
        action = portainer_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb != 'status':
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    paperless = sub.add_parser('paperless', help='Experimental isolated Paperless-ngx with application-aware recovery')
    paperless_actions = paperless.add_subparsers(dest='action', required=True)
    paperless_plan = paperless_actions.add_parser('plan')
    paperless_plan.add_argument('--root', type=Path, required=True)
    paperless_plan.add_argument('--port', type=int, default=18010)
    paperless_plan.add_argument('--output', type=Path, required=True)
    paperless_plan.add_argument('--restore-backup', type=Path)
    for verb in ('up', 'status', 'stop', 'remove', 'exercise', 'backup'):
        action = paperless_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb != 'status':
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    affine = sub.add_parser('affine', help='Experimental isolated AFFiNE with application-aware recovery')
    affine_actions = affine.add_subparsers(dest='action', required=True)
    affine_plan = affine_actions.add_parser('plan')
    affine_plan.add_argument('--root', type=Path, required=True)
    affine_plan.add_argument('--port', type=int, default=18020)
    affine_plan.add_argument('--output', type=Path, required=True)
    affine_plan.add_argument('--restore-backup', type=Path)
    for verb in ('up', 'status', 'stop', 'remove', 'exercise', 'backup'):
        action = affine_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb != 'status':
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    nextcloud = sub.add_parser(
        'nextcloud', help='Experimental isolated Nextcloud with WebDAV and consistent recovery')
    nextcloud_actions = nextcloud.add_subparsers(dest='action', required=True)
    nextcloud_plan = nextcloud_actions.add_parser('plan')
    nextcloud_plan.add_argument('--root', type=Path, required=True)
    nextcloud_plan.add_argument('--port', type=int, default=18030)
    nextcloud_plan.add_argument('--output', type=Path, required=True)
    nextcloud_plan.add_argument('--restore-backup', type=Path)
    for verb in ('up', 'status', 'stop', 'remove', 'exercise', 'backup'):
        action = nextcloud_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb != 'status':
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    firefly = sub.add_parser(
        'firefly', help='Experimental isolated Firefly III with finance-aware recovery')
    firefly_actions = firefly.add_subparsers(dest='action', required=True)
    firefly_plan = firefly_actions.add_parser('plan')
    firefly_plan.add_argument('--root', type=Path, required=True)
    firefly_plan.add_argument('--port', type=int, default=18040)
    firefly_plan.add_argument('--output', type=Path, required=True)
    firefly_plan.add_argument('--restore-backup', type=Path)
    for verb in ('up', 'status', 'stop', 'remove', 'exercise', 'backup'):
        action = firefly_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb != 'status':
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    vaultwarden = sub.add_parser(
        'vaultwarden', help='Experimental isolated Vaultwarden with browser-verified recovery')
    vaultwarden_actions = vaultwarden.add_subparsers(dest='action', required=True)
    vaultwarden_plan = vaultwarden_actions.add_parser('plan')
    vaultwarden_plan.add_argument('--root', type=Path, required=True)
    vaultwarden_plan.add_argument('--port', type=int, default=18050)
    vaultwarden_plan.add_argument('--output', type=Path, required=True)
    vaultwarden_plan.add_argument('--restore-backup', type=Path)
    for verb in ('up', 'status', 'stop', 'remove', 'exercise', 'backup'):
        action = vaultwarden_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb != 'status':
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    karakeep = sub.add_parser(
        'karakeep', help='Experimental isolated Karakeep with search-rebuilt recovery')
    karakeep_actions = karakeep.add_subparsers(dest='action', required=True)
    karakeep_plan = karakeep_actions.add_parser('plan')
    karakeep_plan.add_argument('--root', type=Path, required=True)
    karakeep_plan.add_argument('--port', type=int, default=18060)
    karakeep_plan.add_argument('--output', type=Path, required=True)
    karakeep_plan.add_argument('--restore-backup', type=Path)
    for verb in ('up', 'status', 'stop', 'remove', 'exercise', 'backup'):
        action = karakeep_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb != 'status':
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    paperless_vault = sub.add_parser(
        'paperless-vault', help='Encrypted restic repository for verified Paperless recovery sets')
    vault_actions = paperless_vault.add_subparsers(dest='action', required=True)
    vault_keys = vault_actions.add_parser('key-create')
    vault_keys.add_argument('--password-file', type=Path, required=True)
    vault_keys.add_argument('--recovery-key-file', type=Path, required=True)
    vault_keys.add_argument('--confirm', required=True)
    vault_plan = vault_actions.add_parser('plan')
    vault_plan.add_argument('--state-root', type=Path, required=True)
    vault_plan.add_argument('--repository', type=Path, required=True)
    vault_plan.add_argument('--password-file', type=Path, required=True)
    vault_plan.add_argument('--recovery-key-file', type=Path, required=True)
    vault_plan.add_argument('--restic', type=Path, required=True)
    vault_plan.add_argument('--output', type=Path, required=True)
    snapshot_plan = vault_actions.add_parser('snapshot-plan')
    snapshot_plan.add_argument('--plan', type=Path, required=True)
    snapshot_plan.add_argument('--source', type=Path, required=True)
    snapshot_plan.add_argument('--output', type=Path, required=True)
    portable_manifest = vault_actions.add_parser('portable-manifest')
    portable_manifest.add_argument('--plan', type=Path, required=True)
    portable_manifest.add_argument('--snapshot-plan', type=Path, required=True)
    portable_manifest.add_argument('--snapshot-id', required=True)
    portable_manifest.add_argument('--output', type=Path, required=True)
    recovery_plan = vault_actions.add_parser('recovery-plan')
    recovery_plan.add_argument('--repository', type=Path, required=True)
    recovery_plan.add_argument('--recovery-key-file', type=Path, required=True)
    recovery_plan.add_argument('--restic', type=Path, required=True)
    recovery_plan.add_argument('--manifest', type=Path, required=True)
    recovery_plan.add_argument('--output', type=Path, required=True)
    off_host_restore = vault_actions.add_parser('recover-off-host')
    off_host_restore.add_argument('--plan', type=Path, required=True)
    off_host_restore.add_argument('--target', type=Path, required=True)
    off_host_restore.add_argument('--confirm', required=True)
    for verb in ('init', 'status', 'store', 'check', 'restore',
                 'retention-preview', 'retention-apply'):
        action = vault_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb not in ('status', 'retention-preview'):
            action.add_argument('--confirm', required=True)
        if verb in ('store', 'restore'):
            action.add_argument('--snapshot-plan', type=Path, required=True)
        if verb == 'restore':
            action.add_argument('--snapshot-id', required=True)
            action.add_argument('--target', type=Path, required=True)
    affine_vault = sub.add_parser(
        'affine-vault', help='Encrypted restic repository for verified AFFiNE recovery sets')
    affine_vault_actions = affine_vault.add_subparsers(dest='action', required=True)
    affine_vault_keys = affine_vault_actions.add_parser('key-create')
    affine_vault_keys.add_argument('--password-file', type=Path, required=True)
    affine_vault_keys.add_argument('--recovery-key-file', type=Path, required=True)
    affine_vault_keys.add_argument('--confirm', required=True)
    affine_vault_plan = affine_vault_actions.add_parser('plan')
    affine_vault_plan.add_argument('--state-root', type=Path, required=True)
    affine_vault_plan.add_argument('--repository', type=Path, required=True)
    affine_vault_plan.add_argument('--password-file', type=Path, required=True)
    affine_vault_plan.add_argument('--recovery-key-file', type=Path, required=True)
    affine_vault_plan.add_argument('--restic', type=Path, required=True)
    affine_vault_plan.add_argument('--output', type=Path, required=True)
    affine_snapshot_plan = affine_vault_actions.add_parser('snapshot-plan')
    affine_snapshot_plan.add_argument('--plan', type=Path, required=True)
    affine_snapshot_plan.add_argument('--source', type=Path, required=True)
    affine_snapshot_plan.add_argument('--output', type=Path, required=True)
    affine_portable_manifest = affine_vault_actions.add_parser('portable-manifest')
    affine_portable_manifest.add_argument('--plan', type=Path, required=True)
    affine_portable_manifest.add_argument('--snapshot-plan', type=Path, required=True)
    affine_portable_manifest.add_argument('--snapshot-id', required=True)
    affine_portable_manifest.add_argument('--output', type=Path, required=True)
    affine_recovery_plan = affine_vault_actions.add_parser('recovery-plan')
    affine_recovery_plan.add_argument('--repository', type=Path, required=True)
    affine_recovery_plan.add_argument('--recovery-key-file', type=Path, required=True)
    affine_recovery_plan.add_argument('--restic', type=Path, required=True)
    affine_recovery_plan.add_argument('--manifest', type=Path, required=True)
    affine_recovery_plan.add_argument('--output', type=Path, required=True)
    affine_off_host = affine_vault_actions.add_parser('recover-off-host')
    affine_off_host.add_argument('--plan', type=Path, required=True)
    affine_off_host.add_argument('--target', type=Path, required=True)
    affine_off_host.add_argument('--confirm', required=True)
    for verb in ('init', 'status', 'store', 'check', 'restore',
                 'retention-preview', 'retention-apply'):
        action = affine_vault_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb not in ('status', 'retention-preview'):
            action.add_argument('--confirm', required=True)
        if verb in ('store', 'restore'):
            action.add_argument('--snapshot-plan', type=Path, required=True)
        if verb == 'restore':
            action.add_argument('--snapshot-id', required=True)
            action.add_argument('--target', type=Path, required=True)
    nextcloud_vault = sub.add_parser(
        'nextcloud-vault', help='Encrypted restic repository for verified Nextcloud recovery sets')
    nextcloud_vault_actions = nextcloud_vault.add_subparsers(dest='action', required=True)
    nextcloud_vault_keys = nextcloud_vault_actions.add_parser('key-create')
    nextcloud_vault_keys.add_argument('--password-file', type=Path, required=True)
    nextcloud_vault_keys.add_argument('--recovery-key-file', type=Path, required=True)
    nextcloud_vault_keys.add_argument('--confirm', required=True)
    nextcloud_vault_plan = nextcloud_vault_actions.add_parser('plan')
    nextcloud_vault_plan.add_argument('--state-root', type=Path, required=True)
    nextcloud_vault_plan.add_argument('--repository', type=Path, required=True)
    nextcloud_vault_plan.add_argument('--password-file', type=Path, required=True)
    nextcloud_vault_plan.add_argument('--recovery-key-file', type=Path, required=True)
    nextcloud_vault_plan.add_argument('--restic', type=Path, required=True)
    nextcloud_vault_plan.add_argument('--output', type=Path, required=True)
    nextcloud_snapshot_plan = nextcloud_vault_actions.add_parser('snapshot-plan')
    nextcloud_snapshot_plan.add_argument('--plan', type=Path, required=True)
    nextcloud_snapshot_plan.add_argument('--source', type=Path, required=True)
    nextcloud_snapshot_plan.add_argument('--output', type=Path, required=True)
    nextcloud_portable_manifest = nextcloud_vault_actions.add_parser('portable-manifest')
    nextcloud_portable_manifest.add_argument('--plan', type=Path, required=True)
    nextcloud_portable_manifest.add_argument('--snapshot-plan', type=Path, required=True)
    nextcloud_portable_manifest.add_argument('--snapshot-id', required=True)
    nextcloud_portable_manifest.add_argument('--output', type=Path, required=True)
    nextcloud_recovery_plan = nextcloud_vault_actions.add_parser('recovery-plan')
    nextcloud_recovery_plan.add_argument('--repository', type=Path, required=True)
    nextcloud_recovery_plan.add_argument('--recovery-key-file', type=Path, required=True)
    nextcloud_recovery_plan.add_argument('--restic', type=Path, required=True)
    nextcloud_recovery_plan.add_argument('--manifest', type=Path, required=True)
    nextcloud_recovery_plan.add_argument('--output', type=Path, required=True)
    nextcloud_off_host = nextcloud_vault_actions.add_parser('recover-off-host')
    nextcloud_off_host.add_argument('--plan', type=Path, required=True)
    nextcloud_off_host.add_argument('--target', type=Path, required=True)
    nextcloud_off_host.add_argument('--confirm', required=True)
    for verb in ('init', 'status', 'store', 'check', 'restore',
                 'retention-preview', 'retention-apply'):
        action = nextcloud_vault_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb not in ('status', 'retention-preview'):
            action.add_argument('--confirm', required=True)
        if verb in ('store', 'restore'):
            action.add_argument('--snapshot-plan', type=Path, required=True)
        if verb == 'restore':
            action.add_argument('--snapshot-id', required=True)
            action.add_argument('--target', type=Path, required=True)
    firefly_vault = sub.add_parser(
        'firefly-vault', help='Encrypted restic repository for verified Firefly III recovery sets')
    firefly_vault_actions = firefly_vault.add_subparsers(dest='action', required=True)
    firefly_vault_keys = firefly_vault_actions.add_parser('key-create')
    firefly_vault_keys.add_argument('--password-file', type=Path, required=True)
    firefly_vault_keys.add_argument('--recovery-key-file', type=Path, required=True)
    firefly_vault_keys.add_argument('--confirm', required=True)
    firefly_vault_plan = firefly_vault_actions.add_parser('plan')
    firefly_vault_plan.add_argument('--state-root', type=Path, required=True)
    firefly_vault_plan.add_argument('--repository', type=Path, required=True)
    firefly_vault_plan.add_argument('--password-file', type=Path, required=True)
    firefly_vault_plan.add_argument('--recovery-key-file', type=Path, required=True)
    firefly_vault_plan.add_argument('--restic', type=Path, required=True)
    firefly_vault_plan.add_argument('--output', type=Path, required=True)
    firefly_snapshot_plan = firefly_vault_actions.add_parser('snapshot-plan')
    firefly_snapshot_plan.add_argument('--plan', type=Path, required=True)
    firefly_snapshot_plan.add_argument('--source', type=Path, required=True)
    firefly_snapshot_plan.add_argument('--output', type=Path, required=True)
    firefly_portable_manifest = firefly_vault_actions.add_parser('portable-manifest')
    firefly_portable_manifest.add_argument('--plan', type=Path, required=True)
    firefly_portable_manifest.add_argument('--snapshot-plan', type=Path, required=True)
    firefly_portable_manifest.add_argument('--snapshot-id', required=True)
    firefly_portable_manifest.add_argument('--output', type=Path, required=True)
    firefly_recovery_plan = firefly_vault_actions.add_parser('recovery-plan')
    firefly_recovery_plan.add_argument('--repository', type=Path, required=True)
    firefly_recovery_plan.add_argument('--recovery-key-file', type=Path, required=True)
    firefly_recovery_plan.add_argument('--restic', type=Path, required=True)
    firefly_recovery_plan.add_argument('--manifest', type=Path, required=True)
    firefly_recovery_plan.add_argument('--output', type=Path, required=True)
    firefly_off_host = firefly_vault_actions.add_parser('recover-off-host')
    firefly_off_host.add_argument('--plan', type=Path, required=True)
    firefly_off_host.add_argument('--target', type=Path, required=True)
    firefly_off_host.add_argument('--confirm', required=True)
    for verb in ('init', 'status', 'store', 'check', 'restore',
                 'retention-preview', 'retention-apply'):
        action = firefly_vault_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb not in ('status', 'retention-preview'):
            action.add_argument('--confirm', required=True)
        if verb in ('store', 'restore'):
            action.add_argument('--snapshot-plan', type=Path, required=True)
        if verb == 'restore':
            action.add_argument('--snapshot-id', required=True)
            action.add_argument('--target', type=Path, required=True)
    vaultwarden_vault = sub.add_parser(
        'vaultwarden-vault',
        help='Encrypted restic repository for verified Vaultwarden recovery sets')
    vaultwarden_vault_actions = vaultwarden_vault.add_subparsers(
        dest='action', required=True)
    vaultwarden_vault_keys = vaultwarden_vault_actions.add_parser('key-create')
    vaultwarden_vault_keys.add_argument('--password-file', type=Path, required=True)
    vaultwarden_vault_keys.add_argument('--recovery-key-file', type=Path, required=True)
    vaultwarden_vault_keys.add_argument('--confirm', required=True)
    vaultwarden_vault_plan = vaultwarden_vault_actions.add_parser('plan')
    vaultwarden_vault_plan.add_argument('--state-root', type=Path, required=True)
    vaultwarden_vault_plan.add_argument('--repository', type=Path, required=True)
    vaultwarden_vault_plan.add_argument('--password-file', type=Path, required=True)
    vaultwarden_vault_plan.add_argument('--recovery-key-file', type=Path, required=True)
    vaultwarden_vault_plan.add_argument('--restic', type=Path, required=True)
    vaultwarden_vault_plan.add_argument('--output', type=Path, required=True)
    vaultwarden_snapshot_plan = vaultwarden_vault_actions.add_parser('snapshot-plan')
    vaultwarden_snapshot_plan.add_argument('--plan', type=Path, required=True)
    vaultwarden_snapshot_plan.add_argument('--source', type=Path, required=True)
    vaultwarden_snapshot_plan.add_argument('--output', type=Path, required=True)
    vaultwarden_portable_manifest = vaultwarden_vault_actions.add_parser(
        'portable-manifest')
    vaultwarden_portable_manifest.add_argument('--plan', type=Path, required=True)
    vaultwarden_portable_manifest.add_argument('--snapshot-plan', type=Path, required=True)
    vaultwarden_portable_manifest.add_argument('--snapshot-id', required=True)
    vaultwarden_portable_manifest.add_argument('--output', type=Path, required=True)
    vaultwarden_recovery_plan = vaultwarden_vault_actions.add_parser('recovery-plan')
    vaultwarden_recovery_plan.add_argument('--repository', type=Path, required=True)
    vaultwarden_recovery_plan.add_argument('--recovery-key-file', type=Path, required=True)
    vaultwarden_recovery_plan.add_argument('--restic', type=Path, required=True)
    vaultwarden_recovery_plan.add_argument('--manifest', type=Path, required=True)
    vaultwarden_recovery_plan.add_argument('--output', type=Path, required=True)
    vaultwarden_off_host = vaultwarden_vault_actions.add_parser('recover-off-host')
    vaultwarden_off_host.add_argument('--plan', type=Path, required=True)
    vaultwarden_off_host.add_argument('--target', type=Path, required=True)
    vaultwarden_off_host.add_argument('--confirm', required=True)
    for verb in ('init', 'status', 'store', 'check', 'restore',
                 'retention-preview', 'retention-apply'):
        action = vaultwarden_vault_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb not in ('status', 'retention-preview'):
            action.add_argument('--confirm', required=True)
        if verb in ('store', 'restore'):
            action.add_argument('--snapshot-plan', type=Path, required=True)
        if verb == 'restore':
            action.add_argument('--snapshot-id', required=True)
            action.add_argument('--target', type=Path, required=True)
    karakeep_vault = sub.add_parser(
        'karakeep-vault',
        help='Encrypted restic repository for verified Karakeep recovery sets')
    karakeep_vault_actions = karakeep_vault.add_subparsers(
        dest='action', required=True)
    karakeep_vault_keys = karakeep_vault_actions.add_parser('key-create')
    karakeep_vault_keys.add_argument('--password-file', type=Path, required=True)
    karakeep_vault_keys.add_argument('--recovery-key-file', type=Path, required=True)
    karakeep_vault_keys.add_argument('--confirm', required=True)
    karakeep_vault_plan = karakeep_vault_actions.add_parser('plan')
    karakeep_vault_plan.add_argument('--state-root', type=Path, required=True)
    karakeep_vault_plan.add_argument('--repository', type=Path, required=True)
    karakeep_vault_plan.add_argument('--password-file', type=Path, required=True)
    karakeep_vault_plan.add_argument('--recovery-key-file', type=Path, required=True)
    karakeep_vault_plan.add_argument('--restic', type=Path, required=True)
    karakeep_vault_plan.add_argument('--output', type=Path, required=True)
    karakeep_snapshot_plan = karakeep_vault_actions.add_parser('snapshot-plan')
    karakeep_snapshot_plan.add_argument('--plan', type=Path, required=True)
    karakeep_snapshot_plan.add_argument('--source', type=Path, required=True)
    karakeep_snapshot_plan.add_argument('--output', type=Path, required=True)
    karakeep_portable_manifest = karakeep_vault_actions.add_parser(
        'portable-manifest')
    karakeep_portable_manifest.add_argument('--plan', type=Path, required=True)
    karakeep_portable_manifest.add_argument('--snapshot-plan', type=Path, required=True)
    karakeep_portable_manifest.add_argument('--snapshot-id', required=True)
    karakeep_portable_manifest.add_argument('--output', type=Path, required=True)
    karakeep_recovery_plan = karakeep_vault_actions.add_parser('recovery-plan')
    karakeep_recovery_plan.add_argument('--repository', type=Path, required=True)
    karakeep_recovery_plan.add_argument('--recovery-key-file', type=Path, required=True)
    karakeep_recovery_plan.add_argument('--restic', type=Path, required=True)
    karakeep_recovery_plan.add_argument('--manifest', type=Path, required=True)
    karakeep_recovery_plan.add_argument('--output', type=Path, required=True)
    karakeep_off_host = karakeep_vault_actions.add_parser('recover-off-host')
    karakeep_off_host.add_argument('--plan', type=Path, required=True)
    karakeep_off_host.add_argument('--target', type=Path, required=True)
    karakeep_off_host.add_argument('--confirm', required=True)
    for verb in ('init', 'status', 'store', 'check', 'restore',
                 'retention-preview', 'retention-apply'):
        action = karakeep_vault_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb not in ('status', 'retention-preview'):
            action.add_argument('--confirm', required=True)
        if verb in ('store', 'restore'):
            action.add_argument('--snapshot-plan', type=Path, required=True)
        if verb == 'restore':
            action.add_argument('--snapshot-id', required=True)
            action.add_argument('--target', type=Path, required=True)
    owner_backup = sub.add_parser(
        'owner-backup', help='Validate or plan disabled owner-operated Phase 5 backup policy')
    owner_backup_actions = owner_backup.add_subparsers(dest='action', required=True)
    owner_backup_validate = owner_backup_actions.add_parser('validate')
    owner_backup_validate.add_argument('--policy', type=Path, required=True)
    owner_backup_plan = owner_backup_actions.add_parser('plan')
    owner_backup_plan.add_argument('--policy', type=Path, required=True)
    owner_backup_plan.add_argument('--output', type=Path, required=True)
    media = sub.add_parser(
        'media', help='Phase 6 read-only media policy and acceleration capability review')
    media_actions = media.add_subparsers(dest='action', required=True)
    media_audit = media_actions.add_parser('audit')
    media_audit.add_argument('--output', type=Path)
    media_plan = media_actions.add_parser('plan')
    media_plan.add_argument('--policy', type=Path, required=True)
    media_plan.add_argument('--output', type=Path, required=True)
    media_management = sub.add_parser(
        'media-management',
        help='Plan selected media integrations or validate synthetic recovery evidence')
    media_management_actions = media_management.add_subparsers(
        dest='action', required=True)
    media_management_plan = media_management_actions.add_parser('plan')
    media_management_plan.add_argument('--selection', type=Path, required=True)
    media_management_plan.add_argument('--output', type=Path, required=True)
    media_management_compose = media_management_actions.add_parser('render-compose')
    media_management_compose.add_argument('--plan', type=Path, required=True)
    media_management_compose.add_argument('--output', type=Path, required=True)
    media_management_recovery = media_management_actions.add_parser(
        'validate-recovery')
    media_management_recovery.add_argument('--plan', type=Path, required=True)
    media_management_recovery.add_argument('--evidence', type=Path, required=True)
    jellyfin_acceleration = sub.add_parser(
        'jellyfin-acceleration',
        help='Audit native Jellyfin acceleration or validate a synthetic proof')
    jellyfin_acceleration_actions = jellyfin_acceleration.add_subparsers(
        dest='action', required=True)
    jellyfin_acceleration_audit = jellyfin_acceleration_actions.add_parser('audit')
    jellyfin_acceleration_audit.add_argument('--ffmpeg', type=Path, required=True)
    jellyfin_acceleration_audit.add_argument('--output', type=Path)
    jellyfin_acceleration_proof = jellyfin_acceleration_actions.add_parser(
        'validate-proof')
    jellyfin_acceleration_proof.add_argument('--evidence', type=Path, required=True)
    code_server = sub.add_parser(
        'code-server',
        help='Plan an architecture-aware code-server build or validate isolated evidence')
    code_server_actions = code_server.add_subparsers(dest='action', required=True)
    code_server_plan = code_server_actions.add_parser('plan')
    code_server_plan.add_argument('--selection', type=Path, required=True)
    code_server_plan.add_argument('--output', type=Path, required=True)
    code_server_compose = code_server_actions.add_parser('render-compose')
    code_server_compose.add_argument('--plan', type=Path, required=True)
    code_server_compose.add_argument('--output', type=Path, required=True)
    code_server_evidence = code_server_actions.add_parser('validate-evidence')
    code_server_evidence.add_argument('--plan', type=Path, required=True)
    code_server_evidence.add_argument('--evidence', type=Path, required=True)
    code_server_migration = sub.add_parser(
        'code-server-migration',
        help='Plan or validate a backup-gated code-server production migration')
    code_server_migration_actions = code_server_migration.add_subparsers(
        dest='action', required=True)
    code_server_migration_plan = code_server_migration_actions.add_parser('plan')
    code_server_migration_plan.add_argument('--policy', type=Path, required=True)
    code_server_migration_plan.add_argument('--output', type=Path, required=True)
    code_server_migration_evidence = code_server_migration_actions.add_parser(
        'validate-evidence')
    code_server_migration_evidence.add_argument('--plan', type=Path, required=True)
    code_server_migration_evidence.add_argument('--evidence', type=Path, required=True)
    matrix = sub.add_parser(
        'matrix',
        help='Plan an identity-safe Matrix core or validate isolated recovery evidence')
    matrix_actions = matrix.add_subparsers(dest='action', required=True)
    matrix_plan = matrix_actions.add_parser('plan')
    matrix_plan.add_argument('--selection', type=Path, required=True)
    matrix_plan.add_argument('--output', type=Path, required=True)
    matrix_compose = matrix_actions.add_parser('render-compose')
    matrix_compose.add_argument('--plan', type=Path, required=True)
    matrix_compose.add_argument('--output', type=Path, required=True)
    matrix_evidence = matrix_actions.add_parser('validate-evidence')
    matrix_evidence.add_argument('--plan', type=Path, required=True)
    matrix_evidence.add_argument('--evidence', type=Path, required=True)
    matrix_integration = sub.add_parser(
        'matrix-integration',
        help='Plan Matrix/Element integration or validate optional TURN evidence')
    matrix_integration_actions = matrix_integration.add_subparsers(
        dest='action', required=True)
    matrix_integration_plan = matrix_integration_actions.add_parser('plan')
    matrix_integration_plan.add_argument('--policy', type=Path, required=True)
    matrix_integration_plan.add_argument('--audit', type=Path, required=True)
    matrix_integration_plan.add_argument('--output', type=Path, required=True)
    matrix_integration_audit = matrix_integration_actions.add_parser(
        'validate-audit')
    matrix_integration_audit.add_argument('--audit', type=Path, required=True)
    matrix_integration_evidence = matrix_integration_actions.add_parser(
        'validate-evidence')
    matrix_integration_evidence.add_argument('--plan', type=Path, required=True)
    matrix_integration_evidence.add_argument(
        '--evidence', type=Path, required=True)
    coolify = sub.add_parser(
        'coolify',
        help='Audit an existing Coolify instance and plan without adopting generated resources')
    coolify_actions = coolify.add_subparsers(dest='action', required=True)
    coolify_audit = coolify_actions.add_parser('audit')
    coolify_audit.add_argument('--policy', type=Path, required=True)
    coolify_audit.add_argument('--output', type=Path)
    coolify_plan = coolify_actions.add_parser('plan')
    coolify_plan.add_argument('--policy', type=Path, required=True)
    coolify_plan.add_argument('--audit', type=Path, required=True)
    coolify_plan.add_argument('--output', type=Path, required=True)
    coolify_validate = coolify_actions.add_parser('validate-audit')
    coolify_validate.add_argument('--audit', type=Path, required=True)
    coolify_controller_audit = coolify_actions.add_parser('controller-audit')
    coolify_controller_audit.add_argument('--policy', type=Path, required=True)
    coolify_controller_audit.add_argument('--api-token-file', type=Path)
    coolify_controller_audit.add_argument('--output', type=Path, required=True)
    coolify_controller_validate = coolify_actions.add_parser(
        'validate-controller-audit')
    coolify_controller_validate.add_argument('--audit', type=Path, required=True)
    coolify_controller_plan = coolify_actions.add_parser('controller-plan')
    coolify_controller_plan.add_argument('--policy', type=Path, required=True)
    coolify_controller_plan.add_argument('--audit', type=Path, required=True)
    coolify_controller_plan.add_argument('--output', type=Path, required=True)
    remote_access = sub.add_parser(
        'remote-access', help='Read-only tunnel exposure mapping with private report output')
    remote_actions = remote_access.add_subparsers(dest='action', required=True)
    remote_audit = remote_actions.add_parser('audit')
    remote_audit.add_argument('--metrics-port', type=int, default=20241)
    remote_audit.add_argument('--probe-origins', action='store_true')
    remote_audit.add_argument('--probe-public', action='store_true')
    remote_audit.add_argument('--output', type=Path, required=True)
    remote_summary = remote_actions.add_parser('summary')
    remote_summary.add_argument('--report', type=Path, required=True)
    cloudflare_tunnel = sub.add_parser(
        'cloudflare-tunnel', help='Plan optional tunnel routes or render a secret-file connector; no provider writes')
    tunnel_actions = cloudflare_tunnel.add_subparsers(dest='action', required=True)
    tunnel_validate = tunnel_actions.add_parser('validate')
    tunnel_validate.add_argument('--settings', type=Path, required=True)
    tunnel_plan = tunnel_actions.add_parser('plan')
    tunnel_plan.add_argument('--settings', type=Path, required=True)
    tunnel_plan.add_argument('--output', type=Path, required=True)
    for verb in ('render-ingress', 'render-compose', 'verify', 'check-origins'):
        action = tunnel_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        action.add_argument('--output', type=Path, required=True)
        if verb == 'verify':
            action.add_argument('--metrics-port', type=int, default=20241)
    optional_integrations = sub.add_parser(
        'optional-integrations', help='Prepare opt-in VPN, SMTP and OAuth settings; no account writes or mail sending')
    optional_actions = optional_integrations.add_subparsers(dest='action', required=True)
    for verb in ('validate', 'plan'):
        action = optional_actions.add_parser(verb)
        action.add_argument('--settings', type=Path, required=True)
        if verb == 'plan':
            action.add_argument('--output', type=Path, required=True)
    for verb in ('render-handoff', 'vpn-audit', 'smtp-probe', 'oauth-check'):
        action = optional_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        action.add_argument('--output', type=Path, required=True)
        if verb == 'oauth-check':
            action.add_argument('--profile', required=True)
    portability = sub.add_parser('portability', help='Plan bounded tagged-source portability and validate clean-runner evidence')
    portability_actions = portability.add_subparsers(dest='action', required=True)
    action = portability_actions.add_parser('plan')
    action.add_argument('--target', required=True)
    action.add_argument('--modules', nargs='+', default=['core'])
    for verb in ('verify', 'verify-posix'):
        action = portability_actions.add_parser(verb)
        action.add_argument('--reports', type=Path, required=True)
        action.add_argument('--controller-sha', required=True)
        action.add_argument('--output', type=Path, required=True)
    action = portability_actions.add_parser('hardware')
    action.add_argument('--output', type=Path, required=True)
    action = portability_actions.add_parser('assess')
    action.add_argument('--baseline-root', type=Path, required=True)
    action.add_argument('--failure-proof', type=Path, required=True)
    action.add_argument('--controller-sha', required=True)
    action.add_argument('--output', type=Path, required=True)
    access_validation = sub.add_parser('access-validation', help='Validate selected anonymous boundaries, sockets and attributed external-client evidence')
    access_actions = access_validation.add_subparsers(dest='action', required=True)
    for verb in ('validate', 'plan'):
        action = access_actions.add_parser(verb)
        action.add_argument('--settings', type=Path, required=True)
        if verb == 'plan':
            action.add_argument('--output', type=Path, required=True)
    action = access_actions.add_parser('probe')
    action.add_argument('--plan', type=Path, required=True)
    action.add_argument('--challenge', required=True)
    action.add_argument('--source-sha', required=True)
    action.add_argument('--output', type=Path, required=True)
    action = access_actions.add_parser('assess')
    action.add_argument('--plan', type=Path, required=True)
    action.add_argument('--local-report', type=Path, required=True)
    action.add_argument('--owner-evidence', type=Path, required=True)
    action.add_argument('--external-run', type=int, required=True)
    action.add_argument('--source-sha', required=True)
    action.add_argument('--output', type=Path, required=True)
    native_lifecycle = sub.add_parser(
        'native-lifecycle',
        help='Audit Windows services, Glances, owner tasks and reboot recovery')
    native_actions = native_lifecycle.add_subparsers(dest='action', required=True)
    native_audit = native_actions.add_parser('audit')
    native_audit.add_argument('--policy', type=Path, required=True)
    native_audit.add_argument('--output', type=Path, required=True)
    native_validate = native_actions.add_parser('validate-audit')
    native_validate.add_argument('--audit', type=Path, required=True)
    native_checkpoint = native_actions.add_parser('checkpoint')
    native_checkpoint.add_argument('--audit', type=Path, required=True)
    native_checkpoint.add_argument('--output', type=Path, required=True)
    native_reboot = native_actions.add_parser('validate-reboot')
    native_reboot.add_argument('--before', type=Path, required=True)
    native_reboot.add_argument('--after', type=Path, required=True)
    native_reboot.add_argument('--output', type=Path, required=True)
    native_evidence = native_actions.add_parser('validate-reboot-evidence')
    native_evidence.add_argument('--evidence', type=Path, required=True)
    docker_updates = sub.add_parser(
        'docker-updates',
        help='Audit Docker image drift and apply one explicit backup-gated update')
    docker_update_actions = docker_updates.add_subparsers(dest='action', required=True)
    docker_update_audit = docker_update_actions.add_parser('audit')
    docker_update_audit.add_argument('--policy', type=Path, required=True)
    docker_update_audit.add_argument('--online', action='store_true')
    docker_update_audit.add_argument('--project', help='Inspect only this exact Compose project')
    docker_update_audit.add_argument('--workers', type=int, default=4)
    docker_update_audit.add_argument('--output', type=Path, required=True)
    docker_update_inspect = docker_update_actions.add_parser('inspect-remote')
    docker_update_inspect.add_argument('--image', required=True)
    docker_update_plan = docker_update_actions.add_parser('plan')
    docker_update_plan.add_argument('--policy', type=Path, required=True)
    docker_update_plan.add_argument('--audit', type=Path, required=True)
    docker_update_plan.add_argument('--project', required=True)
    docker_update_plan.add_argument('--service', required=True)
    docker_update_plan.add_argument('--target-image', required=True)
    docker_update_plan.add_argument('--output', type=Path, required=True)
    docker_update_apply = docker_update_actions.add_parser('apply')
    docker_update_apply.add_argument('--plan', type=Path, required=True)
    docker_update_apply.add_argument('--confirm', required=True)
    jellyfin = sub.add_parser(
        'jellyfin', help='Review Jellyfin, select deployment or validate recovery evidence')
    jellyfin_actions = jellyfin.add_subparsers(dest='action', required=True)
    jellyfin_audit = jellyfin_actions.add_parser('audit')
    jellyfin_audit.add_argument('--port', type=int, default=8096)
    jellyfin_audit.add_argument('--output', type=Path)
    jellyfin_plan = jellyfin_actions.add_parser('plan')
    jellyfin_plan.add_argument('--deployment', choices=('native', 'container'), required=True)
    jellyfin_plan.add_argument('--port', type=int, default=18096)
    jellyfin_plan.add_argument('--output', type=Path, required=True)
    jellyfin_compose = jellyfin_actions.add_parser('render-compose')
    jellyfin_compose.add_argument('--plan', type=Path, required=True)
    jellyfin_compose.add_argument('--root', type=Path, required=True)
    jellyfin_compose.add_argument('--media', type=Path, required=True)
    jellyfin_compose.add_argument('--uid', type=int, required=True)
    jellyfin_compose.add_argument('--gid', type=int, required=True)
    jellyfin_compose.add_argument('--output', type=Path, required=True)
    jellyfin_recovery = jellyfin_actions.add_parser('validate-recovery')
    jellyfin_recovery.add_argument('--evidence', type=Path, required=True)
    jellyfin_vault = sub.add_parser(
        'jellyfin-vault', help='Validate encrypted Jellyfin application/media recovery evidence')
    jellyfin_vault_actions = jellyfin_vault.add_subparsers(dest='action', required=True)
    jellyfin_vault_set = jellyfin_vault_actions.add_parser('validate-set')
    jellyfin_vault_set.add_argument('--source', type=Path, required=True)
    jellyfin_vault_manifest = jellyfin_vault_actions.add_parser('validate-manifest')
    jellyfin_vault_manifest.add_argument('--manifest', type=Path, required=True)
    jellyfin_vault_proof = jellyfin_vault_actions.add_parser('validate-proof')
    jellyfin_vault_proof.add_argument('--proof', type=Path, required=True)
    immich = sub.add_parser(
        'immich', help='Experimental isolated Immich with protected-original recovery')
    immich_actions = immich.add_subparsers(dest='action', required=True)
    immich_plan = immich_actions.add_parser('plan')
    immich_plan.add_argument('--root', type=Path, required=True)
    immich_plan.add_argument('--port', type=int, default=18060)
    immich_plan.add_argument('--output', type=Path, required=True)
    immich_plan.add_argument('--restore-backup', type=Path)
    for verb in ('up', 'status', 'stop', 'remove', 'exercise', 'backup'):
        action = immich_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb != 'status':
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    immich_vault = sub.add_parser(
        'immich-vault', help='Encrypted Restic repository for verified Immich recovery sets')
    immich_vault_actions = immich_vault.add_subparsers(dest='action', required=True)
    immich_vault_keys = immich_vault_actions.add_parser('key-create')
    immich_vault_keys.add_argument('--password-file', type=Path, required=True)
    immich_vault_keys.add_argument('--recovery-key-file', type=Path, required=True)
    immich_vault_keys.add_argument('--confirm', required=True)
    immich_vault_plan = immich_vault_actions.add_parser('plan')
    immich_vault_plan.add_argument('--state-root', type=Path, required=True)
    immich_vault_plan.add_argument('--repository', type=Path, required=True)
    immich_vault_plan.add_argument('--password-file', type=Path, required=True)
    immich_vault_plan.add_argument('--recovery-key-file', type=Path, required=True)
    immich_vault_plan.add_argument('--restic', type=Path, required=True)
    immich_vault_plan.add_argument('--output', type=Path, required=True)
    immich_snapshot_plan = immich_vault_actions.add_parser('snapshot-plan')
    immich_snapshot_plan.add_argument('--plan', type=Path, required=True)
    immich_snapshot_plan.add_argument('--source', type=Path, required=True)
    immich_snapshot_plan.add_argument('--output', type=Path, required=True)
    immich_portable_manifest = immich_vault_actions.add_parser('portable-manifest')
    immich_portable_manifest.add_argument('--plan', type=Path, required=True)
    immich_portable_manifest.add_argument('--snapshot-plan', type=Path, required=True)
    immich_portable_manifest.add_argument('--snapshot-id', required=True)
    immich_portable_manifest.add_argument('--output', type=Path, required=True)
    immich_recovery_plan = immich_vault_actions.add_parser('recovery-plan')
    immich_recovery_plan.add_argument('--repository', type=Path, required=True)
    immich_recovery_plan.add_argument('--recovery-key-file', type=Path, required=True)
    immich_recovery_plan.add_argument('--restic', type=Path, required=True)
    immich_recovery_plan.add_argument('--manifest', type=Path, required=True)
    immich_recovery_plan.add_argument('--output', type=Path, required=True)
    immich_off_host = immich_vault_actions.add_parser('recover-off-host')
    immich_off_host.add_argument('--plan', type=Path, required=True)
    immich_off_host.add_argument('--target', type=Path, required=True)
    immich_off_host.add_argument('--confirm', required=True)
    for verb in ('init', 'status', 'store', 'check', 'restore',
                 'retention-preview', 'retention-apply'):
        action = immich_vault_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb not in ('status', 'retention-preview'):
            action.add_argument('--confirm', required=True)
        if verb in ('store', 'restore'):
            action.add_argument('--snapshot-plan', type=Path, required=True)
        if verb == 'restore':
            action.add_argument('--snapshot-id', required=True)
            action.add_argument('--target', type=Path, required=True)
    beszel = sub.add_parser('beszel', help='Experimental upstream Beszel hub and restricted agent; no native-host adoption')
    beszel_actions = beszel.add_subparsers(dest='action', required=True)
    beszel_plan = beszel_actions.add_parser('plan')
    beszel_plan.add_argument('--root', type=Path, required=True)
    beszel_plan.add_argument('--port', type=int, default=18090)
    beszel_plan.add_argument('--output', type=Path, required=True)
    beszel_plan.add_argument('--restore-backup', type=Path)
    for verb in ('up', 'status', 'stop', 'remove', 'seed', 'inspect-metrics', 'agent-down', 'agent-up', 'backup'):
        action = beszel_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb not in ('status', 'inspect-metrics'):
            action.add_argument('--confirm', required=True)
        if verb == 'backup':
            action.add_argument('--output', type=Path, required=True)
    windows_agent = sub.add_parser('beszel-windows', help='Windows-only existing Beszel agent upgrade adapter')
    windows_actions = windows_agent.add_subparsers(dest='action', required=True)
    windows_audit = windows_actions.add_parser('audit')
    windows_audit.add_argument('--service', default='BeszelAgent')
    windows_plan = windows_actions.add_parser('plan')
    windows_plan.add_argument('--service', default='BeszelAgent')
    windows_plan.add_argument('--candidate', type=Path, required=True)
    windows_plan.add_argument('--backup-root', type=Path, required=True)
    windows_plan.add_argument('--output', type=Path, required=True)
    for verb in ('status', 'apply', 'rollback'):
        action = windows_actions.add_parser(verb)
        action.add_argument('--plan', type=Path, required=True)
        if verb != 'status':
            action.add_argument('--confirm', required=True)
    args = parser.parse_args(arguments)
    try:
        if args.command == 'start':
            from .start import run
            return run(args)
        if args.command == 'media':
            from . import media_acceleration as module
            capability = module.audit()
            if args.action == 'audit':
                result = capability
                if args.output:
                    write_private(args.output, result)
            else:
                result = module.make_plan(module.validate_policy(load_json(args.policy)),
                                          capability)
                write_private(args.output, result)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'media-management':
            from . import media_management as module
            if args.action == 'plan':
                result = module.make_plan(module.load_selection(args.selection))
                write_private(args.output, result)
            elif args.action == 'render-compose':
                plan = module.validate_plan(load_json(args.plan))
                rendered = module.compose(plan)
                write_private(args.output, rendered)
                result = {
                    'kind': 'homelab-media-management-compose-render',
                    'contract': module.CONTRACT,
                    'plan_id': plan['plan_id'],
                    'selected': plan['selected'],
                    'output': '<private-compose-file>',
                    'deployment_performed': False,
                }
            else:
                result = module.validate_recovery_evidence(
                    load_json(args.evidence), load_json(args.plan))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'jellyfin-acceleration':
            from . import jellyfin_acceleration as module
            if args.action == 'audit':
                result = module.audit(args.ffmpeg)
                if args.output:
                    write_private(args.output, result)
            else:
                result = module.validate_proof(load_json(args.evidence))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'code-server':
            from . import code_server as module
            if args.action == 'plan':
                result = module.make_plan(module.load_selection(args.selection))
                write_private(args.output, result)
            elif args.action == 'render-compose':
                plan = module.validate_plan(load_json(args.plan))
                rendered = module.compose(plan)
                write_private(args.output, rendered)
                result = {
                    'kind': 'homelab-code-server-compose-render',
                    'contract': module.CONTRACT,
                    'plan_id': plan['plan_id'],
                    'output': '<private-compose-file>',
                    'deployment_performed': False,
                }
            else:
                result = module.validate_evidence(
                    load_json(args.evidence), load_json(args.plan))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'code-server-migration':
            from . import code_server_migration as module
            if args.action == 'plan':
                result = module.make_plan(module.load_policy(args.policy))
                write_private(args.output, result)
            else:
                result = module.validate_evidence(
                    load_json(args.evidence), load_json(args.plan))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'matrix':
            from . import matrix as module
            if args.action == 'plan':
                result = module.make_plan(module.load_selection(args.selection))
                write_private(args.output, result)
            elif args.action == 'render-compose':
                plan = module.validate_plan(load_json(args.plan))
                rendered = module.compose(plan)
                write_private(args.output, rendered)
                result = {
                    'kind': 'homelab-matrix-compose-render',
                    'contract': module.CONTRACT,
                    'plan_id': plan['plan_id'],
                    'output': '<private-compose-file>',
                    'deployment_performed': False,
                }
            else:
                result = module.validate_evidence(
                    load_json(args.evidence), load_json(args.plan))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'matrix-integration':
            from . import matrix_integration as module
            if args.action == 'plan':
                result = module.make_plan(
                    module.load_policy(args.policy),
                    module.validate_audit(load_json(args.audit)))
                write_private(args.output, result)
            elif args.action == 'validate-audit':
                result = module.validate_audit(load_json(args.audit))
            else:
                result = module.validate_evidence(
                    load_json(args.evidence), load_json(args.plan))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'coolify':
            from . import coolify_adapter as module
            if args.action == 'audit':
                result = module.audit(module.load_policy(args.policy))
                if args.output:
                    write_private(args.output, result)
            elif args.action == 'plan':
                result = module.make_plan(
                    module.load_policy(args.policy),
                    module.validate_audit(load_json(args.audit)))
                write_private(args.output, result)
            elif args.action == 'validate-audit':
                result = module.validate_audit(load_json(args.audit))
            else:
                from . import coolify_controller as controller
                if args.action == 'controller-audit':
                    result = controller.audit(
                        controller.load_policy(args.policy),
                        token_file=args.api_token_file)
                    write_private(args.output, result)
                elif args.action == 'validate-controller-audit':
                    result = controller.validate_audit(load_json(args.audit))
                else:
                    result = controller.make_plan(
                        controller.load_policy(args.policy),
                        controller.validate_audit(load_json(args.audit)))
                    write_private(args.output, result)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'remote-access':
            from . import remote_access as module
            if args.action == 'audit':
                result = module.audit(metrics_port=args.metrics_port,
                                      probe_origins=args.probe_origins,
                                      probe_public=args.probe_public)
                write_private(args.output, result)
            else:
                result = load_json(args.report)
            print(json.dumps(module.summary(result), sort_keys=True, indent=2))
            return 0
        if args.command == 'cloudflare-tunnel':
            from . import cloudflare_tunnel as module
            if args.action in ('validate', 'plan'):
                plan = module.make_plan(load_json(args.settings))
                if args.action == 'plan':
                    write_private(args.output, plan)
                result = module.summary(plan)
            else:
                plan = module.validate_plan(load_json(args.plan))
                if args.action == 'render-compose':
                    write_private(args.output, module.compose(plan))
                    result = module.summary(plan)
                elif args.action == 'render-ingress':
                    if not plan['settings']['enabled']:
                        raise ConfigError('Enable the route review before rendering ingress')
                    write_private(args.output, plan['dashboard_handoff'])
                    result = module.summary(plan)
                elif args.action == 'check-origins':
                    private_result = module.check_origins(plan)
                    write_private(args.output, private_result)
                    result = {key: value for key, value in private_result.items() if key != 'routes'}
                else:
                    from .remote_access import read_tunnel
                    if not plan['settings']['enabled']:
                        raise ConfigError('Enable the route review before querying an applied connector')
                    result = module.verify_selected(plan, read_tunnel(args.metrics_port))
                    write_private(args.output, result)
            print(json.dumps(result, sort_keys=True, indent=2))
            if args.action == 'verify' and not result['selected_configuration_matches']:
                return 2
            if args.action == 'check-origins' and not result['all_origins_responded']:
                return 2
            return 0
        if args.command == 'optional-integrations':
            from . import optional_integrations as module
            if args.action in ('validate', 'plan'):
                plan = module.make_plan(load_json(args.settings))
                if args.action == 'plan':
                    write_private(args.output, plan)
                result = module.summary(plan)
            else:
                plan = module.validate_plan(load_json(args.plan))
                if args.action == 'render-handoff':
                    write_private(args.output, module.handoff(plan))
                    result = module.summary(plan)
                else:
                    if args.action == 'vpn-audit':
                        private_result = module.vpn_audit(plan)
                    elif args.action == 'smtp-probe':
                        private_result = module.smtp_probe(plan)
                    else:
                        private_result = module.oauth_check(plan, args.profile)
                    write_private(args.output, private_result)
                    result = module.public_result(private_result)
            print(json.dumps(result, sort_keys=True, indent=2))
            if args.action == 'smtp-probe' and not result['smtp_tls_established']:
                return 2
            if args.action == 'oauth-check' and not (
                    (result['oidc_metadata_checked'] or result['github_metadata_offline'])
                    and result['authorization_code_supported'] and result['pkce_s256_advertised']):
                return 2
            if args.action == 'vpn-audit' and not all(result[key] for key in
                    ('vpn_online', 'serve_route_matches', 'funnel_disabled', 'origin_responded')):
                return 2
            return 0
        if args.command == 'private-dir':
            from .privatefs import create_private_directory
            create_private_directory(args.path)
            print(json.dumps({'private_directory_created':True,'existing_directory_modified':False}))
            return 0
        if args.command == 'release':
            from . import releases as module
            if args.action == 'verify-security':
                from . import security_review
                reports,tls=security_review.read_proofs(args.reports)
                result=security_review.verify(reports,args.controller_sha,tls)
                write_private(args.output,result)
            elif args.action == 'verify-walkthrough':
                from . import operator_walkthrough
                result=operator_walkthrough.verify(load_json(args.report),args.controller_sha)
                write_private(args.output,result)
            elif args.action == 'verify-first-run':
                reports = [load_json(path) for path in sorted(args.reports.rglob('release-first-run.json'))]
                result = module.verify_first_run(reports, args.controller_sha)
                write_private(args.output, result)
            elif args.action == 'assess':
                result = module.assess(args.recovery_review)
                write_private(args.output, result)
            else:
                result = module.package(args.output_dir, args.recovery_review)
            release_display=security_review.console_summary(result) if args.action=='verify-security' else result
            print(json.dumps(release_display, indent=2, sort_keys=True))
            return 2 if result.get('status') == 'blocked' else 0
        if args.command == 'portability':
            from . import portability as module
            if args.action == 'plan':
                result = module.make_plan(args.target, args.modules)
            elif args.action in ('hardware', 'assess'):
                from . import recovery_readiness as review
                result = (review.hardware_snapshot() if args.action == 'hardware' else
                          review.assess(args.baseline_root, load_json(args.failure_proof), args.controller_sha))
                write_private(args.output, result)
            else:
                if args.action == 'verify-posix':
                    from . import posix_compatibility as module
                pattern = 'posix-proof.json' if args.action == 'verify-posix' else '*.json'
                reports = [load_json(path) for path in sorted(args.reports.rglob(pattern))]
                result = module.validate_bundle(reports, args.controller_sha)
                write_private(args.output, result)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 2 if result.get('status') in ('blocked', 'incomplete') else 0
        if args.command == 'access-validation':
            from . import access_validation as module
            if args.action in ('validate', 'plan'):
                plan = module.make_plan(load_json(args.settings))
                if args.action == 'plan':
                    write_private(args.output, plan)
                result = {'plan_id': plan['plan_id'], 'selected_applications': len(plan['settings']['applications']),
                          'credentials_read': False, 'application_configuration_changed': False}
            elif args.action == 'probe':
                plan = module.validate_plan(load_json(args.plan))
                report = module.run_probes(plan, vantage='server-network', challenge=args.challenge, source_sha=args.source_sha)
                write_private(args.output, report)
                result = {'plan_id': plan['plan_id'], 'server_network_checks_passed': module.probe_passed(report, local=True),
                          'independent_network_verified': False, 'credentials_read': False}
            else:
                plan = module.validate_plan(load_json(args.plan))
                external, record = module.fetch_external(plan, args.external_run, source_sha=args.source_sha)
                result = module.assess(plan, load_json(args.local_report), external, load_json(args.owner_evidence),
                                       record, source_sha=args.source_sha)
                write_private(args.output, result)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 2 if result.get('server_network_checks_passed') is False or result.get('selected_scope_accepted') is False else 0
        if args.command == 'native-lifecycle':
            from . import native_lifecycle as module
            if args.action == 'audit':
                result = module.audit(module.load_policy(args.policy))
                write_private(args.output, result)
            elif args.action == 'validate-audit':
                result = module.validate_audit(load_json(args.audit))
            elif args.action == 'checkpoint':
                result = module.checkpoint(module.validate_audit(load_json(args.audit)))
                write_private(args.output, result)
            elif args.action == 'validate-reboot':
                result = module.reboot_evidence(
                    module.validate_checkpoint(load_json(args.before)),
                    module.validate_audit(load_json(args.after)))
                write_private(args.output, result)
            else:
                result = module.validate_reboot_evidence(load_json(args.evidence))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'docker-updates':
            from . import docker_updates as module
            if args.action == 'audit':
                result = module.audit(
                    module.load_policy(args.policy), online=args.online, workers=args.workers, project=args.project)
                write_private(args.output, result)
            elif args.action == 'inspect-remote':
                result = module.inspect_remote(args.image)
            elif args.action == 'plan':
                result = module.make_plan(
                    load_json(args.audit), module.load_policy(args.policy),
                    args.project, args.service, args.target_image)
                write_private(args.output, result)
            else:
                result = module.apply(load_json(args.plan), args.confirm)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'jellyfin':
            from . import jellyfin as module
            if args.action == 'audit':
                result = module.audit(port=args.port)
                if args.output:
                    write_private(args.output, result)
            elif args.action == 'plan':
                result = module.make_plan(
                    args.deployment, module.audit(port=8096), args.port)
                write_private(args.output, result)
            elif args.action == 'render-compose':
                plan = load_json(args.plan)
                result = module.compose(plan, args.root, load_json(args.media),
                                        args.uid, args.gid)
                write_private(args.output, result)
                result = {
                    'kind': 'homelab-jellyfin-compose-render',
                    'contract': module.CONTRACT,
                    'plan_id': plan.get('plan_id'),
                    'output': '<private-compose-file>',
                    'media_sources': '<private-read-only-media-paths>',
                    'deployment_performed': False,
                }
            else:
                result = module.validate_recovery_evidence(
                    load_json(args.evidence))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'jellyfin-vault':
            from . import jellyfin_vault as module
            if args.action == 'validate-set':
                result = module.validate_recovery_set(args.source)
            elif args.action == 'validate-manifest':
                result = module.validate_portable_manifest(load_json(args.manifest))
            else:
                result = module.validate_offhost_proof(load_json(args.proof))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'immich':
            from . import immich as module
            if args.action == 'plan':
                result = module.make_plan(args.root, args.port, module.local_runtime(),
                                          args.restore_backup)
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError('Plan output must be outside installation storage')
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>',
                          'runtime': '<local-engine-reference>',
                          'recovery': '<private-backup-reference>' if result['recovery'] else None}
            elif args.action == 'backup':
                result = module.backup(load_json(args.plan), args.output, args.confirm)
            elif args.action == 'exercise':
                result = module.exercise(load_json(args.plan), args.confirm)
            else:
                result = module.operate(load_json(args.plan), args.action,
                                        getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'owner-backup':
            from . import owner_backup as module
            policy = module.validate_policy(load_json(args.policy))
            if args.action == 'validate':
                result = {
                    'kind': 'homelab-phase5-owner-backup-policy-validation',
                    'contract': module.CONTRACT,
                    'valid': True,
                    'execution': 'disabled-design-only',
                    'module_count': len(module.MODULES),
                }
            else:
                plan = module.make_plan(policy)
                write_private(args.output, plan)
                result = module.public_plan(plan)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == "glance-layout":
            from . import glance_layouts as module
            if args.action == "list":
                result = {"profiles": [module.summary(name) for name in module.profiles()], "deployment_performed": False}
            else:
                result = module.render(args.profile, args.output)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == "glance-collector":
            from . import glance_collectors as module
            config = module.load_and_validate(args.config)
            result = module.public_config(config) if args.action == "validate" else module.collect(config)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'beszel-windows':
            from . import beszel_windows as module
            if args.action == 'audit':
                result = module.public_snapshot(module.read_service(args.service))
            elif args.action == 'plan':
                result = module.make_plan(args.candidate, args.backup_root, args.service)
                if args.output.resolve().is_relative_to(Path(result['backup_root'])):
                    raise ConfigError('Plan output must be outside backup storage')
                write_private(args.output, result)
                result = {**result, 'candidate': {'path': '<private-candidate>', **{k: v for k, v in result['candidate'].items() if k != 'path'}},
                          'backup_root': '<private-backup-root>', 'backup_directory': '<private-backup-directory>',
                          'expected_service': module.public_snapshot(result['expected_service'])}
            elif args.action == 'status':
                result = module.status(load_json(args.plan))
            else:
                result = getattr(module, args.action)(load_json(args.plan), args.confirm)
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command in ('kuma', 'beszel'):
            if args.command == 'kuma':
                from . import kuma as module
                if args.action == 'validate-config':
                    from . import kuma_config
                    result = kuma_config.public_config(kuma_config.load_and_validate(args.config))
                    print(json.dumps(result, sort_keys=True, indent=2))
                    return 0
                if args.action in ('apply-config', 'inspect-config', 'test-notifications'):
                    result = module.configure(load_json(args.plan), args.action, args.config, args.secrets,
                                              getattr(args, 'confirm', None))
                    print(json.dumps(result, sort_keys=True, indent=2))
                    return 0
            else:
                from . import beszel as module
            if args.action == 'plan':
                result = module.make_plan(args.root, args.port, module.local_runtime(), args.restore_backup)
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError('Plan output must be outside installation storage')
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>', 'runtime': '<local-engine-reference>',
                          'recovery': '<private-backup-reference>' if result['recovery'] else None}
            elif args.action == 'backup':
                result = module.backup(load_json(args.plan), args.output, args.confirm)
            else:
                result = module.operate(load_json(args.plan), args.action, getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'stirling':
            from . import stirling as module
            if args.action == 'plan':
                result = module.make_plan(args.root, args.port, module.local_runtime(), args.restore_backup)
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError('Plan output must be outside installation storage')
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>', 'runtime': '<local-engine-reference>',
                          'recovery': '<private-backup-reference>' if result['recovery'] else None}
            elif args.action == 'backup':
                result = module.backup(load_json(args.plan), args.output, args.confirm)
            elif args.action == 'exercise':
                result = module.exercise(load_json(args.plan), args.confirm)
            else:
                result = module.operate(load_json(args.plan), args.action, getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'portainer':
            from . import portainer as module
            if args.action == 'plan':
                result = module.make_plan(args.root, args.port, module.local_runtime(),
                                          args.grant_docker_control, args.restore_backup)
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError('Plan output must be outside installation storage')
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>',
                          'runtime': '<local-engine-reference>',
                          'recovery': '<private-backup-reference>' if result['recovery'] else None}
            elif args.action == 'backup':
                result = module.backup(load_json(args.plan), args.output, args.confirm)
            elif args.action == 'exercise':
                result = module.exercise(load_json(args.plan), args.confirm)
            else:
                result = module.operate(load_json(args.plan), args.action,
                                        getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'paperless':
            from . import paperless as module
            if args.action == 'plan':
                result = module.make_plan(args.root, args.port, module.local_runtime(), args.restore_backup)
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError('Plan output must be outside installation storage')
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>',
                          'runtime': '<local-engine-reference>',
                          'recovery': '<private-backup-reference>' if result['recovery'] else None}
            elif args.action == 'backup':
                result = module.backup(load_json(args.plan), args.output, args.confirm)
            elif args.action == 'exercise':
                result = module.exercise(load_json(args.plan), args.confirm)
            else:
                result = module.operate(load_json(args.plan), args.action,
                                        getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'affine':
            from . import affine as module
            if args.action == 'plan':
                result = module.make_plan(args.root, args.port, module.local_runtime(),
                                          args.restore_backup)
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError('Plan output must be outside installation storage')
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>',
                          'runtime': '<local-engine-reference>',
                          'recovery': '<private-backup-reference>' if result['recovery'] else None}
            elif args.action == 'backup':
                result = module.backup(load_json(args.plan), args.output, args.confirm)
            elif args.action == 'exercise':
                result = module.exercise(load_json(args.plan), args.confirm)
            else:
                result = module.operate(load_json(args.plan), args.action,
                                        getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'nextcloud':
            from . import nextcloud as module
            if args.action == 'plan':
                result = module.make_plan(args.root, args.port, module.local_runtime(),
                                          args.restore_backup)
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError('Plan output must be outside installation storage')
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>',
                          'runtime': '<local-engine-reference>',
                          'recovery': '<private-backup-reference>' if result['recovery'] else None}
            elif args.action == 'backup':
                result = module.backup(load_json(args.plan), args.output, args.confirm)
            elif args.action == 'exercise':
                result = module.exercise(load_json(args.plan), args.confirm)
            else:
                result = module.operate(load_json(args.plan), args.action,
                                        getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'firefly':
            from . import firefly as module
            if args.action == 'plan':
                result = module.make_plan(args.root, args.port, module.local_runtime(),
                                          args.restore_backup)
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError('Plan output must be outside installation storage')
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>',
                          'runtime': '<local-engine-reference>',
                          'recovery': '<private-backup-reference>' if result['recovery'] else None}
            elif args.action == 'backup':
                result = module.backup(load_json(args.plan), args.output, args.confirm)
            elif args.action == 'exercise':
                result = module.exercise(load_json(args.plan), args.confirm)
            else:
                result = module.operate(load_json(args.plan), args.action,
                                        getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'vaultwarden':
            from . import vaultwarden as module
            if args.action == 'plan':
                result = module.make_plan(args.root, args.port, module.local_runtime(),
                                          args.restore_backup)
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError('Plan output must be outside installation storage')
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>',
                          'runtime': '<local-engine-reference>',
                          'recovery': '<private-backup-reference>' if result['recovery'] else None}
            elif args.action == 'backup':
                result = module.backup(load_json(args.plan), args.output, args.confirm)
            elif args.action == 'exercise':
                result = module.exercise(load_json(args.plan), args.confirm)
            else:
                result = module.operate(load_json(args.plan), args.action,
                                        getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == 'karakeep':
            from . import karakeep as module
            if args.action == 'plan':
                result = module.make_plan(args.root, args.port, module.local_runtime(),
                                          args.restore_backup)
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError('Plan output must be outside installation storage')
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>',
                          'runtime': '<local-engine-reference>',
                          'recovery': '<private-backup-reference>' if result['recovery'] else None}
            elif args.action == 'backup':
                result = module.backup(load_json(args.plan), args.output, args.confirm)
            elif args.action == 'exercise':
                result = module.exercise(load_json(args.plan), args.confirm)
            else:
                result = module.operate(load_json(args.plan), args.action,
                                        getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command in ('paperless-vault', 'affine-vault', 'nextcloud-vault',
                            'firefly-vault', 'vaultwarden-vault', 'karakeep-vault',
                            'immich-vault'):
            if args.command == 'paperless-vault':
                from . import paperless_vault as module
                backup_label = '<verified-paperless-backup>'
            elif args.command == 'affine-vault':
                from . import affine_vault as module
                backup_label = '<verified-affine-backup>'
            elif args.command == 'nextcloud-vault':
                from . import nextcloud_vault as module
                backup_label = '<verified-nextcloud-backup>'
            elif args.command == 'firefly-vault':
                from . import firefly_vault as module
                backup_label = '<verified-firefly-backup>'
            elif args.command == 'vaultwarden-vault':
                from . import vaultwarden_vault as module
                backup_label = '<verified-vaultwarden-backup>'
            elif args.command == 'karakeep-vault':
                from . import karakeep_vault as module
                backup_label = '<verified-karakeep-backup>'
            else:
                from . import immich_vault as module
                backup_label = '<verified-immich-protected-original-backup>'
            if args.action == 'key-create':
                result = module.create_keys(args.password_file, args.recovery_key_file, args.confirm)
                result = {**result, 'password_file': '<operational-key-file>',
                          'recovery_key_file': '<recovery-key-file>'}
            elif args.action == 'plan':
                result = module.make_plan(args.state_root, args.repository, args.password_file,
                                          args.recovery_key_file, args.restic)
                destination = args.output.resolve()
                private_paths = (Path(result['state_root']), Path(result['repository']),
                                 Path(result['key_custody']['password_file']),
                                 Path(result['key_custody']['recovery_key_file']))
                if any(destination.is_relative_to(path) or path.is_relative_to(destination)
                       for path in private_paths):
                    raise ConfigError('Plan output must not overlap vault storage or key custody')
                write_private(args.output, result)
                result = {**result, 'state_root': '<private-vault-state>',
                          'repository': '<encrypted-repository>',
                          'tool': {**result['tool'], 'path': '<reviewed-restic-binary>'},
                          'key_custody': {**result['key_custody'],
                                          'password_file': '<operational-key-file>',
                                          'recovery_key_file': '<recovery-key-file>'}}
            elif args.action == 'recovery-plan':
                result = module.make_recovery_plan(args.repository, args.recovery_key_file,
                                                   args.restic, load_json(args.manifest))
                write_private(args.output, result)
                result = {**result, 'repository': '<off-host-encrypted-repository>',
                          'recovery_key_file': '<offline-recovery-key-file>',
                          'tool': {**result['tool'], 'path': '<reviewed-restic-binary>'}}
            elif args.action == 'recover-off-host':
                result = module.recover_off_host(load_json(args.plan), args.target, args.confirm)
                result = {**result, 'restore_root': '<private-restored-backup>'}
            else:
                plan = load_json(args.plan)
                if args.action == 'snapshot-plan':
                    result = module.make_snapshot_plan(plan, args.source)
                    write_private(args.output, result)
                    result = {**result, 'source': backup_label}
                elif args.action == 'portable-manifest':
                    result = module.make_recovery_manifest(
                        plan, load_json(args.snapshot_plan), args.snapshot_id)
                    write_private(args.output, result)
                elif args.action == 'init':
                    result = module.initialize(plan, args.confirm)
                elif args.action == 'status':
                    result = module.status(plan)
                elif args.action == 'store':
                    result = module.store(plan, load_json(args.snapshot_plan), args.confirm)
                elif args.action == 'check':
                    result = module.check(plan, args.confirm)
                elif args.action == 'restore':
                    result = module.restore(plan, load_json(args.snapshot_plan), args.snapshot_id,
                                            args.target, args.confirm)
                    result = {**result, 'restore_root': '<private-restored-backup>'}
                else:
                    result = module.retention(plan, apply=args.action == 'retention-apply',
                                              confirmation=getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == "glance":
            from . import glance as module
            if args.action == "plan":
                if args.restore_config:
                    module.restore_config(args.restore_config)
                result = module.make_plan(args.root, args.port, module.local_runtime())
                if args.output.resolve().is_relative_to(Path(result['root'])):
                    raise ConfigError("Plan output must be outside installation storage")
                write_private(args.output, result)
                result = {**result, 'root': '<installation-root>', 'runtime': '<local-engine-reference>'}
            elif args.action == "export":
                module.export_config(load_json(args.plan), args.output)
                result = {'configuration_exported': True, 'credentials_included': False}
            else:
                result = module.operate(load_json(args.plan), args.action, getattr(args, 'confirm', None))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        if args.command == "sandbox":
            from . import sandbox as engine
            if args.action == "plan":
                result = engine.make_plan(args.root, args.data_root, args.backup_root)
                # The plan itself must not occupy future runtime storage.
                destination = args.output.resolve()
                need_outside = all(not destination.is_relative_to(Path(value)) for value in result['paths'].values())
                if not need_outside:
                    raise ConfigError("Plan output must be outside all proposed storage roots")
                write_private(args.output, result)
                result = engine.public_plan(result)
            else:
                reviewed = engine.validate_plan(load_json(args.plan))
                result = (engine.status(reviewed) if args.action == "status" else
                          getattr(engine, args.action)(reviewed, args.confirm))
            print(json.dumps(result, sort_keys=True, indent=2))
            return 0
        modules, planning = catalogs()
        if args.command == "catalog":
            rows = [{"id": key, "name": value["name"], "kind": value["kind"], "status": value["status"]} for key, value in sorted(modules.items())]
            if args.json:
                print(json.dumps(rows, indent=2))
            else:
                from .start import APPS
                for row in rows:
                    route = "start --apps " + row['id'] if row['id'] in APPS else "see docs/README.md"
                    print(f"{row['id']:20} {row['kind']:8} {route}")
            return 0
        if args.command == "configure":
            config = validate_config(load_json(args.source), modules, planning) if args.source else configure(modules, planning)
            if config is None:
                print("Cancelled. Nothing saved or deployed.")
                return 0
            write_private(args.output, config)
            print("Private settings saved to the requested file. Review with plan; no deployment occurred.")
            return 0
        config = validate_config(load_json(args.config), modules, planning) if args.config else None
        if args.command == "validate":
            print("Settings schema valid. Host resources and deployment support are not verified.")
            return 0
        result = diagnose(config, modules, planning) if args.command == "doctor" else create_plan(config, modules, planning)
        if args.command == "plan" and args.check_host:
            result["host_report"] = diagnose(config, modules, planning)
        if args.output:
            write_private(args.output, result)
        display(result, args.json)
        blocked = result.get("status") == "blocked" or bool(result.get("issues")) or result.get("host_report", {}).get("status") == "blocked"
        return 2 if blocked else 0
    except ConfigError as error:
        print("ERROR: " + str(error), file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, KeyError):
        print("ERROR: Input, host evidence or private state could not be processed safely. Sandbox work may be incomplete; retain files and inspect before retrying.", file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print("Cancelled. Retain any sandbox files and retry only with the same reviewed plan.", file=sys.stderr)
        return 130
