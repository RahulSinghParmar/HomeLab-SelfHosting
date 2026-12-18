"""Offline contract for source-only production release preparation."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from homelab import __version__, releases, security_review, operator_walkthrough
from tools.release_handoff_trial import support
from tools.production_acceptance_trial import policy as acceptance_policy


def validate_phase10(root=ROOT):
    if __version__ != '1.0.1': raise ValueError('Phase 10 version drift')
    support(root)
    acceptance_policy(root)
    for relative in ('docs/production-acceptance.md','docs/validation/production-acceptance.json',
                     'tests/test_production_acceptance.py','.github/workflows/production-acceptance.yml'):
        if not (root/relative).is_file(): raise ValueError('Missing acceptance reconciliation artifact')
    for relative in ('docs/maintenance-guide.md','docs/release-support.md','docs/release-support.json',
                     'docs/validation/release-handoff.md','docs/releases/v1.0.0-rc.1.md',
                     'docs/releases/v1.0.1.md','Start-HomeLab-WSL.cmd','Start-HomeLab-WSL.ps1',
                     '.github/workflows/release-handoff.yml','tests/test_release_handoff.py'):
        if not (root/relative).is_file(): raise ValueError('Missing release handoff artifact')
    releases.policy()
    security_review.policy()
    operator_walkthrough.policy()
    for relative in ('homelab/security_upgrades.py','tools/security_candidate_trial.py',
                     'tools/stateful_security_trial.py','modules/releases/security-upgrades.json',
                     '.github/workflows/security-candidates.yml','.github/workflows/stateful-security-upgrades.yml',
                     'tests/test_stateful_security.py','docs/validation/security-upgrades.md',
                     'docs/validation/security-candidates.md','docs/releases/v1.0.0-alpha.4.md'):
        if not (root/relative).is_file():raise ValueError('Missing stateful remediation artifact')
    for relative in ('homelab/releases.py','modules/releases/production.json','tests/test_release_preparation.py',
                     'tools/release_user_trial.py','.github/workflows/release-readiness.yml',
                     'docs/first-run.md','docs/operations.md','docs/troubleshooting.md','docs/upgrade-rollback.md',
                     'docs/production-release.md','docs/validation/production-release.md','docs/releases/v1.0.0-alpha.1.md'):
        if not (root/relative).is_file(): raise ValueError('Missing Phase 10 preparation artifact')
    for relative in ('homelab/security_review.py','tools/security_review_trial.py','tools/portainer_tls_trial.py',
                     'modules/releases/security-tools.json','modules/releases/scanner-triage.json',
                     '.github/workflows/security-review.yml','tests/test_security_review.py','tests/test_portainer_tls.py',
                     'docs/security-review.md','docs/validation/security-review.md','docs/releases/v1.0.0-alpha.2.md'):
        if not (root/relative).is_file(): raise ValueError('Missing Phase 10 review artifact')
    workflow=(root/'.github/workflows/release-readiness.yml').read_text()
    for required in ('contents: read','ubuntu-latest, windows-latest, macos-latest','persist-credentials: false',
                     'tools/release_user_trial.py','v0.10.0-rc.1','--pattern phase9-readiness.json'):
        if required not in workflow: raise ValueError('First-run workflow scope drift')
    for relative in ('homelab/operator_walkthrough.py','tools/operator_walkthrough_trial.py',
                     'tools/operator_browser.mjs','.github/workflows/operator-walkthrough.yml',
                     'modules/releases/walkthrough.json','tests/test_operator_walkthrough.py',
                     'docs/new-user-walkthrough.md','docs/validation/operator-walkthrough.md',
                     'docs/releases/v1.0.0-alpha.3.md'):
        if not (root/relative).is_file(): raise ValueError('Missing scoped operator walkthrough artifact')
    security=(root/'.github/workflows/security-review.yml').read_text(encoding='utf-8')
    if security.count('fetch-depth: 0')!=2:
        raise ValueError('Source scanning and historical triage verification require full Git history')
    if 'options: [full, source-only, tls-only]' not in security or security.count("if: inputs.component == 'full'")!=2:
        raise ValueError('Partial security modes cannot replace the full review')
    return 'PASS: Phase 10 source preparation contract; stable acceptance remains blocked.'


if __name__=='__main__':
    try: print(validate_phase10())
    except (ValueError,OSError,TypeError):
        print('FAIL: Phase 10 preparation contract',file=sys.stderr)
        raise SystemExit(1)
