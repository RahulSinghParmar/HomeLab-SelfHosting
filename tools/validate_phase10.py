"""Offline contract for source-only production release preparation."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from homelab import __version__, releases


def validate_phase10(root=ROOT):
    if __version__ != '1.0.0-alpha.1': raise ValueError('Phase 10 version drift')
    releases.policy()
    for relative in ('homelab/releases.py','modules/releases/production.json','tests/test_release_preparation.py',
                     'tools/release_user_trial.py','.github/workflows/release-readiness.yml',
                     'docs/first-run.md','docs/operations.md','docs/troubleshooting.md','docs/upgrade-rollback.md',
                     'docs/production-release.md','docs/validation/production-release.md','docs/releases/v1.0.0-alpha.1.md'):
        if not (root/relative).is_file(): raise ValueError('Missing Phase 10 preparation artifact')
    workflow=(root/'.github/workflows/release-readiness.yml').read_text()
    for required in ('contents: read','ubuntu-latest, windows-latest, macos-latest','persist-credentials: false',
                     'tools/release_user_trial.py','v0.10.0-rc.1','--pattern phase9-readiness.json'):
        if required not in workflow: raise ValueError('First-run workflow scope drift')
    return 'PASS: Phase 10 source preparation contract; stable acceptance remains blocked.'


if __name__=='__main__':
    try: print(validate_phase10())
    except (ValueError,OSError,TypeError):
        print('FAIL: Phase 10 preparation contract',file=sys.stderr)
        raise SystemExit(1)
