"""Exercise an immutable released checkout on disposable hosts with synthetic content."""
from __future__ import annotations

import argparse
import bz2
import datetime as dt
import hashlib
import http.server
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.request

CONTROLLER_ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((CONTROLLER_ROOT / "modules/portability/rehearsal.json").read_text())
STAGE = "initialize"


class TrialError(ValueError):
    """Controller-owned fixed diagnostic; never an application/command response."""


def require(condition, message):
    if not condition:
        raise TrialError(message)


def command(arguments, *, cwd=None, environment=None, timeout=120):
    return subprocess.run([str(arg) for arg in arguments], cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, check=False,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def attach_release(root):
    root = root.resolve()
    result = command(["git", "-C", root, "rev-parse", "HEAD"])
    require(result.returncode == 0 and result.stdout.decode().strip() == SPEC["source"]["commit"], "Tagged source commit mismatch")
    state = command(["git", "-C", root, "status", "--porcelain", "--untracked-files=no"])
    require(state.returncode == 0 and state.stdout == b"", "Tagged source has tracked changes or cannot be inspected")
    sys.path.insert(0, str(root))
    import homelab
    require(homelab.__version__ == SPEC["source"]["version"] and Path(homelab.__file__).resolve().parent == root / "homelab", "Wrong runtime source imported")
    return root


def save(path, value):
    from homelab.io import write_private
    write_private(path.resolve(), value)


def require_hosted_linux():
    from homelab.doctor import host_platform, host_architecture
    require(host_platform() == "linux" and host_architecture() == "amd64"
            and os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted",
            "Application trial is restricted to a disposable hosted Linux amd64 runner")


def proof_base(kind, controller_sha, target):
    require(len(controller_sha) == 40 and all(c in "0123456789abcdef" for c in controller_sha), "Invalid controller identity")
    return {"kind":kind, "contract":SPEC["contract"], "controller_commit":controller_sha,
            "tagged_source":SPEC["source"], "target":target, "synthetic_only":True, "production_data_used":False,
            "physical_power_loss_tested":False, "application_upgrade_interruption_tested":False}


def core(args, release):
    global STAGE
    from homelab import sandbox
    from homelab.config import catalogs, load_json
    from homelab.doctor import host_platform, host_architecture
    from homelab.planner import create_plan
    from homelab.privatefs import create_private_directory, read_private
    target = host_platform() + "-" + host_architecture()
    require(target == args.target and target in SPEC["core_targets"], "Actual platform/architecture differs from the selected target")
    root = args.work_root.resolve()
    require(not root.exists() and root.parent.is_dir() and " " in str(root), "Use a new trial directory with spaces")
    create_private_directory(root)
    STAGE = "tagged-bootstrap"
    result = command([sys.executable, release / "homelab_cli.py", "--version"], cwd=root)
    require(result.returncode == 0 and result.stdout.decode().strip().endswith(SPEC["source"]["version"]), "Python entry point failed")
    launcher = ([shutil.which("pwsh") or "powershell", "-NoProfile", "-File", release / "bootstrap.ps1"]
                if host_platform() == "windows" else ["sh", release / "bootstrap.sh"])
    result = command([*launcher, "--version"], cwd=root)
    require(result.returncode == 0 and result.stdout.decode().strip().endswith(SPEC["source"]["version"]), "Native launcher failed")
    STAGE = "interrupted-filesystem-activation"
    plan = sandbox.make_plan(root / "installation", root / "data", root / "backup")
    plan_path = root / "sandbox-plan.json"
    save(plan_path, plan)
    child = command([sys.executable, "-I", Path(__file__).resolve(), "interrupt-child", "--release-root", release, "--plan", plan_path])
    require(child.returncode == 73, "Child did not stop at the reviewed interruption boundary")
    before = read_private(root / "installation/state.json")
    require(before["status"] == "applying" and (root / "data/synthetic.json").is_file(), "Interrupted content/journal not preserved")
    secret_hash = hashlib.sha256((root / "installation/secret.json").read_bytes()).hexdigest()
    recovered = sandbox.apply(plan, plan["plan_id"])
    require(recovered["status"] == "ready", "Interrupted activation did not resume")
    require(hashlib.sha256((root / "installation/secret.json").read_bytes()).hexdigest() == secret_hash, "Resume rotated a secret")
    text = read_private(root / "data/synthetic.json")["text"]
    require(text == sandbox.CONTENT and bool(text), "Synthetic content differs")
    STAGE = "missing-storage-guard"
    try:
        sandbox.make_plan(root / "missing-parent/installation", root / "other-data", root / "other-backup")
    except ValueError:
        missing_refused = True
    else:
        missing_refused = False
    require(missing_refused and not (root / "missing-parent").exists(), "Missing storage parent was not refused")
    STAGE = "insufficient-memory-budget"
    modules, allowances = catalogs()
    config = load_json(release / ("examples/" + host_platform() + ".settings.example.json"))
    config.update(services=["paperless-ngx"], platform=host_platform(), architecture=host_architecture())
    config["resource_budget"]["memory_gib"] = 1
    budget = create_plan(config, modules, allowances)
    require(any(row["code"] == "memory-budget" for row in budget["issues"]) and budget["execution_allowed"] is False,
            "Insufficient planning budget did not block execution")
    proof = proof_base("homelab-portability-core-proof", args.controller_sha, target)
    proof.update(python_entrypoint_verified=True, launcher_verified=True, paths_with_spaces_verified=True,
                 interruption_resumed=True, secret_preserved=True, missing_storage_refused=True, insufficient_budget_refused=True,
                 fixture_sha256=hashlib.sha256(text.encode()).hexdigest(), physical_power_loss_tested=False,
                 application_upgrade_interruption_tested=False, application_deployment_tested=False,
                 python_version=platform.python_version(), system_release=platform.release())
    save(args.output, proof)
    return proof


def interrupted_child(args):
    from homelab import sandbox
    from homelab.config import load_json
    plan = load_json(args.plan)
    def checkpoint(stage):
        if stage == "content":
            os._exit(73)
    sandbox.apply(plan, plan["plan_id"], checkpoint=checkpoint)
    raise ValueError("Interruption checkpoint was not reached")


def install_restic(release, target):
    from homelab import paperless_vault
    specification = json.loads((release / "modules/paperless-ngx/restic.json").read_text())["linux_amd64"]
    with urllib.request.urlopen(specification["archive_url"], timeout=60) as response:
        archive = response.read(100_000_001)
    require(len(archive) <= 100_000_000 and hashlib.sha256(archive).hexdigest() == specification["archive_sha256"], "Restic archive checksum mismatch")
    payload = bz2.decompress(archive)
    require(hashlib.sha256(payload).hexdigest() == specification["executable_sha256"], "Restic binary checksum mismatch")
    with target.open("xb") as stream:
        stream.write(payload)
    target.chmod(0o700)
    paperless_vault.validate_tool(target)
    return target


def restic_snapshots(binary, repository, key):
    from homelab.paperless_vault import _clean_environment
    result = command([binary, "--repo", repository, "--password-file", key, "--no-lock", "snapshots", "--json"],
                     environment=_clean_environment())
    require(result.returncode == 0, "Could not read encrypted snapshot metadata")
    return json.loads(result.stdout)


def prepare(args, release):
    global STAGE
    require_hosted_linux()
    from tools import paperless_dr_trial as trial
    from homelab import paperless
    require(Path(trial.__file__).resolve().parent == release / "tools", "Wrong application trial source imported")
    STAGE = "install-reviewed-restic"
    restic = install_restic(release, args.tool_path.resolve())
    STAGE = "prepare-tagged-application"
    prepared = trial.prepare(args.work_root, args.artifact_root, restic)
    snapshots = restic_snapshots(restic, args.artifact_root / "repository", args.work_root / "operational-key/password.txt")
    selected = [row for row in snapshots if row["id"] == prepared["snapshot_id"]]
    require(len(selected) == 1, "Prepared snapshot identity missing")
    metadata = proof_base("homelab-portability-transport", args.controller_sha, "linux-amd64")
    metadata.update(snapshot_id=prepared["snapshot_id"], snapshot_time=selected[0]["time"],
                    fixture_sha256=hashlib.sha256(paperless.synthetic_pdf()).hexdigest(), documents=prepared["documents"], contains_recovery_secret=False)
    save(args.artifact_root / "portability-transport.json", metadata)
    return {"prepared":True, "documents":prepared["documents"], "tagged_source":SPEC["source"], "contains_recovery_secret":False}


def unavailable_registry(root):
    class Handler(http.server.BaseHTTPRequestHandler):
        requests = 0
        def do_GET(self):
            type(self).requests += 1
            self.send_response(503)
            self.end_headers()
        def log_message(self, *args):
            pass
    from homelab.privatefs import create_private_directory
    configuration = root / "registry-config"
    create_private_directory(configuration)
    save(configuration / "config.json", {"auths":{}})
    certificate, key = root / "registry-fixture.crt", root / "registry-fixture.key"
    generated = command(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                         "-keyout", key, "-out", certificate, "-days", "1", "-subj", "/CN=localhost",
                         "-addext", "subjectAltName=IP:127.0.0.1"])
    require(generated.returncode == 0, "Could not create the disposable loopback registry certificate")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    environment = os.environ.copy()
    environment["DOCKER_CONFIG"] = str(configuration)
    try:
        result = command(["docker", "manifest", "inspect", "--insecure",
                          f"127.0.0.1:{server.server_port}/homelab-portability:unavailable"], environment=environment, timeout=30)
        require(result.returncode != 0 and Handler.requests > 0, "Unavailable registry fixture was not exercised/refused")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
    return True


def recover(args, release):
    global STAGE
    require_hosted_linux()
    from tools import paperless_dr_trial as trial
    from homelab import paperless, paperless_vault
    from homelab.privatefs import create_private_directory
    require(Path(trial.__file__).resolve().parent == release / "tools", "Wrong application trial source imported")
    require(not args.work_root.exists() and args.work_root.parent.is_dir(), "Recovery work root must be absent")
    transport = json.loads((args.artifact_root / "portability-transport.json").read_text())
    require(transport["tagged_source"] == SPEC["source"] and transport["controller_commit"] == args.controller_sha
            and transport["contains_recovery_secret"] is False, "Transport identity/scope mismatch")
    started = dt.datetime.now(dt.timezone.utc)
    clock = time.monotonic()
    STAGE = "install-reviewed-restic"
    restic = install_restic(release, args.tool_path.resolve())
    faults = args.work_root.parent / "faults"
    create_private_directory(faults)
    wrong_key = faults / "wrong-key.txt"
    with wrong_key.open("x", encoding="ascii") as stream:
        stream.write(secrets.token_urlsafe(64) + "\n")
    wrong_key.chmod(0o600)
    STAGE = "wrong-recovery-key"
    environment = paperless_vault._clean_environment()
    wrong = command([restic, "--repo", args.artifact_root / "repository", "--password-file", wrong_key,
                     "--no-lock", "snapshots", "--json"], environment=environment)
    require(wrong.returncode != 0 and any(message in wrong.stderr.lower() for message in (b"wrong password", b"no key found"))
            and not args.work_root.exists(), "Wrong key refusal was not verified or recovery state was created")
    STAGE = "controlled-registry-unavailable"
    unavailable_registry(faults)
    STAGE = "independent-tagged-application-recovery"
    recovered = trial.recover(args.work_root, args.artifact_root, restic, args.proof_root, args.artifact_digest, SPEC["source"]["commit"])
    elapsed = round(time.monotonic() - clock, 3)
    STAGE = "verify-fixture-and-measurements"
    backup = paperless_vault._locate_backup(args.work_root / "decrypted")
    manifest = paperless.verify_backup(backup)
    expected_hash = hashlib.sha256(paperless.synthetic_pdf()).hexdigest()
    require(transport["fixture_sha256"] == expected_hash and manifest["inventory"]["documents"] > 0
            and all(row["file_sha256"] == expected_hash for row in manifest["inventory"]["rows"]), "Recovered fixture checksum mismatch")
    snapshots = restic_snapshots(restic, args.artifact_root / "repository", args.work_root / "recovery-key/password.txt")
    selected = [row for row in snapshots if row["id"] == transport["snapshot_id"]]
    require(len(selected) == 1 and selected[0]["time"] == transport["snapshot_time"], "Encrypted snapshot timestamp mismatch")
    point = dt.datetime.fromisoformat(transport["snapshot_time"].replace("Z", "+00:00"))
    age = round((started - point).total_seconds(), 3)
    require(0 <= age <= SPEC["snapshot_age_limit_seconds"] and elapsed <= SPEC["restore_elapsed_limit_seconds"], "Rehearsal timing bound exceeded")
    proof = proof_base("homelab-portability-recovery-proof", args.controller_sha, "linux-amd64")
    engine = command(["docker", "version", "--format", "{{.Server.Version}}"])
    compose = command(["docker", "compose", "version", "--short"])
    require(engine.returncode == 0 and compose.returncode == 0, "Runtime versions unavailable")
    proof.update(module="paperless-ngx", clean_runner=True, wrong_key_refused=True, unavailable_registry_refused=True,
                 full_repository_data_check=recovered["full_repository_data_check"], decryption_verified=True,
                 application_import_verified=recovered["application_import_verified"], restart_persistence_verified=recovered["restart_persistence_verified"],
                 fixture_checksum_verified=True, recovery_key_supplied_separately=True, source_machine_state_used=False,
                 contains_recovery_secret=False, documents=recovered["documents"], fixture_sha256=expected_hash,
                 transport_sha256=args.artifact_digest, restore_elapsed_seconds=elapsed, snapshot_age_seconds=age,
                 restic_version=recovered["restic_version"], docker_version=engine.stdout.decode().strip(),
                 compose_version=compose.stdout.decode().strip(),
                 images_manifest_sha256=hashlib.sha256((release / "modules/paperless-ngx/images.json").read_bytes()).hexdigest(),
                 elapsed_scope="worker-tool-install-fault-checks-decryption-import-restart", physical_power_loss_tested=False)
    save(args.proof_root / "portability-recovery-proof.json", proof)
    return proof


def main():
    global STAGE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("core", "interrupt-child", "prepare", "recover"))
    parser.add_argument("--release-root", type=Path, required=True)
    parser.add_argument("--controller-sha", default="")
    parser.add_argument("--target")
    parser.add_argument("--work-root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--artifact-root", type=Path)
    parser.add_argument("--tool-path", type=Path)
    parser.add_argument("--proof-root", type=Path)
    parser.add_argument("--artifact-digest")
    args = parser.parse_args()
    try:
        release = attach_release(args.release_root)
        if args.action == "interrupt-child":
            interrupted_child(args)
        else:
            result = {"core":core, "prepare":prepare, "recover":recover}[args.action](args, release)
            print(json.dumps({"trial":args.action, "passed":True, "target":result.get("target"), "documents":result.get("documents")}), flush=True)
        return 0
    except Exception as error:
        diagnostic = {"trial":args.action, "passed":False, "stage":STAGE, "error_class":type(error).__name__}
        if isinstance(error, TrialError):
            diagnostic["controller_reason"] = str(error)
        print(json.dumps(diagnostic), file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
