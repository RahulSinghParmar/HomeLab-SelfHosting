"""Release source isolation, reproducibility and non-waivable acceptance."""
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest import mock
import zipfile

from homelab import releases as module
from homelab.config import ConfigError
from homelab.privatefs import windows_acl


class ReleasePreparationTests(unittest.TestCase):
    def test_unreviewed_stable_archive_cannot_be_selected(self):
        for version in ('1.0.0', '1.0.1', '1.0.2'):
            with self.subTest(version=version), self.assertRaises(ConfigError):
                module.archive_bytes({}, {}, 'a'*40, version)

    def test_installation_kit_preserves_runtime_and_production_boundaries(self):
        root = module.ROOT
        paths = ['Start-HomeLab.cmd', 'Start-HomeLab-WSL.cmd', 'Start-HomeLab-WSL.ps1',
                 'homelab_cli.py', 'bootstrap.sh', 'bootstrap.ps1',
                 'setup-windows.ps1', 'docs/release-support.json', 'docs/local-install.md',
                 'docs/releases/v1.0.1.md', 'LICENSE']
        for directory in ('homelab', 'modules', 'catalog'):
            paths.extend(p.relative_to(root).as_posix() for p in (root/directory).rglob('*')
                         if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc')
        files = {name: (root/name).read_bytes().replace(b'\r\n', b'\n') for name in paths}
        result = module.archive_bytes(files, {}, 'a'*40, '1.0.1')
        with zipfile.ZipFile(io.BytesIO(result)) as archive:
            manifest = json.loads(archive.read('HomeLab-SelfHosting-1.0.1/RELEASE-MANIFEST.json'))
        self.assertEqual(manifest['release_scope'], 'local-installation-toolkit')
        self.assertEqual(manifest['installer_inputs_sha256'], module.installer_digest(files))
        self.assertFalse(manifest['production_approved'])
        self.assertFalse(manifest['stable_publication_allowed'])
        for name in ['homelab/start.py', 'Start-HomeLab.cmd', 'Start-HomeLab-WSL.cmd',
                     'Start-HomeLab-WSL.ps1', 'catalog/services.json']:
            with self.subTest(name=name), self.assertRaises(ConfigError):
                module.check_installer({**files, name: files[name]+b' '}, '1.0.1')
            with self.subTest(missing=name), self.assertRaises(ConfigError):
                module.check_installer({k: v for k, v in files.items() if k != name}, '1.0.1')
        record = json.loads(files['docs/release-support.json'])
        for key, value in [('stable_publication_allowed',True), ('release_scope','full-production'),
                           ('phase10_complete',True), ('general_catalog_installer',True),
                           ('version','1.0.0'), ('module_support','production')]:
            edited = json.dumps({**record,key:value}).encode()
            with self.subTest(key=key), self.assertRaises(ConfigError):
                module.check_installer({**files,'docs/release-support.json':edited}, '1.0.1')

    def test_source_archive_is_deterministic_and_has_exact_hash_manifest(self):
        files = {'README.md': b'Synthetic release\n', 'bootstrap.sh': b'echo ready\n'}
        modes = {'README.md': 0o100644, 'bootstrap.sh': 0o100755}
        first = module.archive_bytes(files, modes, 'a'*40, '1.0.0-alpha.1')
        self.assertEqual(first, module.archive_bytes(dict(reversed(list(files.items()))), modes, 'a'*40, '1.0.0-alpha.1'))
        with zipfile.ZipFile(io.BytesIO(first)) as archive:
            prefix = 'HomeLab-SelfHosting-1.0.0-alpha.1/'
            manifest = json.loads(archive.read(prefix+'RELEASE-MANIFEST.json'))
            self.assertEqual(set(manifest['files']), set(files))
            self.assertFalse(manifest['stable_publication_allowed'])
            self.assertEqual(archive.getinfo(prefix+'bootstrap.sh').external_attr >> 16 & 0o777, 0o755)

    def test_dirty_source_and_linked_git_entries_refused(self):
        for responses in ([b' M README.md'], [b'', b'a'*40+b'\n', b'120000 blob '+b'b'*40+b'\tlink\0']):
            with mock.patch.object(module, 'git', side_effect=responses), self.assertRaises(ConfigError):
                module.source_files()

    def test_portable_archive_refuses_reserved_or_escaping_names(self):
        for name in ('../outside', '/absolute', 'folder/NUL.txt', 'file.', 'a:b', 'a\\b'):
            with self.assertRaises(ConfigError): module.archive_bytes({name:b'x'}, {}, 'a'*40, '1.0.0-alpha.1')

    def test_case_collisions_and_reserved_manifest_are_refused(self):
        for files in ({'README.md':b'x','readme.md':b'y'}, {'RELEASE-MANIFEST.json':b'{}'}):
            with self.assertRaises(ConfigError): module.archive_bytes(files, {}, 'a'*40, '1.0.0-alpha.1')

    def test_git_archive_cannot_add_an_untracked_or_traversing_member(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode='w') as archive:
            item = tarfile.TarInfo('../unreviewed'); item.size = 1
            archive.addfile(item, io.BytesIO(b'x'))
        responses = [b'', b'a'*40+b'\n', b'100644 blob '+b'b'*40+b'\tREADME.md\0', stream.getvalue()]
        with mock.patch.object(module, 'git', side_effect=responses), self.assertRaises(ConfigError):
            module.source_files()

    def test_private_and_binary_sources_are_not_packaged(self):
        for files in ({'.env': b'private fixture'}, {'file.bin': b'\xff\x00'}):
            with self.assertRaises(ConfigError): module.scan_source(files)

    def test_arbitrary_recovery_claim_cannot_clear_production_gates(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'review.json'
            path.write_text(json.dumps({'phase9_complete': True, 'blocking_gates': []}))
            with self.assertRaises(ConfigError): module.assess(path)

    def test_dependency_inventory_preserves_unreviewed_build_and_actions(self):
        files = {'.github/workflows/test.yml': b'uses: example/action@main\n',
                 'modules/code-server/build.json': b'{"apt_packages":["git"]}'}
        result = module.inventory(files)
        self.assertEqual(len(result['unpinned_ci_actions']), 1)
        self.assertEqual(result['unversioned_build_packages'], ['git'])
        self.assertFalse(result['vulnerabilities_checked'])
        self.assertFalse(result['third_party_licenses_cleared'])

    def test_recovery_references_are_labelled_and_retained_not_suppressed(self):
        current='example/app@sha256:'+'a'*64
        old='example/app@sha256:'+'b'*64
        files={'modules/example/images.json':json.dumps({'app':current}).encode(),
               'modules/releases/upgrade.json':json.dumps({'before':old,'after':current}).encode()}
        rows={row['reference']:row for row in module.inventory(files)['digest_references']}
        self.assertEqual(set(rows),{current,old})
        self.assertEqual(rows[current]['usage'],'module-or-build')
        self.assertEqual(rows[old]['usage'],'recovery-or-candidate-only')

    def test_windows_acl_helper_is_hidden_bounded_and_verifies_result(self):
        with mock.patch('homelab.privatefs.subprocess.run', return_value=subprocess.CompletedProcess([],0,'acl-ok','')) as call:
            windows_acl(Path('synthetic-path'))
        self.assertEqual(call.call_args.kwargs['timeout'], 60)
        self.assertIn('Hidden', call.call_args.args[0])
        self.assertNotIn('synthetic-path', call.call_args.args[0][-1])
        self.assertEqual(json.loads(call.call_args.kwargs['input'])['path'], 'synthetic-path')
        with mock.patch('homelab.privatefs.subprocess.run', return_value=subprocess.CompletedProcess([],2,'owner-mismatch','')) as call:
            with self.assertRaises(ConfigError): windows_acl(Path('synthetic-path'), create=True)
            self.assertEqual(call.call_count, 1)

    def test_acl_timeout_still_refuses_without_retry_or_elevation(self):
        with mock.patch('homelab.privatefs.subprocess.run', side_effect=subprocess.TimeoutExpired('powershell.exe',60)) as call:
            with self.assertRaises(ConfigError): windows_acl(Path('synthetic-path'), create=True)
            self.assertEqual(call.call_count, 1)

    def test_first_run_requires_all_targets_matching_bytes_and_bounded_scope(self):
        from homelab import __version__
        proofs = [{'kind':'homelab-release-first-run-proof','contract':module.CONTRACT,'controller_commit':'a'*40,
                   'version':__version__,'target':target,'checks':dict.fromkeys(module.FIRST_RUN_CHECKS,True),
                   'source_archive_sha256':'b'*64,'application_installation_tested':False,
                   'services_changed':False,'phase10_complete':False} for target in ('windows','linux','macos')]
        self.assertTrue(module.verify_first_run(proofs,'a'*40)['source_reproducible_across_three_platforms'])
        with self.assertRaises(ConfigError): module.verify_first_run(proofs[:2],'a'*40)
        for change in ({'source_archive_sha256':'c'*64},{'target':'linux'},{'phase10_complete':True}):
            with self.assertRaises(ConfigError): module.verify_first_run([proofs[0],proofs[1],{**proofs[2],**change}],'a'*40)


if __name__ == '__main__': unittest.main()
