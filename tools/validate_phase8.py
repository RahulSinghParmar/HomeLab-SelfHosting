"""Offline artifact and interface gate for the first remote-access milestone."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from homelab import __version__, remote_access


def validate_phase8(root: Path = ROOT) -> str:
    if __version__ != "0.9.0-alpha.1":
        raise ValueError("Phase 8 release version drift")
    for relative in (
        "homelab/remote_access.py", "tests/test_remote_access.py",
        "docs/remote-access-discovery.md", "docs/validation/remote-access-discovery.md",
        "docs/releases/v0.9.0-alpha.1.md",
    ):
        if not (root / relative).is_file():
            raise ValueError("Missing Phase 8 discovery artifact")
    cli = (root / "homelab/cli.py").read_text(encoding="utf-8")
    if "'remote-access'" not in cli or "'--probe-public'" not in cli:
        raise ValueError("Missing explicit discovery interface or public-probe opt-in")
    if remote_access.CONTRACT != "phase8-remote-access-discovery-v1":
        raise ValueError("Unsupported Phase 8 discovery contract")
    return "PASS: Phase 8 read-only exposure discovery; provider changes and remote-client acceptance remain pending."


if __name__ == "__main__":
    try:
        print(validate_phase8())
    except (OSError, ValueError) as error:
        print("FAIL: " + str(error), file=sys.stderr)
        raise SystemExit(1)
