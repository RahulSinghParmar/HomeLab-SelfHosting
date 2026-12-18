"""Compile pinned upstream helpers and overlay only the reviewed files."""
import hashlib
import json
from pathlib import Path
import re
import tarfile

from homelab.config import need
from security.license_review.verify import download
from security.personal_data.package_patch import inspect_image

HERE = Path(__file__).resolve().parent
LOCK = '18858d73330af514db483eec9813d34cf55c1099afe718aca0fc112a109c9468'
ROLES = {'kuma': ('kuma',), 'matrix': ('synapse', 'database')}
LOCAL = '1.20-0+homelab1'
FLAGS = ['-trimpath', '-buildvcs=false', '-ldflags=-s -w -buildid=']


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source(name):
    return (HERE/name).read_bytes().replace(b'\r\n', b'\n')


def lock():
    data = source('lock.json')
    need(digest(data) == LOCK, 'Unexpected source manifest')
    return json.loads(data)


def fetch(path, url, expected, limit=100_000):
    with path.open('xb') as out:
        download(url, output=out, limit=limit)
    with path.open('rb') as data:
        need(hashlib.file_digest(data, 'sha256').hexdigest() == expected, 'Upstream bytes changed')


def pin_sys(folder, pin):
    """Apply a single dependency change to already verified upstream manifests."""
    mod, sums = folder/'go.mod', folder/'go.sum'
    src = mod.read_bytes()
    need(src.count(b'go 1.20\n') == src.count(b'golang.org/x/sys v0.1.0\n') == 1, 'Wrong upstream module')
    version = pin['version'].encode()
    mod.write_bytes(src.replace(b'go 1.20\n',b'go '+pin['go'].encode()+b'\n')
                    .replace(b'x/sys v0.1.0\n',b'x/sys '+version+b'\n'))
    keep = [line for line in sums.read_bytes().splitlines() if line.startswith(b'github.com/moby/sys/user ')]
    need(len(keep)==2, 'Unexpected user dependency')
    name = b'golang.org/x/sys '+version
    sums.write_bytes(b'\n'.join([*keep, name+b' '+pin['module'].encode(),
                                 name+b'/go.mod '+pin['manifest'].encode(),b'']))


def compile_helper(r):
    r.mark('verify-compiler-and-upstream-sources')
    spec = lock()
    go = spec['go']
    archive = r.work/'go.tar.gz'
    fetch(archive, 'https://go.dev/dl/'+go['version']+'.linux-amd64.tar.gz', go['sha256'], 120_000_000)
    with tarfile.open(archive) as t:
        t.extractall(r.work, filter='data')
    compiler = r.work/'go/bin/go'
    kuma = r.profile == 'kuma'
    name = 'healthcheck' if kuma else 'gosu'
    row = spec[name]
    url = ('louislam/uptime-kuma/'+row['commit']+'/extra/' if kuma else 'tianon/gosu/'+row['commit']+'/')
    folder = r.work/'src'
    folder.mkdir()
    for f, checksum in row['files'].items():
        fetch(folder/f, 'https://raw.githubusercontent.com/'+url+f, checksum)
    if not kuma:
        pin_sys(folder,row['sys'])
    inputs = {f:digest((folder/f).read_bytes()) for f in row['files']}

    original = r.env
    r.env = dict(original, GOTOOLCHAIN='local', GOWORK='off', GOENV='off', CGO_ENABLED='0',
                 GOARCH='amd64', GOOS='linux', GOPROXY='https://proxy.golang.org')
    try:
        need(r.text([compiler, 'version']) == 'go version '+go['version']+' linux/amd64', 'Compiler drift')
        cmd = [compiler, '-C', folder]
        if not kuma:
            r.text(cmd+['mod', 'download'], timeout=180)
        r.env['GOPROXY'] = 'off'
        if not kuma:
            need(r.text(cmd+['mod', 'verify']) == 'all modules verified', 'Unexpected dependency bytes')
        r.mark('build-static-'+name)
        binary = r.work/name
        r.text(cmd+['build', *FLAGS, '-o', binary, *(['healthcheck.go'] if kuma else ['-mod=readonly', '.'])],
               timeout=420)
        need(all(digest((folder/f).read_bytes()) == h for f,h in inputs.items()), 'Input drift')
        metadata = r.text([compiler, 'version', '-m', binary])
        need(metadata.splitlines()[0].endswith(go['version']) and 'CGO_ENABLED=0' in metadata,
             'Incorrect Go runtime or dynamic build')
    finally:
        r.env = original
    return binary.read_bytes()


def synapse_files(r, directory, binary):
    # Synapse copies extracted files, not a live dpkg installation. Generate
    # both its files and its inventory from the same real local Debian package.
    root = r.work/'package'
    (root/'DEBIAN').mkdir(parents=True)
    (root/'usr/sbin').mkdir(parents=True)
    (root/'usr/share/doc/gosu').mkdir(parents=True)
    (root/'DEBIAN/control').write_text(
        'Package: gosu\nVersion: '+LOCAL+'\nArchitecture: amd64\nSection: admin\nPriority: optional\n'
        'Maintainer: HomeLab trials <build@example.invalid>\n'
        'Homepage: https://github.com/tianon/gosu\nDescription: Static gosu for an isolated Synapse trial\n')
    (root/'usr/sbin/gosu').write_bytes(binary)
    (root/'usr/share/doc/gosu/copyright').write_bytes((r.work/'src/LICENSE').read_bytes())
    for path in [root,*root.rglob('*')]:
        path.chmod(0o755 if path.is_dir() or path.name == 'gosu' else 0o644)
    deb = r.work/'gosu.deb'
    r.text(['dpkg-deb','--root-owner-group','--build',root,deb])
    dest = directory/'root'
    r.text(['dpkg-deb','--extract',deb,dest])
    status = dest/'var/lib/dpkg/status.d'
    status.mkdir(parents=True)
    (status/'gosu').write_text(r.text(['dpkg-deb','--field',deb])+'\nStatus: install ok installed\n')
    for path in [dest,*dest.rglob('*')]:
        path.chmod(0o755 if path.is_dir() or path == dest/'usr/sbin/gosu' else 0o644)


def context(role, parent, binary):
    parts = dict(role=role, parent=parent, helper_sha256=binary, lock=LOCK,
                 recipe=digest(source('Dockerfile.'+role)), flags=FLAGS, builder=digest(source('build.py')))
    return {**parts,'sha256':digest(json.dumps(parts,sort_keys=True).encode())}


def probe(r, role, image, expected, candidate):
    base = ['docker','run','--rm','--network=none','--read-only','--cap-drop=ALL',
            '--security-opt=no-new-privileges:true','--memory=256m','--pids-limit=60']
    hashes = r.text(base+['--entrypoint','sha256sum',image,*expected])
    need(hashes.splitlines() == [h+'  '+p for p,h in expected.items()], 'Installed helper mismatch')
    if role == 'kuma':
        version = lock()['cloudflared']['version'] if candidate else '2026.11.1'
        need(r.text(base+['--entrypoint','/usr/bin/cloudflared',image,'--version']).startswith(
            'cloudflared version '+version+' '), 'Tunnel client version changed')
        test = r.run(base+['-e','UPTIME_KUMA_PORT=1','--entrypoint','/app/extra/healthcheck',image],
                     check=False,timeout=40)
        need(test.returncode == 1 and b'connection refused' in test.stderr, 'No failed health probe')
    else:
        cmd = base+['--cap-add=SETUID','--cap-add=SETGID','--entrypoint',next(iter(expected)),image]
        if candidate:
            need(r.text(cmd+['--version']) == '1.20 ('+lock()['go']['version']+' on linux/amd64; gc)',
                 'Wrong gosu build')
        result = r.run(cmd+['65534:65534','sh','-c','id -u; id -g; exit 37'],check=False)
        need(result.stdout == b'65534\n65534\n' and result.returncode == 37, 'User or exit status drift')
        # Both releases fail directly in exec.LookPath, before a shell runs.
        missing = r.run(cmd+['65534:65534','/no-such-command'],check=False)
        need(missing.returncode == 1 and b'/no-such-command' in missing.stderr,
             'Missing executable handling changed')


def patch(r, role, parent, binary):
    r.mark('check-original-'+role)
    spec = lock()
    expected = spec['originals'][role]
    probe(r, role, parent, expected, False)
    before = inspect_image(r,parent)
    directory = r.work/('overlay-'+role)
    directory.mkdir()
    (directory/'Dockerfile').write_bytes(source('Dockerfile.'+role))
    after_files = {next(iter(expected)):digest(binary)}
    if role == 'kuma':
        (directory/'healthcheck').write_bytes(binary)
        cf = spec['cloudflared']
        fetch(directory/'cloudflared.deb', 'https://github.com/cloudflare/cloudflared/releases/download/'
              +cf['version']+'/cloudflared-linux-amd64.deb', cf['deb'], 30_000_000)
        after_files['/usr/bin/cloudflared'] = cf['binary']
    elif role == 'database':
        (directory/'gosu').write_bytes(binary)
        (directory/'LICENSE').write_bytes((r.work/'src/LICENSE').read_bytes())
    else:
        synapse_files(r,directory,binary)
    tag = 'go-runtime-'+role+':baseline'
    r.text(['docker','tag',parent,tag])
    target = r.work/(role+'-go.iid')
    r.mark('offline-helper-overlay-'+role)
    r.text(['docker','build','--network=none','--pull=false','--platform=linux/amd64','--iidfile',target,
            '--build-arg','BASE='+tag,directory], timeout=480)
    image = target.read_text().strip()
    after = inspect_image(r,image)
    layers = before['RootFS']['Layers']
    need(re.fullmatch('sha256:[a-f0-9]{64}',image) and after['Id']==image!=parent
         and layers==after['RootFS']['Layers'][:len(layers)]
         and len(after['RootFS']['Layers'])==len(layers)+(1 if role=='synapse' else 2),
         'Unexpected output layer ancestry')
    for key in ('User','Cmd','Volumes','Entrypoint','Env','Healthcheck','Labels','WorkingDir','ExposedPorts'):
        need(before['Config'].get(key)==after['Config'].get(key),'Runtime configuration drift')
    r.mark('check-built-'+role)
    probe(r,role,image,after_files,True)
    return image,context(role,parent,digest(binary))
