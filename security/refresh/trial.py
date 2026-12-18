"""Hosted inventory rescan. Only the download step receives a read-only job token."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab import security_review
from homelab.config import need
from security.custom_images.builder import file_sha
from security.refresh import inventory
from tools.security_review_trial import install


def fetch(root):
    _, archives = inventory.roster()
    root.mkdir(mode=0o700)
    for a in archives.values():
        url = 'repos/RahulSinghParmar/HomeLab-SelfHosting/actions/artifacts/{}/zip'.format(a['id'])
        data = subprocess.check_output(['gh', 'api', url], timeout=90)
        need(len(data) == a['size'] and inventory.digest(data) == a['sha256'], 'Unexpected artifact')
        (root / a['sha256']).write_bytes(data)


def database(work):
    return {p.name: file_sha(p) for p in (work / 'cache/db').iterdir() if p.is_file()}


def scan(root):
    rows, archives = inventory.roster()
    work = root / 'scan'
    work.mkdir(mode=0o700)
    scanner = install('trivy', work)
    env = {'PATH': os.environ['PATH'], 'HOME': str(work), 'TRIVY_CACHE_DIR': str(work / 'cache')}
    (work / 'empty.yaml').write_text('{}\n')
    (work / 'empty.ignore').write_bytes(b'')
    base = [scanner, 'sbom', '--config', 'empty.yaml', '--ignorefile', 'empty.ignore',
            '--disable-telemetry', '--no-progress']
    subprocess.run(base + ['--download-db-only'], cwd=work, env=env, check=True, timeout=600)
    frozen = database(work)
    need({'trivy.db', 'metadata.json'} <= set(frozen), 'Missing scanner database')
    updated = json.loads((work / 'cache/db/metadata.json').read_bytes())['UpdatedAt']
    result = dict(controller=os.environ['GITHUB_SHA'], history=inventory.HISTORY,
                  archives=inventory.ARCHIVES, database=frozen, database_updated=updated,
                  scanner=security_review.policy()['trivy']['version'], roles=[],
                  started=datetime.now(timezone.utc).isoformat(), services_changed=False,
                  live_images_scanned=False, stable_publication_allowed=False)
    for role, row in rows.items():
        a = archives[row['source_job_url']]
        bom = inventory.read_inventory((root / a['sha256']).read_bytes(), a, row)
        (work / 'inventory.json').write_text(json.dumps(bom), encoding='utf-8')
        print('Scanning', role, flush=True)
        path = work / f"result-{len(result['roles'])}.json"
        subprocess.run(base + ['--skip-db-update', '--list-all-pkgs', '--format', 'json',
                               '--output', path, 'inventory.json'],
                       cwd=work, env=env, check=True, timeout=240)
        raw = json.loads(path.read_bytes())
        data = security_review.reduce_trivy(raw)
        security_review.validate_reduced(data)
        need(data['package_count'] > 0, 'Empty package scan')
        print(data['package_count'], data['vulnerability_counts'], flush=True)
        result['roles'].append(dict(role=role, image_id=row['image_id'],
                                    member=row['sbom_member_sha256'], scan=data))
    need(database(work) == frozen, 'Scanner database changed')
    result['finished'] = datetime.now(timezone.utc).isoformat()
    (root / 'refresh.json').write_text(json.dumps(result, sort_keys=True), encoding='utf-8')


if __name__ == '__main__':
    need(os.getenv('GITHUB_ACTIONS') == 'true' and os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted'
         and os.getenv('RUNNER_OS') == 'Linux'
         and os.getenv('GITHUB_REPOSITORY') == 'RahulSinghParmar/HomeLab-SelfHosting'
         and os.getenv('GITHUB_REF') == 'refs/heads/main', 'Use the hosted main workflow')
    {'fetch': fetch, 'scan': scan}[sys.argv[1]](Path(os.environ['RUNNER_TEMP']) / 'refresh')
