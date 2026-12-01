"""Offline gate for exposure discovery and the optional tunnel handoff."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from homelab import __version__, remote_access, cloudflare_tunnel
from homelab.config import load_json


def validate_phase8(root: Path = ROOT) -> str:
    if __version__ != "0.9.0-alpha.2":
        raise ValueError("Phase 8 release version drift")
    for relative in (
        "homelab/remote_access.py", "tests/test_remote_access.py",
        "docs/remote-access-discovery.md", "docs/validation/remote-access-discovery.md",
        "docs/releases/v0.9.0-alpha.1.md",
        "homelab/cloudflare_tunnel.py", "tests/test_cloudflare_tunnel.py",
        "docs/cloudflare-tunnel.md", "docs/validation/cloudflare-tunnel.md",
        "modules/cloudflare-tunnel/image-lock.json",
        "modules/cloudflare-tunnel/native.settings.example.json",
        "modules/cloudflare-tunnel/compose.settings.example.json",
        "docs/releases/v0.9.0-alpha.2.md",
    ):
        if not (root / relative).is_file():
            raise ValueError("Missing Phase 8 artifact")
    cli = (root / "homelab/cli.py").read_text(encoding="utf-8")
    if "'remote-access'" not in cli or "'--probe-public'" not in cli:
        raise ValueError("Missing explicit discovery interface or public-probe opt-in")
    if remote_access.CONTRACT != "phase8-remote-access-discovery-v1":
        raise ValueError("Unsupported Phase 8 discovery contract")
    lock = load_json(root / "modules/cloudflare-tunnel/image-lock.json")
    if not re.fullmatch(r"cloudflare/cloudflared:2026\.11\.2@sha256:[0-9a-f]{64}", lock["image"]):
        raise ValueError("Connector image must be the reviewed digest-pinned release")
    if lock["platforms"] != ["linux/amd64", "linux/arm64"]:
        raise ValueError("Connector manifest architecture contract changed")
    for mode in ("native", "compose"):
        settings = load_json(root / f"modules/cloudflare-tunnel/{mode}.settings.example.json")
        plan = cloudflare_tunnel.make_plan(settings)
        if settings["enabled"] or plan["provider_writes_allowed"] or plan["activation_performed"]:
            raise ValueError("Optional tunnel examples must remain disabled and non-activating")
    if "'cloudflare-tunnel'" not in cli:
        raise ValueError("Missing optional connector interface")
    return ("PASS: Phase 8 exposure discovery, public-access documentation and disabled optional "
            "Cloudflare handoff/Compose rendering; provider writes and external acceptance remain pending.")


if __name__ == "__main__":
    try:
        print(validate_phase8())
    except (OSError, ValueError) as error:
        print("FAIL: " + str(error), file=sys.stderr)
        raise SystemExit(1)
