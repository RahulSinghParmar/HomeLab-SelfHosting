"""Inspect official amd64 Debian packages on a disposable Linux runner. No install."""
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab.config import need

# Debian archive and security signing keys, https://ftp-master.debian.org/keys.html
KEYS = {
    '12': 'B8B80B5B623EAB6AD8775C45B7C5D7D6350947F8',
    '12-security': '05AB90340C0C5E797F44A8C8254CF3B5AEC0A8F0',
    '13': '04B54C3CDCA79751B16BC6B5225629DF75B188BD',
    '13-security': '5E04A1E3223A19A20706E20F9904613D4CCE68C6',
}
PACKAGES = {
    'bookworm': ('ffmpeg libavcodec59 libavdevice59 libavfilter8 libavformat59 libavutil57 '
                 'libpostproc56 libswresample4 libswscale6 libaom3 libglib2.0-0 libmbedcrypto7 '
                 'libxml2 zlib1g python3-jwt libsqlite3-0 sqlite3').split(),
    'trixie': ('libmbedcrypto16 libmbedtls21 libmbedx509-7 libxml2 linux-libc-dev openssh-client liblmdb0').split(),
}
INSPECT = {'libmbedcrypto7', 'libmbedcrypto16', 'libmbedtls21', 'libmbedx509-7', 'zlib1g',
           'linux-libc-dev', 'libavfilter8'}
SYMBOLS = ('mbedtls_ssl_handshake', 'mbedtls_x509_string_to_names', 'mbedtls_aes_init',
           'zipOpenNewFileInZip4_64', 'avfilter_get_by_name', 'inflate')


def run(*args, data=None):
    return subprocess.check_output(args, input=data, timeout=240)


def primary_keys(listing):
    found = []
    primary = False
    for line in listing:
        fields = line.split(':')
        if fields[0] in ('pub', 'sub'):
            need(not primary, 'Primary fingerprint missing')
            primary = fields[0] == 'pub'
        elif fields[0] == 'fpr' and primary:
            # GnuPG may emit designated revokers (rvk) between pub and fpr.
            found.append(fields[9])
            primary = False
    need(not primary and sorted(found) == sorted(KEYS.values()), 'Archive key fingerprint mismatch')


def keyring(root):
    gpg = ['gpg', '--homedir', str(root), '--no-options', '--batch']
    for name in KEYS:
        with urlopen('https://ftp-master.debian.org/keys/archive-key-' + name + '.asc', timeout=40) as response:
            run(*gpg, '--import', data=response.read(500000))
    ring = root / 'archive.gpg'
    ring.write_bytes(run(*gpg, '--export', *KEYS.values()))
    listing = run(*gpg, '--with-colons', '--show-keys', ring).decode().splitlines()
    primary_keys(listing)
    return ring


def inspect(path):
    names, symbols = [], set()
    with tarfile.open(fileobj=io.BytesIO(run('dpkg-deb', '--fsys-tarfile', path)), mode='r:') as files:
        for t in files:
            if not t.isfile():
                continue
            names.append(t.name)
            if re.search(r'\.so\.\d', t.name):
                # Never unpack a package tree, run a maintainer script, or load a library.
                obj = path.with_suffix('.elf')
                obj.write_bytes(files.extractfile(t).read())
                table = run('readelf', '--dyn-syms', '--wide', obj).decode().splitlines()
                for line in table:
                    fields = line.split()
                    if len(fields) >= 8 and fields[6] != 'UND':
                        symbols.add(fields[7].split('@')[0])
    return dict(headers=sum(n.endswith('.h') for n in names),
                kernel_objects=sum(n.endswith(('.ko', '.ko.xz', '.ko.zst')) for n in names),
                libraries=sorted(n.rsplit('/',1)[-1] for n in names if '.so.' in n),
                selected_exports=sorted(symbols.intersection(SYMBOLS)))


def suite(root, ring, name):
    print('Checking', name, flush=True)
    base = root / name
    base.mkdir()
    os.chdir(base)
    Path('lists/partial').mkdir(parents=True)
    Path('empty').touch()
    sources = [('debian', name), ('debian', name+'-updates'), ('debian-security', name+'-security')]
    Path('sources.list').write_text(''.join(
        f'deb [arch=amd64 signed-by={ring}] https://deb.debian.org/{archive} {suite} main\n'
        for archive, suite in sources))
    opts = ['-o', f'Dir::Etc::sourcelist={base}/sources.list', '-o', 'Dir::Etc::sourceparts=-',
            '-o', f'Dir::State::lists={base}/lists', '-o', f'Dir::State::status={base}/empty',
            '-o', f'Dir::Cache={base}', '-o', 'Acquire::Languages=none',
            '-o', 'APT::Update::Error-Mode=any', '-o', 'Acquire::Retries=3']
    run('apt-get', *opts, 'update')
    releases = {p.name: sha256(p.read_bytes()).hexdigest() for p in Path('lists').glob('*InRelease')}
    need(len(releases) == len(sources), 'Incomplete Debian suite indexes')
    packages = {}
    for package in PACKAGES[name]:
        info = run('apt-cache', *opts, '--no-all-versions', 'show', package).decode()
        fields = dict(line.split(': ',1) for line in info.splitlines() if line and line[0].isalpha() and ': ' in line)
        need(fields['Package'] == package and fields['Architecture'] in ('amd64', 'all'), 'Wrong package')
        version = fields['Version']
        record = dict(version=version, source=fields.get('Source', package).split()[0],
                      architecture=fields['Architecture'], sha256=fields['SHA256'])
        if package in INSPECT:
            run('apt-get', *opts, 'download', package+'='+version)
            path, = Path('.').glob(package+'_*.deb')
            need(sha256(path.read_bytes()).hexdigest() == record['sha256'], 'Package bytes differ')
            record.update(inspect(path))
        packages[package] = record
        print(package, version, flush=True)
    return dict(indexes=releases, packages=packages)


if __name__ == '__main__':
    need(os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted' and os.getenv('RUNNER_OS') == 'Linux'
         and os.getenv('GITHUB_ACTIONS') == 'true' and os.getuid() != 0, 'Hosted unprivileged job required')
    work = Path(os.environ['RUNNER_TEMP']) / 'official'
    work.mkdir(mode=0o700)
    keys = keyring(work)
    result = dict(controller=os.environ['GITHUB_SHA'], fingerprints=KEYS,
                  suites={k:suite(work, keys, k) for k in PACKAGES},
                  checked=datetime.now(timezone.utc).isoformat(), installed=False)
    (work / 'packages.json').write_text(json.dumps(result, sort_keys=True))
