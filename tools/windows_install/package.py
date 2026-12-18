"""Rebuild the tracked installation ZIP and independently verify its extracted bytes."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from homelab import releases, __version__

assert os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted' and os.name == 'nt'
commit, files, modes = releases.source_files()
assert commit == os.environ['GITHUB_SHA']
releases.scan_source(files)
archive = releases.archive_bytes(files, modes, commit, __version__)
base = Path(os.environ['RUNNER_TEMP']) / 'Installation Kit'
base.mkdir()
name = 'HomeLab-SelfHosting-' + __version__
path = base / (name + '.zip')
path.write_bytes(archive)
with zipfile.ZipFile(path) as z:
    assert len(z.infolist()) == len(files) + 1
    assert all(member.filename.startswith(name + '/') and '..' not in Path(member.filename).parts
               for member in z.infolist())
    z.extractall(base)
src = base / name
manifest = json.loads((src / 'RELEASE-MANIFEST.json').read_bytes())
assert manifest['source_commit'] == commit and manifest['version'] == __version__
assert set(manifest['files']) == set(files)
assert all(hashlib.sha256((src / p).read_bytes()).hexdigest() == h
           for p, h in manifest['files'].items())
assert subprocess.check_output([sys.executable, '-I', '-B', 'homelab_cli.py', '--version'],
                               cwd=src).decode().strip() == __version__
print('Verified v' + __version__, 'ZIP', hashlib.sha256(archive).hexdigest(), len(files), 'files')
