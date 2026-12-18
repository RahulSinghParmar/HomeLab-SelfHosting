"""Offline verification of GitHub ZIP artifacts and cumulative candidate accounting."""
import argparse
from datetime import datetime, timedelta
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from homelab.config import need
from security.media_updates import verify as rules
from security.node_updates.report import JOBS, ROLES, _member
from security.reconcile import reconcile, summarize

PREVIOUS = 'f5bd097b1194cc4ffc05ff2cc7cde13547ce58edc094a1423b2ba9941e991503'
MEDIA = {'lidarr':(4,'media-index','after-lidarr'), 'bazarr':(4,'media-video','after-bazarr'),
         'immich':(2,'immich','after-machine_learning'), 'server':(2,'immich','after-server')}


def baseline():
    history = reconcile()
    rows = {(r['batch'],r['profile'],r['variant']):r for r in history['roles']}
    raw = (ROOT/'docs/validation/node-dependency-security.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha256(raw).hexdigest()==PREVIOUS,'Previous evidence changed')
    prior = json.loads(raw)
    for name,role in ROLES.items():
        job = prior['profiles'][name]
        rows[role].update(image_id=job['images']['candidate'], severity_counts=job['severity_counts']['candidate'],
                          critical_occurrences=job['candidate_critical_rows'])
    need(summarize(rows.values())==prior['summary'], 'Previous comparison changed')
    return rows


def archive(name, source):
    file,producer,url,checksum = source
    path = Path(file)
    need(JOBS.fullmatch(url) and re.fullmatch(r'[0-9a-f]{40}',producer)
         and path.is_file() and not path.is_symlink() and path.stat().st_size<=40_000_000, 'Invalid artifact')
    data = path.read_bytes()
    need(sha256(data).hexdigest()==checksum, 'Artifact ZIP digest mismatch')
    expected = {name+'-proof.json'} | {name+'-'+k+'-sbom.json' for k in rules.KEYS[name]}
    digests = {}
    with zipfile.ZipFile(BytesIO(data)) as bundle:
        need(len(bundle.namelist())==len(expected) and set(bundle.namelist())==expected and all(
            not m.flag_bits & 1 and ((m.external_attr>>16)&0o170000) in (0,0o100000)
            and 0<m.file_size<=50_000_000 for m in bundle.infolist()), 'Unexpected archive content')
        items = {f:_member(f,bundle.read(f),digests) for f in expected}
    proof = items[name+'-proof.json']
    sboms = {k:items[name+'-'+k+'-sbom.json'] for k in rules.KEYS[name]}
    rules.verify(name,producer,proof,sboms)
    need(datetime.fromisoformat(proof['scan_time_utc']).utcoffset()==timedelta(0),'Expected UTC')
    return proof, digests


def review(name, source, rows):
    proof, digests = archive(name,source)
    scans = proof['scans']
    report = {k:proof[k] for k in ('controller_commit','lock_sha256','scanner_version','scan_time_utc',
                                   'frozen_databases','policy_input','images','contexts','checks','details')}
    report.update(job=source[2],archive_sha256=source[3],member_sha256=digests,
                  targets_cleared=sorted(rules.TARGETS[name]), promoted=False)
    report['scans'] = {k:{f:s[f] for f in ('vulnerability_counts','canonical_report_sha256','license_occurrences',
                                           'package_count')} for k,s in scans.items()}
    report['comparisons'] = {}
    for suffix in (['','-server'] if name=='immich' else ['']):
        old, new = 'original'+suffix, 'candidate'+suffix
        key = MEDIA['server' if suffix else name]
        row = rows[key]
        before = proof['policy_input']['before']['server' if suffix else 'machine_learning' if name=='immich' else name]
        need(before.replace('docker.io/linuxserver/','lscr.io/linuxserver/')==row['reference'] and
             (row['context_sha256']==proof['contexts'][old]['inputs']['sha256'] if suffix else
              row['image_id']==proof['images'][old]), 'Different historical publisher')
        relevant = [v for v in scans[new]['vulnerabilities'] if v['severity'] in ('HIGH','CRITICAL')]
        report['comparisons'][new] = {
            'role':list(key),'previous_counts':row['severity_counts'],'previous_image_id':row['image_id'],
            'added_high_or_critical':rules.delta(scans[new],scans[old]),
            'removed_high_or_critical':rules.delta(scans[old],scans[new]),
            'remaining_high_or_critical':relevant}
        row.update(image_id=proof['images'][new], severity_counts=scans[new]['vulnerability_counts'],
                   critical_occurrences=[v for v in relevant if v['severity']=='CRITICAL'])
    return report


def report(inputs):
    need(set(inputs)==set(rules.KEYS),'Incomplete verification')
    rows = baseline()
    previous = summarize(rows.values())
    profiles = {k:review(k,v,rows) for k,v in inputs.items()}
    need(len({p['job'] for p in profiles.values()})==len({p['archive_sha256'] for p in profiles.values()})==3,
         'Reused artifact or job')
    return {'kind':'homelab-media-candidate-comparison-v1','platform':'linux/amd64','previous_lf_sha256':PREVIOUS,
            'profiles':profiles,'previous_summary':previous,'summary':summarize(rows.values()),
            'total_recovery_checks':sum(len(p['checks']) for p in profiles.values()),
            'retained_historical_roles':len(rows)-len(MEDIA),'mixed_date_comparison':True,
            'github_job_and_zip_metadata':'operator-supplied','stable_publication_allowed':False,
            'live_images_scanned':False,'automatic_promotion_allowed':False,**dict.fromkeys(rules.SCOPE,False)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for profile in rules.KEYS:
        parser.add_argument('--'+profile,nargs=4,required=True,metavar=('ZIP','PRODUCER','JOB_URL','ZIP_SHA256'))
    args = parser.parse_args()
    print(json.dumps(report(vars(args)),sort_keys=True,indent=2,allow_nan=False))
