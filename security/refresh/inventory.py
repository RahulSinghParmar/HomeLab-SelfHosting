"""Bind each final image to the exact CycloneDX member from its producing job."""
from collections import Counter
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

from homelab.config import need
from security.kuma_updates import report as previous
from security.node_updates.report import JOBS, _member
from security.reconcile import summarize

HERE = Path(__file__).resolve().parent
REPORTS = HERE.parents[1] / 'docs/validation'
HISTORY = '06bcd9d40c233345acf12aebcf255943e2bbd65683a96c036383143be538525a'
ARCHIVES = '3ad9638b36686eb34f7421b77cf63044cad5da80a081da3478a9df0a512e8812'


def digest(data):
    return sha256(data).hexdigest()


def locked(path, checksum):
    data = path.read_bytes().replace(b'\r\n', b'\n')
    need(digest(data) == checksum, 'Pinned evidence changed')
    return json.loads(data)


def roster():
    rows, _ = previous.baseline()
    prior = locked(REPORTS / 'kuma-dependency-security.json', HISTORY)
    need(prior['previous_summary'] == summarize(rows.values()), 'Prior comparison changed')
    kuma = prior['kuma']
    rows[previous.ROLE].update(
        image_id=kuma['images']['candidate'],
        severity_counts=kuma['scans']['candidate']['vulnerability_counts'],
        critical_occurrences=[v for v in kuma['remaining_high_or_critical'] if v['severity'] == 'CRITICAL'])
    need(summarize(rows.values()) == prior['summary'], 'Unexpected comparison totals')
    # The historical comparisons replaced counts and IDs, but left the original
    # provenance on some rows. Match the final output ID, including companion roles.
    images = {r['image_id']: r for r in rows.values()}
    need(len(images) == len(rows), 'Ambiguous image role')
    overlays = [('kuma', kuma)]
    for name in ('media-dependency', 'cross-spawn', 'go-runtime'):
        overlays.extend(json.loads((REPORTS / (name + '-security.json')).read_bytes())['profiles'].items())
    for name, profile in overlays:
        for variant, image in profile['images'].items():
            if image in images and variant.startswith('candidate'):
                member = f'{name}-{variant}-sbom.json'
                images[image].update(sbom_artifact_member=member, producer=profile['controller_commit'],
                                     sbom_member_sha256=profile['member_sha256'][member],
                                     source_job_url=profile['job'])
    archives = locked(HERE / 'archives.json', ARCHIVES)
    need(set(archives) == {r['source_job_url'] for r in rows.values()} and
         all(JOBS.fullmatch(url) for url in archives), 'Job coverage differs')
    return rows, archives


def read_inventory(blob, archive, row):
    need(len(blob) == archive['size'] and digest(blob) == archive['sha256'], 'Archive mismatch')
    name = row['sbom_artifact_member']
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        need(z.namelist().count(name) == 1 and 0 < z.getinfo(name).file_size <= 50_000_000,
             'Unexpected inventory member')
        data = z.read(name)
    need(digest(data) == row['sbom_member_sha256'], 'Inventory digest mismatch')
    obj = _member(name, data, {})
    bom = obj['sbom']
    need(obj['built_image_id'] == row['image_id'] == bom['metadata']['component']['name']
         and obj['controller_commit'] == row['producer'] and obj['production_data_used'] is False
         and obj['legal_clearance'] is False and bom['bomFormat'] == 'CycloneDX'
         and bom['components'], 'Wrong inventory source')
    return bom


def fingerprint(rows):
    return Counter((v['package'], v['installed'], v['id']) for v in rows)


def change(before, after):
    old, new = fingerprint(before), fingerprint(after)
    return {label: [list(v) for v in sorted(items.elements())]
            for label, items in [('newly_reported', new - old), ('no_longer_reported', old - new)]}
