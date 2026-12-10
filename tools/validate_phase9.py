"""Offline gate for the first bounded tagged-source portability milestone."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from homelab import __version__, portability, posix_compatibility, recovery_readiness


def validate_phase9(root=ROOT):
    if __version__ != "1.0.0-alpha.2":
        raise ValueError("Phase 9 release version drift")
    specification = portability.policy()
    for name in ("homelab/portability.py", "tools/portability_trial.py", "tests/test_portability.py",
                 "modules/portability/rehearsal.json", ".github/workflows/phase9-clean-recovery.yml",
                 "docs/portability.md", "docs/validation/portability.md", "docs/releases/v0.10.0-alpha.1.md"):
        if not (root / name).is_file():
            raise ValueError("Missing Phase 9 artifact")
    for target in specification["core_targets"]:
        plan = portability.make_plan(target, ["core"])
        if plan["execution_allowed"] or plan["production_adoption"] or plan["eligible_modules"] != ["core"]:
            raise ValueError("Portability planning cannot deploy or adopt applications")
    partial = portability.make_plan("macos-arm64", ["core", "paperless-ngx"])
    if partial["status"] != "partial" or partial["eligible_modules"] != ["core"] or not partial["blocked_modules"]:
        raise ValueError("Unsupported application selection must not break eligible core tests")
    workflow = (root / ".github/workflows/phase9-clean-recovery.yml").read_text()
    for required in (specification["source"]["commit"], "needs: prepare-encrypted", "secrets.PAPERLESS_DR_TEST_PASSWORD",
                     "needs: [core-portability, recover-clean]", "persist-credentials: false"):
        if required not in workflow:
            raise ValueError("Tagged, independent, separate-key workflow contract changed")
    for name in ("setup-windows.ps1", "tools/windows/Runtime.psm1", "tests/Test-WindowsBootstrap.ps1",
                 "modules/portability/windows-runtime.json", "docs/windows-clean-install.md",
                 "docs/validation/windows-bootstrap.md", "docs/releases/v0.10.0-alpha.2.md"):
        if not (root / name).is_file():
            raise ValueError("Missing Windows bootstrap artifact")
    runtime = json.loads((root / "modules/portability/windows-runtime.json").read_text())
    if runtime != {
        "contract": "windows-private-python-v1", "version": "3.14.10", "architecture": "amd64",
        "url": "https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip",
        "sha256": "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159",
        "archive_bytes": 12619664, "expanded_bytes": 24450611, "file_count": 37,
        "source": "https://www.python.org/downloads/release/python-31410/",
    }:
        raise ValueError("Review a changed official runtime pin and update its validation contract")
    native_ci = (root / ".github/workflows/validate.yml").read_text()
    for required in ("shell: [powershell, pwsh]", "runs-on: windows-2025", "./tests/Test-WindowsBootstrap.ps1",
                     "./setup-windows.ps1 -Action Prepare", "windows-bootstrap-${{ matrix.shell }}",
                     "if: matrix.shell == 'powershell'", "if: matrix.shell == 'pwsh'"):
        if required not in native_ci:
            raise ValueError("Windows native bootstrap runtime gate changed")
    posix_compatibility.policy()
    for name in ("homelab/posix_compatibility.py", "tools/posix_compatibility_trial.py", "tests/test_posix_compatibility.py",
                 ".github/workflows/phase9-posix-compatibility.yml", "docs/linux-macos-compatibility.md",
                 "docs/validation/posix-compatibility.md", "docs/releases/v0.10.0-alpha.3.md"):
        if not (root / name).is_file():
            raise ValueError("Missing native POSIX compatibility artifact")
    recovery_readiness.policy()
    for name in ("homelab/recovery_readiness.py", "tools/phase9_failure_trial.py", "tests/test_recovery_readiness.py",
                 ".github/workflows/phase9-failure-recovery.yml", "docs/phase9-recovery-review.md",
                 "docs/validation/phase9-readiness.md", "docs/releases/v0.10.0-rc.1.md"):
        if not (root / name).is_file():
            raise ValueError("Missing failure-recovery readiness artifact")
    return "PASS: Phase 9 compatibility and failure-review contracts; unverified hardware/migration gates remain blocking."


if __name__ == "__main__":
    try:
        print(validate_phase9())
    except (OSError, ValueError, TypeError):
        print("FAIL: Phase 9 portability contract validation failed", file=sys.stderr)
        raise SystemExit(1)
