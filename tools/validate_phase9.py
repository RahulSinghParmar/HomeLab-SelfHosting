"""Offline gate for the first bounded tagged-source portability milestone."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from homelab import __version__, portability


def validate_phase9(root=ROOT):
    if __version__ != "0.10.0-alpha.1":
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
    return "PASS: Phase 9 tagged core portability and bounded Paperless clean-runner recovery contracts; full phase/platform recovery remains open."


if __name__ == "__main__":
    try:
        print(validate_phase9())
    except (OSError, ValueError, TypeError):
        print("FAIL: Phase 9 portability contract validation failed", file=sys.stderr)
        raise SystemExit(1)
