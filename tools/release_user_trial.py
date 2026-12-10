"""Actual offline first-run commands from a verified source ZIP; no Docker access."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from homelab import __version__, releases
from homelab.io import write_private
from homelab.privatefs import safe_path


def trial(work_root, review):
    work_root = safe_path(work_root)
    if work_root.exists(): raise ValueError('Select an absent trial root')
    work_root.mkdir(mode=0o700)
    first = releases.package(work_root/'kit-one', review)
    second = releases.package(work_root/'kit-two', review)
    assert first['source_archive_sha256'] == second['source_archive_sha256']
    archive_path = work_root/'kit-one'/('HomeLab-SelfHosting-'+__version__+'.zip')
    source = work_root/('HomeLab-SelfHosting-'+__version__)
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            path = Path(member.filename)
            assert not path.is_absolute() and '..' not in path.parts and not member.is_dir()
        archive.extractall(work_root)
    manifest = json.loads((source/'RELEASE-MANIFEST.json').read_bytes())
    assert not (source/'.git').exists()
    for relative, expected in manifest['files'].items():
        assert hashlib.sha256((source/relative).read_bytes()).hexdigest() == expected
    platform = 'windows' if sys.platform == 'win32' else 'macos' if sys.platform == 'darwin' else 'linux'
    private_parent = work_root/'private-settings'
    settings = private_parent/'settings.json'
    def cli(*arguments, expected=0):
        result = subprocess.run([sys.executable,'-I','-B',str(source/'homelab_cli.py'),*map(str,arguments)],
                                cwd=source,capture_output=True,timeout=90)
        assert result.returncode == expected, 'First-run command did not meet its declared result'
        return result.stdout
    checks = {'source_archive_reproducible': True, 'extracted_source_checksums': True}
    assert cli('--version').decode().strip() == __version__
    checks['extracted_version'] = True
    catalog = json.loads(cli('catalog','--json'))
    assert catalog
    checks['catalog'] = True
    cli('private-dir','--path',private_parent)
    checks['private_parent_created'] = True
    cli('private-dir','--path',private_parent,expected=2)
    checks['existing_parent_refused'] = True
    cli('configure','--from',source/'examples'/f'{platform}.settings.example.json','--output',settings)
    checks['configure_from_example'] = True
    cli('validate','--config',settings)
    checks['validate_private_settings'] = True
    plan = json.loads(cli('plan','--config',settings,'--json'))
    assert plan['execution_allowed'] is False and plan['deployment_operations'] == []
    assert plan['plan_id'] == json.loads(cli('plan','--config',settings,'--json'))['plan_id']
    checks['deterministic_nonexecuting_plan'] = True
    before = settings.read_bytes()
    cli('configure','--from',source/'examples'/f'{platform}.settings.example.json','--output',settings,expected=2)
    assert before == settings.read_bytes()
    checks['settings_no_overwrite'] = True
    report = work_root/'production-readiness.json'
    cli('release','assess','--recovery-review',review,'--output',report,expected=2)
    readiness = json.loads(report.read_bytes())
    assert readiness['stable_publication_allowed'] is False and len(readiness['blocking_gates']) == 10
    checks['production_gate_preserved'] = True
    return {'kind':'homelab-release-first-run-proof','contract':releases.CONTRACT,
            'controller_commit':first['source_commit'],'version':__version__,'target':platform,
            'checks':checks,'source_archive_sha256':first['source_archive_sha256'],
            'application_installation_tested':False,'services_changed':False,'phase10_complete':False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work-root', type=Path, required=True)
    parser.add_argument('--recovery-review', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        proof = trial(args.work_root, args.recovery_review)
        write_private(args.output,proof)
        print(json.dumps({'passed':True,'checks':len(proof['checks']),'target':proof['target']}))
    except Exception as error:
        print(json.dumps({'passed':False,'error_class':type(error).__name__}),file=sys.stderr)
        raise SystemExit(2)
