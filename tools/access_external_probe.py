"""Run selected credential-free probes from a GitHub-hosted runner."""
from pathlib import Path
import json
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from homelab import access_validation as module
from homelab.io import write_private


def main():
    try:
        plan = module.make_plan(json.loads(os.environ.pop("HOMELAB_REMOTE_ACCESS_SETTINGS")))
        source = os.environ["GITHUB_SHA"]
        if source != os.environ["EXPECTED_SOURCE_SHA"]:
            raise ValueError("Source mismatch")
        report = module.run_probes(plan, vantage="github-hosted", challenge=os.environ["ACCESS_CHALLENGE"], source_sha=source)
        folder = Path(os.environ["RUNNER_TEMP"]) / "access-validation"
        folder.mkdir(mode=0o700)
        write_private(folder / "report.json", report)
        print(json.dumps({"plan_id": plan["plan_id"], "applications": len(report["samples"]),
                          "public_checks_passed": module.probe_passed(report), "credentials_read": False}))
        return 0 if module.probe_passed(report) else 2
    except (OSError, ValueError, KeyError, TypeError):
        print("Access validation failed; inspect configuration and reduced diagnostics without publishing private settings.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
