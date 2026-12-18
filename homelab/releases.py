"""Read-only release assessment and reproducible, tracked-source installation kits."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tarfile
import zipfile

from . import __version__
from .config import ROOT, load_json, need
from .io import write_private
from .privatefs import safe_path
from .recovery_readiness import policy as recovery_policy

CONTRACT = 'production-release-preparation-v1'
INSTALLER_SCOPE = 'local-installation-toolkit'
INSTALLER_VERSION = '1.0.1'
INSTALLER_ENTRYPOINTS = {'Start-HomeLab.cmd', 'Start-HomeLab-WSL.cmd', 'Start-HomeLab-WSL.ps1',
                         'homelab_cli.py', 'bootstrap.sh', 'bootstrap.ps1', 'setup-windows.ps1'}
INSTALLER_DIGEST = '949b65040b9ba7247642eeda2cbb2dd899de253f5a69b4fd060309bce84e691e'
ADDITIONAL_GATES = [
    'phase8-external-access-policy-and-client-acceptance',
    'maintained-secret-scanner-and-full-history-review',
    'current-image-dependency-and-license-review',
    'annotated-synthetic-application-screenshots',
    'independent-new-user-full-installation-and-operations',
]
FIRST_RUN_CHECKS = {'private_parent_created', 'existing_parent_refused', 'source_archive_reproducible', 'extracted_source_checksums', 'extracted_version', 'catalog',
                    'configure_from_example', 'validate_private_settings', 'deterministic_nonexecuting_plan',
                    'settings_no_overwrite', 'production_gate_preserved'}


def policy():
    value = load_json(ROOT/'modules/releases/production.json')
    need(value == {
        'contract': CONTRACT, 'recovery_release': 'v0.10.0-rc.1',
        'recovery_controller': '9f5a6fc60c4ef66389b8d0a1e789817981b815ee',
        'recovery_review_sha256': '66219b251c8c1759df70219d85dfaf9a35b30c1654abe8e180a16a53b45fb53a',
        'stable_publication_allowed': False, 'additional_gates': ADDITIONAL_GATES,
    }, 'Changed production acceptance requires an implemented evidence review')
    return value


def assess(review_path: Path):
    specification = policy()
    need(review_path.is_file() and not review_path.is_symlink() and review_path.stat().st_size < 100000,
         'Select the published Phase 9 readiness JSON')
    payload = review_path.read_bytes()
    need(hashlib.sha256(payload).hexdigest() == specification['recovery_review_sha256'],
         'Published Phase 9 readiness checksum mismatch')
    review = json.loads(payload)
    expected = recovery_policy()['unverified_gates']
    need(review['controller_commit'] == specification['recovery_controller']
         and review['blocking_gates'] == [{'id': name, 'status': 'unverified'} for name in expected]
         and review['phase9_complete'] is False and review['ready_for_phase10'] is False,
         'Recovery review source or acceptance changed')
    return {'kind': 'homelab-production-release-assessment', 'contract': CONTRACT,
            'version': __version__, 'status': 'blocked', 'stable_publication_allowed': False,
            'recovery_evidence_release': specification['recovery_release'],
            'recovery_review_sha256': specification['recovery_review_sha256'],
            'blocking_gates': review['blocking_gates'] + [
                {'id': name, 'status': 'unverified'} for name in ADDITIONAL_GATES],
            'phase9_complete': False, 'phase10_complete': False,
            'security_review_evidence_supplied': False,
            'assessment_scope': 'base prerequisites; current security review is a separate explicit report',
            'production_recovery_certified': False, 'mutations_to_services': False}


def git(root, *arguments):
    result = subprocess.run(['git', '-C', str(root), *arguments], capture_output=True, timeout=60)
    need(result.returncode == 0, 'Git source unavailable; use an exact reviewed checkout')
    return result.stdout


def source_files(root=ROOT):
    """Export one clean commit; never read ignored/untracked application files."""
    need(not git(root, 'status', '--porcelain', '--untracked-files=all'),
         'Commit reviewed changes and remove untracked inputs before packaging')
    commit = git(root, 'rev-parse', 'HEAD').decode().strip()
    need(re.fullmatch('[a-f0-9]{40}', commit), 'Exact source commit required')
    modes, object_ids = {}, {}
    for row in git(root, 'ls-tree', '-rz', '--full-tree', commit).split(b'\0'):
        if not row:
            continue
        metadata, raw_name = row.split(b'\t', 1)
        mode, kind, object_id = metadata.decode().split()
        name = raw_name.decode('utf-8')
        need(mode in ('100644', '100755') and kind == 'blob', 'Linked/submodule release entries require review')
        portable_name(name)
        modes[name] = int(mode, 8)
        object_ids[name] = object_id
    need(len({name.casefold() for name in modes}) == len(modes), 'Case-colliding source paths require review')
    need(0 < len(modes) < 10000, 'Unexpected source size')
    # Export attributes must not inherit the user's Windows CRLF preference.
    # These are per-command overrides, never persistent Git configuration.
    payload = git(root, '-c', 'core.autocrlf=false', '-c', 'core.eol=lf', 'archive', '--format=tar', commit)
    need(len(payload) <= 32*1024**2, 'Source archive exceeds reviewed bound')
    files = {}
    with tarfile.open(fileobj=io.BytesIO(payload), mode='r:') as archive:
        for member in archive:
            if member.isdir():
                continue
            need(member.isfile() and member.name in modes and member.name not in files
                 and member.size <= 4*1024**2, 'Unsupported or oversized archive member')
            files[member.name] = archive.extractfile(member).read()
            blob = files[member.name]
            need(hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest() == object_ids[member.name],
                 'Git archive transformed source bytes; review export attributes')
    need(set(files) == set(modes), 'Git export exclusions or missing source require review')
    return commit, files, modes


def scan_source(files):
    # Load the reviewed existing guard by path, avoiding unrelated installed modules.
    specification = importlib.util.spec_from_file_location('release_publication_guard', ROOT/'tools/check_publication.py')
    scanner = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(scanner)
    for name, payload in files.items():
        try:
            content = payload.decode('utf-8')
        except UnicodeDecodeError:
            need(False, 'Binary release member needs a separate publication review')
        need(not scanner.inspect_text(name, content), 'Source publication guard refused a member; values are withheld')


def portable_name(name):
    path = PurePosixPath(name)
    reserved = {'con', 'prn', 'aux', 'nul', *('com'+str(number) for number in range(1,10)),
                *('lpt'+str(number) for number in range(1,10))}
    need(not path.is_absolute() and path.parts and '..' not in path.parts and path.as_posix() == name
         and not any(character in name for character in '\\:*?"<>|')
         and not any(ord(character) < 32 for character in name)
         and all(not part.endswith(('.', ' ')) and part.split('.')[0].casefold() not in reserved for part in path.parts),
         'Unsafe or nonportable release member path')


def inventory(files):
    images, actions, unlocked_actions, package_locks = {}, {}, [], []
    for name, payload in sorted(files.items()):
        text = payload.decode('utf-8')
        if name.startswith('modules/') and (name.endswith('.json') or '/Dockerfile' in name):
            for image in re.findall(r'[A-Za-z0-9][A-Za-z0-9_./:-]*@sha256:[a-f0-9]{64}', text):
                images.setdefault(image, []).append(name)
        if name.startswith('.github/workflows/'):
            for action in re.findall(r'^\s*-?\s*uses:\s*([^\s#]+)', text, re.M):
                actions.setdefault(action, []).append(name)
                if not action.startswith('./') and not re.fullmatch(r'[\w.-]+/[\w./-]+@[a-f0-9]{40}', action):
                    unlocked_actions.append({'source': name, 'reference': action})
        if name.endswith('package-lock.json'):
            lock = json.loads(text)
            package_locks.append({'source': name, 'sha256': hashlib.sha256(payload).hexdigest(),
                                  'lockfile_version': lock.get('lockfileVersion'),
                                  'package_count': len(lock.get('packages', {}))})
    build = json.loads(files.get('modules/code-server/build.json', b'{}'))
    return {'kind': 'homelab-source-dependency-inventory', 'contract': CONTRACT,
            'python_cli_third_party_packages_required': [],
            'digest_references': [{'reference': image, 'sources': sorted(set(paths)),
                                   'usage':('module-or-build' if any(not path.startswith('modules/releases/') for path in paths)
                                            else 'recovery-or-candidate-only')}
                                  for image, paths in sorted(images.items())],
            'ci_actions': [{'reference': action, 'sources': sorted(set(paths))} for action, paths in sorted(actions.items())],
            'unpinned_ci_actions': unlocked_actions, 'package_locks': package_locks,
            'unversioned_build_packages': build.get('apt_packages', []),
            'scope': 'static source inventory; not an installed-image SBOM or vulnerability/license clearance',
            'vulnerabilities_checked': False, 'third_party_licenses_cleared': False,
            'reproducible_custom_image_builds_certified': False}


def installer_digest(files):
    """Hash exact application, image, catalog and launcher inputs for the installer."""
    selected = {}
    for name, data in files.items():
        if name in ('homelab/releases.py', 'homelab/security_review.py'):
            continue
        if name.startswith(('homelab/', 'modules/', 'catalog/')) or name in INSTALLER_ENTRYPOINTS:
            selected[name] = hashlib.sha256(data).hexdigest()
    return hashlib.sha256(json_bytes(selected)).hexdigest()


def check_installer(files, version):
    need(version == __version__ == INSTALLER_VERSION and INSTALLER_ENTRYPOINTS <= files.keys()
         and installer_digest(files) == INSTALLER_DIGEST, 'Local installer inputs differ from reviewed version')
    metadata = json.loads(files['docs/release-support.json'])
    need(metadata['version'] == json.loads(files['catalog/services.json'])['release'] == version
         and f'__version__ = "{INSTALLER_VERSION}"'.encode() in files['homelab/__init__.py']
         and metadata['release_scope'] == INSTALLER_SCOPE
         and metadata['stable_publication_allowed'] is False
         and metadata['phase10_complete'] is False
         and metadata['general_catalog_installer'] is False
         and metadata['module_support'] == 'experimental-with-recorded-profiles'
         and files.get(f'docs/releases/v{INSTALLER_VERSION}.md') and files.get('docs/local-install.md'),
         'Local installer scope, version or support record changed')


def source_manifest(files, commit, version):
    manifest = {'kind': 'homelab-source-release-manifest', 'contract': CONTRACT,
                'version': version, 'source_commit': commit, 'stable_publication_allowed': False,
                'files': {name: hashlib.sha256(payload).hexdigest() for name, payload in sorted(files.items())}}
    if version == INSTALLER_VERSION:
        manifest.update(release_scope=INSTALLER_SCOPE, production_approved=False,
                        installer_inputs_sha256=INSTALLER_DIGEST)
    return manifest


def archive_bytes(files, modes, commit, version):
    if version == INSTALLER_VERSION:
        check_installer(files, version)
    else:
        need(re.fullmatch(r'\d+\.\d+\.\d+-(?:alpha|rc)\.\d+', version),
             'Unsupported release scope. Full production approval remains blocked.')
    need('RELEASE-MANIFEST.json' not in files and len({name.casefold() for name in files}) == len(files),
         'Reserved manifest or case-colliding member')
    for name in files:
        portable_name(name)
    manifest = source_manifest(files, commit, version)
    members = {**files, 'RELEASE-MANIFEST.json': json_bytes(manifest)}
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_STORED) as archive:
        for name, payload in sorted(members.items()):
            info = zipfile.ZipInfo('HomeLab-SelfHosting-'+version+'/'+name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | (modes.get(name, 0o644) & 0o777)) << 16
            archive.writestr(info, payload)
    return output.getvalue()


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False)+'\n').encode()


def verify_first_run(reports, controller_sha):
    need(re.fullmatch('[a-f0-9]{40}', controller_sha) and len(reports) == 3, 'Exact controller and all three actual first-run targets required')
    targets, archives = set(), set()
    for proof in reports:
        target = proof.get('target')
        need(target in ('windows','linux','macos') and target not in targets, 'Missing or duplicate first-run target')
        need(proof.get('kind') == 'homelab-release-first-run-proof' and proof.get('contract') == CONTRACT
             and proof.get('version') == __version__ and proof.get('controller_commit') == controller_sha,
             'First-run evidence source mismatch')
        need(isinstance(proof.get('checks'), dict) and set(proof['checks']) == FIRST_RUN_CHECKS
             and all(value is True for value in proof['checks'].values()), 'Incomplete first-run evidence')
        need(all(proof.get(name) is False for name in ('application_installation_tested','services_changed','phase10_complete')),
             'First-run proof overstates application or stable acceptance')
        need(isinstance(proof.get('source_archive_sha256'), str)
             and re.fullmatch('[a-f0-9]{64}', proof['source_archive_sha256']), 'Source archive checksum missing')
        targets.add(target); archives.add(proof['source_archive_sha256'])
    need(len(archives) == 1, 'Source ZIP bytes differ across native platforms')
    return {'kind':'homelab-release-first-run-summary','contract':CONTRACT,'controller_commit':controller_sha,
            'version':__version__,'targets':sorted(targets),'checks_per_target':len(FIRST_RUN_CHECKS),
            'source_archive_sha256':next(iter(archives)),'source_reproducible_across_three_platforms':True,
            'application_installation_tested':False,'phase10_complete':False,'stable_publication_allowed':False}


def package(destination: Path, recovery_review: Path):
    assessment = assess(recovery_review)
    installer = __version__ == INSTALLER_VERSION
    if installer:
        assessment.update(release_scope=INSTALLER_SCOPE, production_approved=False)
    commit, files, modes = source_files()
    scan_source(files)
    need(files['homelab/__init__.py'] == (ROOT/'homelab/__init__.py').read_bytes(), 'Running/source version mismatch')
    need(b'MIT License' in files.get('LICENSE', b''), 'Project license missing')
    dependencies = inventory(files)
    need(not dependencies['unpinned_ci_actions'], 'Review unpinned workflow actions before packaging')
    archive = archive_bytes(files, modes, commit, __version__)
    destination = safe_path(destination)
    need(not destination.exists() and destination.parent.is_dir(), 'Select a new release directory under an existing outside-Git parent')
    destination.mkdir(mode=0o700)
    artifacts = {'HomeLab-SelfHosting-'+__version__+'.zip': archive,
                 'dependency-inventory.json': json_bytes(dependencies),
                 'release-readiness.json': json_bytes({**assessment, 'source_commit': commit})}
    artifacts['SHA256SUMS'] = ''.join(hashlib.sha256(data).hexdigest()+'  '+name+'\n' for name, data in sorted(artifacts.items())).encode()
    for name, payload in artifacts.items():
        descriptor = os.open(destination/name, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    return {'kind': 'homelab-local-installer' if installer else 'homelab-prerelease-source-package', 'contract': CONTRACT, 'version': __version__,
            'source_commit': commit, 'file_count': len(files), 'artifact_count': len(artifacts),
            'source_archive_sha256': hashlib.sha256(archive).hexdigest(),
            'stable_publication_allowed': False, 'phase10_complete': False, 'services_changed': False}
