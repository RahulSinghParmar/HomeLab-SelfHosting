"""Read only the authenticated trial ZIPs. Do not contact a registry or Docker."""
import io
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from homelab.config import need
from security.node_updates.report import _member
from security.refresh import inventory
from security.trixie_updates import build, verify

HERE = Path(__file__).resolve().parent
LOCK = '818070b637da01009b14c5b5462da95080a06ec0368beb0d6f8136b1869b2d13'
FILES = {'before-sbom.json','after-sbom.json','proof.json'}


def read(path,meta):
    need(path.is_file() and not path.is_symlink() and path.stat().st_size==meta['size']<=20_000_000,
         'Missing original job archive or size differs')
    raw = path.read_bytes()
    need(build.sha(raw)==meta['archive'], 'Archive SHA-256 mismatch')
    hashes = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        need(len(z.infolist())==len(FILES) and set(z.namelist())==FILES and
             all(0 < m.file_size <= 50_000_000 and not m.flag_bits & 1 for m in z.infolist()),
             'Unexpected trial archive members')
        data = {key:_member(key,z.read(key),hashes) for key in sorted(FILES)}
    return data['proof.json'],{phase:data[phase+'-sbom.json'] for phase in verify.PHASES},hashes


def compare(folder, profile, meta, row):
    need(inventory.JOBS.fullmatch(meta['job']) and meta['name']=='trixie-'+profile,
         'Wrong job or artifact')
    proof, sboms, hashes = read(folder/(profile+'.zip'),meta)
    scans, removed = verify.verify(profile,meta['commit'],proof,sboms,row)
    details = {k:proof[k] for k in ('contexts','images','database','scanner','completed','checks',
                                    'supporting','package_changes','details')}
    summaries = {phase:{k:scan[k] for k in ('vulnerability_counts','package_count',
                                           'canonical_report_sha256','license_occurrences')}
                 for phase,scan in scans.items()}
    critical = {phase:[v for v in scan['vulnerabilities'] if v['severity']=='CRITICAL']
                for phase,scan in scans.items()}
    return dict(**details, **meta, role=list(build.ROLES[profile]), member_sha256=hashes, scans=summaries,
                prior_image_id=row['image_id'], prior_counts=row['severity_counts'],
                prior_inventory_sha256=row['sbom_member_sha256'],
                baseline_change=inventory.change(row['critical_occurrences'],critical['before']),
                removed_high_or_critical=removed, added_high_or_critical=[],
                critical_occurrences=critical, checks_passed=len(proof['checks']))


def summarize(profiles):
    rows = verify.history_rows()
    previous = inventory.summarize(rows.values())
    need(set(profiles)==set(build.ROLES), 'Missing role')
    matched = {}
    for phase in verify.PHASES:
        for name,role in build.ROLES.items():
            result = profiles[name]
            row = rows[role]
            need(tuple(result['role'])==role and result['prior_image_id']==row['image_id']
                 and result['prior_inventory_sha256']==row['sbom_member_sha256'], 'Role substitution')
            row.update(severity_counts=result['scans'][phase]['vulnerability_counts'],
                       critical_occurrences=result['critical_occurrences'][phase])
        subset = [rows[role] for role in build.ROLES.values()]
        matched[phase] = {level:sum(r['severity_counts'][level] for r in subset)
                          for level in ('CRITICAL','HIGH','MEDIUM','LOW','UNKNOWN')}
    return dict(previous_summary=previous, paired_totals=matched, summary=inventory.summarize(rows.values()),
                retained_inventory_roles=len(rows)-len(profiles),
                application_checks=sum(v['checks_passed'] for v in profiles.values()),
                same_cve_database_as_refresh=all(v['database']['db']['trivy.db']==
                    build.history()['refresh']['database']['trivy.db'] for v in profiles.values()))


def review(folder):
    sources = inventory.locked(HERE/'inputs.json',LOCK)
    need(set(sources)==set(build.ROLES) and len({v['job'] for v in sources.values()})==len(sources),
         'Incomplete or duplicate jobs')
    rows = verify.history_rows()
    profiles = {name:compare(folder,name,sources[name],rows[role]) for name,role in build.ROLES.items()}
    return dict(kind='trixie-security-review-v1',platform='linux/amd64',profiles=profiles,
                previous_lf_sha256=build.HISTORY, inputs_lf_sha256=LOCK,
                **summarize(profiles), **dict.fromkeys(verify.FALSE,False),
                production_approved=False, legal_clearance=False, live_images_scanned=False,
                automatic_promotion_allowed=False, interrupted_migration_tested=False)


if __name__=='__main__':
    print(json.dumps(review(Path(sys.argv[1])),sort_keys=True,indent=2,allow_nan=False))
