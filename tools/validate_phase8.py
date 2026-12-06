"""Offline gate for exposure discovery and optional access/mail/identity handoffs."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from homelab import __version__, remote_access, cloudflare_tunnel, optional_integrations, access_validation
from homelab.config import load_json


def validate_phase8(root: Path = ROOT) -> str:
    if __version__ != "0.10.0-alpha.3":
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
        "homelab/optional_integrations.py", "tests/test_optional_integrations.py",
        "modules/optional-integrations/settings.example.json",
        "docs/optional-integrations.md", "docs/validation/optional-integrations.md",
        "docs/releases/v0.9.0-alpha.3.md",
        "homelab/access_validation.py", "tests/test_access_validation.py",
        "modules/remote-access/validation.settings.example.json",
        "modules/remote-access/owner.evidence.example.json",
        "docs/access-validation.md", "docs/validation/access-validation.md",
        "tools/access_external_probe.py", ".github/workflows/remote-access-acceptance.yml",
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
    settings = load_json(root / "modules/optional-integrations/settings.example.json")
    plan = optional_integrations.make_plan(settings)
    if any(settings[name]["enabled"] for name in ("vpn", "smtp", "oauth")):
        raise ValueError("Optional VPN/mail/identity examples must remain disabled")
    if any(plan[name] for name in ("provider_writes_allowed", "configuration_applied",
                                  "credentials_read", "mail_submitted")):
        raise ValueError("Optional integration planning cannot activate accounts or read/send credentials")
    if optional_integrations.CONTRACT != "phase8-optional-integrations-v1" or "'optional-integrations'" not in cli:
        raise ValueError("Missing optional integration contract/interface")
    settings = load_json(root / "modules/remote-access/validation.settings.example.json")
    plan = access_validation.make_plan(settings)
    if plan["credential_reads_allowed"] or plan["application_writes_allowed"]:
        raise ValueError("Access diagnostics cannot read application credentials or mutate configuration")
    owner = load_json(root / "modules/remote-access/owner.evidence.example.json")
    if any(value is not False for checks in owner["results"].values() for value in checks.values()):
        raise ValueError("Owner example cannot claim passing client observations")
    if access_validation.CONTRACT != "phase8-access-validation-v1" or "'access-validation'" not in cli:
        raise ValueError("Missing access acceptance contract/interface")
    return ("PASS: Phase 8 exposure discovery, disabled tunnel/VPN/mail/identity handoffs, bounded "
            "diagnostics and attributed access-validation gates; external application acceptance remains pending.")


if __name__ == "__main__":
    try:
        print(validate_phase8())
    except (OSError, ValueError) as error:
        print("FAIL: " + str(error), file=sys.stderr)
        raise SystemExit(1)
