from pathlib import Path
import hashlib, json, os, subprocess, sys, urllib.request, zipfile

assert os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted'
root = Path(os.environ['RUNNER_TEMP'])/'Published Kit'
root.mkdir()
base = 'https://github.com/RahulSinghParmar/HomeLab-SelfHosting/releases/download/v1.0.0/'
name = 'HomeLab-SelfHosting-1.0.0'
sha = 'a4104b25af292e4402aafbd8f084d77b1cbcc6fcfdb4ce6bd36be4798ed58f18'
checks = urllib.request.urlopen(base+'SHA256SUMS', timeout=60).read().decode()
assert sha+'  '+name+'.zip' in checks.splitlines()
path = root/(name+'.zip')
path.write_bytes(urllib.request.urlopen(base+path.name, timeout=90).read())
assert hashlib.sha256(path.read_bytes()).hexdigest() == sha
with zipfile.ZipFile(path) as z:
    assert all(Path(m.filename).parts[0] == name and '..' not in Path(m.filename).parts for m in z.infolist())
    z.extractall(root)
src = root/name
manifest = json.loads((src/'RELEASE-MANIFEST.json').read_bytes())
assert manifest['source_commit'] == '5aba20cab3bcad00dca6a5264fec7a1064a18d40' and len(manifest['files']) == 709
assert all(hashlib.sha256((src/p).read_bytes()).hexdigest()==h for p,h in manifest['files'].items())
assert subprocess.check_output([sys.executable,'-I','-B','homelab_cli.py','--version'],cwd=src).strip()==b'1.0.0'
print('Verified v1.0.0 release ZIP, manifest, 709 files and CLI.')
