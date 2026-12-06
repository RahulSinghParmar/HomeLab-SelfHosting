"""Native Linux/macOS checks on disposable hosted runners, using synthetic files."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import stat
import subprocess
import sys
import re
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from homelab.config import ConfigError, catalogs, load_json
from homelab.io import write_private
from homelab import posix_compatibility as contract
from homelab import sandbox
from homelab.doctor import host_architecture, host_memory, host_platform, host_ports
from homelab.privatefs import (atomic_json, create_lock_file, create_private_directory,
                               operation_lock, read_private, safe_path, verify_private)

STAGE = "initialize"


class TrialError(ValueError):
    """Fixed diagnostic without raw subprocess output or local paths."""


def require(condition, reason):
    if not condition:
        raise TrialError(reason)


def require_hosted_posix():
    require(os.name == "posix" and host_platform() in ("linux", "macos")
            and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted",
            "Use a disposable hosted Linux or macOS runner")


def command(arguments, *, cwd=None, environment=None, timeout=90):
    return subprocess.run([str(arg) for arg in arguments], cwd=cwd, env=environment,
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False)


def trial(args):
    global STAGE
    require_hosted_posix()
    actual = host_platform() + "-" + host_architecture()
    policy = contract.policy()
    require(actual == args.target and actual in policy["targets"], "Actual POSIX target mismatch")
    kernel_arch = {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(os.uname().machine)
    require(kernel_arch == host_architecture(), "Emulated interpreter cannot certify native architecture")
    line = ".".join(str(value) for value in sys.version_info[:2])
    require(line == args.python_line and line in policy["python_lines"]
            and platform.python_implementation() == "CPython", "Actual CPython line mismatch")
    source = command(["git", "-C", ROOT, "rev-parse", "HEAD"])
    clean = command(["git", "-C", ROOT, "status", "--porcelain", "--untracked-files=no"])
    require(source.returncode == 0 and source.stdout.decode().strip() == args.controller_sha
            and clean.returncode == 0 and clean.stdout == b"", "Exact clean controller source required")
    root = safe_path(args.work_root)
    require(" " in str(root) and root.parent.is_dir() and not root.exists(), "Use a new private trial root with spaces")
    create_private_directory(root)
    checks = {}

    def check(name, value):
        global STAGE
        STAGE = name
        require(value, "Native check failed: " + name)
        checks[name] = True

    def refusal(name, operation):
        try:
            operation()
        except ConfigError:
            check(name, True)
        else:
            check(name, False)

    environment = dict(os.environ)
    for name in ("HOMELAB_PYTHON", "DOCKER_HOST", "DOCKER_TLS", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH", "DOCKER_CONTEXT"):
        environment.pop(name, None)
    docker_config = root / "empty docker config"
    create_private_directory(docker_config)
    environment["DOCKER_CONFIG"] = str(docker_config)
    shell = shutil.which("sh")
    require(shell is not None, "POSIX shell unavailable")
    launcher = [shell, ROOT / "bootstrap.sh"]

    def launch(*arguments, changes=None):
        selected = {**environment, **(changes or {})}
        return command([*launcher, *arguments], cwd=root, environment=selected)

    from homelab import __version__
    def correct_version(result):
        return result.returncode == 0 and result.stdout.decode().strip() == __version__

    check("native_architecture", True)
    check("default_launcher", correct_version(launch("--version")))
    alias = root / "Selected Python café 测试"
    alias.symlink_to(Path(sys.executable).resolve())
    check("explicit_interpreter_with_spaces", correct_version(launch("--version", changes={"HOMELAB_PYTHON": str(alias)})))
    old = command([args.legacy_python, "-I", "-B", "-c", "import platform; print(platform.python_version())"], environment=environment)
    legacy_version = old.stdout.decode().strip()
    require(old.returncode == 0 and legacy_version.startswith("3.11."), "Real Python 3.11 is required for rejection checks")
    check("python311_refused", launch("--version", changes={"HOMELAB_PYTHON": str(args.legacy_python)}).returncode == 2)
    binaries = root / "Versioned binaries"
    create_private_directory(binaries)
    dirname = shutil.which("dirname")
    require(dirname is not None, "Native dirname unavailable")
    (binaries / "dirname").symlink_to(dirname)
    (binaries / "python3").symlink_to(args.legacy_python)
    (binaries / ("python" + line)).symlink_to(Path(sys.executable).resolve())
    check("versioned_interpreter_fallback", correct_version(launch("--version", changes={"PATH": str(binaries)})))
    absent = root / "No Python binaries"
    create_private_directory(absent)
    (absent / "dirname").symlink_to(dirname)
    check("missing_interpreter_refused", launch("--version", changes={"PATH": str(absent)}).returncode == 2)
    marker = root / "must not exist"
    check("invalid_override_refused", launch("--version", changes={"HOMELAB_PYTHON": str(alias) + "; touch " + str(marker)}).returncode == 2
          and launch("--version", changes={"HOMELAB_PYTHON": "true"}).returncode == 2 and not marker.exists())
    check("empty_override_refused", launch("--version", changes={"HOMELAB_PYTHON": ""}).returncode == 2)
    poison = root / "Untrusted imports"
    create_private_directory(poison)
    (poison / "pathlib.py").write_text("raise RuntimeError('untrusted import executed')\n")
    check("environment_imports_isolated", correct_version(launch("--version", changes={
        "PYTHONPATH": str(poison), "PYTHONHOME": str(root / "absent Python home")})))

    STAGE = "settings-and-offline-planning"
    config = load_json(ROOT / ("examples/" + host_platform() + ".settings.example.json"))
    config.update(services=["glance"], architecture=host_architecture())
    for name in ("installation_root", "media_root", "backup_root"):
        config["paths"][name] = str(root / name)
    source_settings = root / "source settings.json"
    write_private(source_settings, config)
    result = launch("configure", "--from", source_settings.name, "--output", str(root / "chosen settings.json"))
    check("relative_settings_and_arguments", result.returncode == 0
          and launch("validate", "--config", "chosen settings.json").returncode == 0
          and load_json(root / "chosen settings.json") == config)
    check("cli_failure_exit", launch("validate", "--config", "missing settings.json").returncode == 2)
    plan = launch("plan", "--config", "chosen settings.json", "--json")
    check("offline_plan", plan.returncode == 0 and json.loads(plan.stdout)["execution_allowed"] is False)
    partial = launch("portability", "plan", "--target", actual, "--modules", "core", "coolify")
    check("partial_selection", partial.returncode == 0 and json.loads(partial.stdout)["eligible_modules"] == ["core"])

    STAGE = "filesystem-and-locks"
    private = root / "Private storage"
    create_private_directory(private)
    fixture = private / "content.json"
    atomic_json(fixture, {"text": sandbox.CONTENT})
    original = fixture.read_bytes()
    check("private_modes_and_owner", stat.S_IMODE(private.stat().st_mode) == 0o700
          and stat.S_IMODE(fixture.stat().st_mode) == 0o600 and fixture.stat().st_uid == os.getuid())
    refusal("no_clobber", lambda: atomic_json(fixture, {"text": "must not replace content"}))
    require(fixture.read_bytes() == original, "No-clobber guard changed content")
    linked = root / "Linked storage"
    linked.symlink_to(private, target_is_directory=True)
    refusal("symlink_refused", lambda: create_private_directory(linked / "nested"))
    hardlink = private / "hard link.json"
    os.link(fixture, hardlink)
    refusal("hardlink_refused", lambda: read_private(fixture))
    hardlink.unlink() # Only this trial's exact synthetic link.
    fixture.chmod(0o644)
    refusal("broad_permissions_refused", lambda: read_private(fixture))
    require(stat.S_IMODE(fixture.stat().st_mode) == 0o644 and fixture.read_bytes() == original, "Permission guard repaired or changed state")
    fixture.chmod(0o600) # Deliberately restore this synthetic fixture for later checks.
    lock = private / "operation.lock"
    create_lock_file(lock)
    child = [sys.executable, "-I", "-B", Path(__file__).resolve(), "lock-child", "--lock", lock]
    with operation_lock(lock):
        check("lock_contention_refused", command(child, environment=environment).returncode == 75)
    check("lock_released", command(child, environment=environment).returncode == 0)

    STAGE = "journal-interruption"
    activation = sandbox.make_plan(root / "installation", root / "data", root / "backup")
    activation_path = root / "activation plan.json"
    write_private(activation_path, activation)
    child = command([sys.executable, "-I", "-B", Path(__file__).resolve(), "interrupt-child", "--plan", activation_path], environment=environment)
    require(child.returncode == 73, "Real child did not exit at the committed content boundary")
    secret_path = root / "installation/secret.json"
    secret_before = hashlib.sha256(secret_path.read_bytes()).digest()
    require(read_private(root / "installation/state.json")["status"] == "applying", "Interrupted journal not preserved")
    check("interruption_resumed", sandbox.apply(activation, activation["plan_id"])["status"] == "ready")
    text = read_private(root / "data/synthetic.json")["text"]
    check("secret_and_content_preserved", text == sandbox.CONTENT and bool(text)
          and hashlib.sha256(secret_path.read_bytes()).digest() == secret_before)
    refusal("missing_parent_refused", lambda: sandbox.make_plan(root / "missing parent/installation", root / "other data", root / "other backup"))
    require(not (root / "missing parent").exists(), "Missing parent was created")
    from homelab.planner import create_plan
    modules, allowances = catalogs()
    config["services"] = ["paperless-ngx"]
    config["resource_budget"]["memory_gib"] = 1
    check("insufficient_budget_refused", any(item["code"] == "memory-budget" for item in create_plan(config, modules, allowances)["issues"]))

    STAGE = "live-read-only-host-probes"
    total, available = host_memory(host_platform())
    check("host_memory_probe", type(total) is int and total > 0)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as tcp, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        tcp.bind(("127.0.0.1", 0)); tcp.listen(1)
        udp.bind(("127.0.0.1", 0))
        inventory_diagnostics = []
        def inventory_run(arguments):
            observed = command(arguments, environment=environment, timeout=8)
            text = observed.stdout.decode(errors="replace").strip()
            # Shape/count diagnostics only: never print PIDs, addresses or socket names.
            inventory_diagnostics.append({"tool": arguments[0], "returncode": observed.returncode,
                "field_tags": dict(Counter(row[:1] if row[:1] in "pfPnT" else "other" for row in text.splitlines())),
                "tcp_protocol_fields": text.splitlines().count("PTCP"), "udp_protocol_fields": text.splitlines().count("PUDP"),
                "numeric_name_fields": sum(bool(re.search(r":\d+(?:->|$|\s)", row[1:])) for row in text.splitlines() if row.startswith("n"))})
            return text if observed.returncode == 0 else None
        listeners = host_ports(host_platform(), run=inventory_run)
        if listeners is None or not {("tcp", tcp.getsockname()[1]), ("udp", udp.getsockname()[1])} <= listeners:
            print(json.dumps({"listener_inventory_diagnostics": inventory_diagnostics,
                              "parsed_inventory_available": listeners is not None,
                              "expected_tcp_seen": listeners is not None and ("tcp", tcp.getsockname()[1]) in listeners,
                              "expected_udp_seen": listeners is not None and ("udp", udp.getsockname()[1]) in listeners}), flush=True)
        check("loopback_listener_discovery", listeners is not None and
              {("tcp", tcp.getsockname()[1]), ("udp", udp.getsockname()[1])} <= listeners)
    STAGE = "live-doctor"
    doctor = launch("doctor", "--json")
    report = json.loads(doctor.stdout)
    statuses = {item["name"]: item["status"] for item in report["checks"]}
    engine = statuses.get("docker-engine") == "pass"
    check("live_doctor", doctor.returncode == (2 if report["status"] == "blocked" else 0)
          and report["execution_allowed"] is False and report["facts"]["platform"] == host_platform()
          and report["facts"]["architecture"] == host_architecture() and report["facts"]["python"] == platform.python_version()
          and (statuses.get("docker-architecture") == "pass" and statuses.get("compose") == "pass" if engine
               else "block" in (statuses.get("docker-context"), statuses.get("docker-engine"))))
    STAGE = "remote-docker-override"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as trap:
        trap.bind(("127.0.0.1", 0)); trap.listen(4); trap.settimeout(.2)
        refused = launch("doctor", "--json", changes={"DOCKER_HOST": "tcp://127.0.0.1:" + str(trap.getsockname()[1])})
        refused_report = json.loads(refused.stdout)
        try:
            connection, _ = trap.accept()
        except socket.timeout:
            contacted = False
        else:
            connection.close(); contacted = True
        check("remote_docker_override_refused", refused.returncode == 2 and not contacted
              and any(item["name"] == "docker-context" and item["status"] == "block" for item in refused_report["checks"])
              and "engine_cpu_count" not in refused_report["facts"])
    case_probe = private / "CaseProbe"
    case_probe.write_text("synthetic case probe")
    require(set(checks) == set(contract.CHECKS), "Native check coverage differs from policy")
    proof = {"kind": "homelab-posix-compatibility-proof", "contract": contract.CONTRACT,
             "controller_commit": args.controller_sha, "target": actual, "python_line": line,
             "python_version": platform.python_version(), "legacy_python_version": legacy_version,
             "system_release": platform.release(), "checks": checks, "source_sha256": contract.source_hashes(),
             "fixture_sha256": hashlib.sha256(text.encode()).hexdigest(), "synthetic_only": True,
             "application_deployment_tested": False, "production_data_used": False,
             "physical_power_loss_tested": False, "application_upgrade_interruption_tested": False, "phase9_complete": False,
             "facts": {"case_sensitive": not (private / "caseprobe").exists(), "memory_total_gib": round(total / 1024**3, 2),
                       "memory_available_gib": round(available / 1024**3, 2) if available is not None else None,
                       "doctor_status": report["status"], "local_engine_available": engine,
                       "engine_architecture_matches": True if engine else None,
                       "compose_version": report["facts"].get("compose_version")}}
    write_private(args.output, proof)
    return {"passed": True, "target": actual, "python_line": line, "checks": len(checks)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("trial", "lock-child", "interrupt-child"))
    for name in ("work-root", "output", "legacy-python", "lock", "plan"):
        parser.add_argument("--" + name, type=Path)
    for name in ("target", "python-line", "controller-sha"):
        parser.add_argument("--" + name)
    args = parser.parse_args()
    try:
        require_hosted_posix()
        if args.action == "lock-child":
            try:
                with operation_lock(args.lock): pass
            except ConfigError:
                return 75
        elif args.action == "interrupt-child":
            def checkpoint(stage):
                if stage == "content": os._exit(73)
            sandbox.apply(load_json(args.plan), load_json(args.plan)["plan_id"], checkpoint=checkpoint)
            raise TrialError("Interruption checkpoint not reached")
        else:
            print(json.dumps(trial(args)), flush=True)
        return 0
    except Exception as error:
        print(json.dumps({"passed": False, "stage": STAGE, "error_class": type(error).__name__,
                          "reason": str(error) if isinstance(error, TrialError) else "Native check could not complete"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
