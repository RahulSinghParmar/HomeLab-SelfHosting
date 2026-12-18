"""Build input and output checks restricted to the reviewed media candidates."""
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
import zipfile

from homelab.config import need
from security.license_review.verify import download, sha
from security.personal_data.package_patch import inspect_image

HERE = Path(__file__).resolve().parent
LOCK = '129ac3e7a4bc3c3b707c0cb18876e276546da86578f71eaa6ca380d1291948f8'
PACKS = ('Microsoft.NETCore.App', 'Microsoft.AspNetCore.App')
OLD, NEW = '8.0.27', '8.0.34'
BIN = '/app/lidarr/bin'
BAZARR_BASE = 'sha256:ef9b36e0b885db6dcd52e5f65fcd6e9bdb257e3bbb409479f7d937814ee4ae63'
CERTIFI_SHA = 'e9b54de76e530bb6cf0ccd036787103acb58fd42ba930ea8bf948ddbaa2f61d1'
CERTIFI_URL = ('https://files.pythonhosted.org/packages/32/d1/'
               'a3652fe2c19134d0d15922177821d863cbd7e842d53a21bbe7e8e3a1b5ac/certifi-2026.10.23-py3-none-any.whl')
BAZARR_INSTALL = ('RUN --mount=type=bind,source=.,target=/patch,ro '
                  'cd /app/bazarr/bin/libs && python3 -I -B -c "import shutil; '
                  "shutil.rmtree('certifi'); shutil.rmtree('certifi-2026.6.17.dist-info')\" && "
                  'python3 -I -B -m zipfile -e /patch/certifi.whl .\n')
PIP_FILE = 'pip-26.3.1-py3-none-any.whl'
PIP_URL = ('https://files.pythonhosted.org/packages/81/58/'
           '267b69da183283de67d6f1567dca30b7725f556a5a96451a096e426097e4/'+PIP_FILE)
PIP_SHA = '5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb'
ML_INSTALL = ('RUN --mount=type=bind,source=.,target=/patch,ro '
              '/opt/venv/bin/python -I -B /patch/wheel.py && '
              '/usr/local/bin/python3 -I -B -m pip --isolated --disable-pip-version-check --no-cache-dir '
              'install --no-index --no-deps --no-compile /patch/'+PIP_FILE+' && '
              '/usr/local/bin/python3 -I -B -m pip --version\n')


def pins():
    raw = (HERE/'pins.json').read_bytes().replace(b'\r\n', b'\n')
    need(sha(raw) == LOCK, 'Review changed image or dependency pins')
    return json.loads(raw)


def digest(value):
    return sha(json.dumps(value, sort_keys=True, separators=(',', ':')).encode())


def target(document):
    return document['targets'][document['runtimeTarget']['name']]


def fingerprint(blobs, names):
    return digest({k: sha(blobs[k]) for k in names})


def donor(payload):
    """Only read bytes in memory. Never extract archive paths on the host."""
    need(hashlib.sha512(payload).hexdigest() == pins()['dotnet']['sha512'], 'Runtime checksum mismatch')
    files = {}
    with tarfile.open(fileobj=io.BytesIO(payload), mode='r:gz') as archive:
        for item in archive:
            path = PurePosixPath(item.name)
            # Both frameworks have a .version marker. Neither marker belongs to
            # the self-contained runtime. Keep the native createdump utility.
            if not item.isfile() or path.name == '.version':
                continue
            if path.parent.as_posix() in {'shared/'+name+'/'+NEW for name in PACKS} | {'host/fxr/'+NEW}:
                need(path.name not in files and item.size < 100_000_000, 'Duplicate or oversized runtime member')
                files[path.name] = archive.extractfile(item).read()
    return files


def repack(source, binaries):
    """Rebind only the runtimepack records after checking every actual runtime binary."""
    pin = pins()['dotnet']
    cfgs = [k for k in source if k.startswith('Lidarr') and k.endswith(('.deps.json','.runtimeconfig.json'))]
    need(len(cfgs) == 9 and fingerprint(source, cfgs) == pin['configuration'], 'Unexpected application metadata')
    changes = {}
    packs = {}
    for name in PACKS:
        key = 'runtimepack.' + name + '.Runtime.linux-musl-x64'
        runtime, = target(json.loads(binaries[name+'.deps.json'])).values()
        if name == PACKS[0]:
            runtime['native']['libhostfxr.so'] = {'fileVersion':'0.0.0.0'}
        packs[key] = runtime
        for category, members in runtime.items():
            need(category in ('runtime','native'), 'Unknown dependency group')
            for filename in members:
                need(re.fullmatch(r'[A-Za-z0-9_.+-]+',filename) and filename not in changes
                     and filename in source and filename in binaries and source[filename] != binaries[filename],
                     'Runtime file set mismatch')
                changes[filename] = binaries[filename]
    need(len(changes) == 321 and fingerprint(source, changes) == pin['before']
         and fingerprint(changes, changes) == pin['after'], 'Incomplete runtime replacement')
    for file in sorted(cfgs):
        data = json.loads(source[file])
        if file.endswith('.runtimeconfig.json'):
            included = data['runtimeOptions']['includedFrameworks']
            need(included == [dict(name=k,version=OLD) for k in PACKS], 'Unexpected included frameworks')
            for row in included:
                row['version'] = NEW
        else:
            table = target(data)
            for pack, runtime in packs.items():
                old, new = pack+'/'+OLD, pack+'/'+NEW
                if old not in table:
                    need(pack.startswith('runtimepack.Microsoft.AspNetCore.'), 'Missing runtime manifest')
                    continue
                need({k:sorted(v) for k,v in table[old].items()} == {k:sorted(v) for k,v in runtime.items()},
                     'Publisher runtime layout differs from donor')
                del table[old]
                table[new] = runtime
                data['libraries'][new] = data['libraries'].pop(old)
                for item in table.values():
                    deps = item.get('dependencies',{})
                    if pack in deps:
                        need(deps[pack] == OLD, 'Unexpected dependency pin')
                        deps[pack] = NEW
        changes[file] = (json.dumps(data, indent=2)+'\n').encode()
    return changes


def capture(runtime, image):
    cid = runtime.text(['docker','create','--network','none','--entrypoint','/bin/true',image])
    need(re.fullmatch('[0-9a-f]{64}',cid), 'Missing disposable container')
    try:
        data = runtime.run(['docker','cp',cid+':'+BIN+'/.','-'],timeout=180).stdout
    finally:
        runtime.text(['docker','rm','-v',cid])
    files, modes = {}, {}
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for item in archive:
            if not item.isfile():
                continue
            name = PurePosixPath(item.name)
            if len(name.parts) != 1:
                continue
            need(name.name not in files, 'Unexpected duplicate')
            files[name.name] = archive.extractfile(item).read()
            modes[name.name] = item.mode & 0o777
    return files, modes


def overlay(runtime, role, parent):
    info = inspect_image(runtime, parent)
    expected = BAZARR_BASE if role=='bazarr' else pins()[role]['image_id']
    need(info['Id'] == expected and not info['Config'].get('User'), 'Unexpected publisher image')
    ctx = runtime.work/'runtime-input'
    ctx.mkdir()
    base = 'media-reviewed-'+role+':base'
    runtime.text(['docker','tag', info['Id'],base])
    if role == 'lidarr':
        files, modes = capture(runtime, parent)
        changes = repack(files, donor(download(pins()['dotnet']['url'],limit=64_000_000)))
        folder = ctx/'runtime'
        folder.mkdir()
        folder.chmod(0o755)
        for name, data in changes.items():
            out = folder/name
            out.write_bytes(data)
            out.chmod(modes[name])
        commands = 'COPY runtime/ '+BIN+'/\n'
        identity = fingerprint(changes,changes)
    elif role == 'bazarr':
        data = download(CERTIFI_URL,limit=135_082)
        need(sha(data)==CERTIFI_SHA, 'Unexpected Certifi wheel')
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            files = archive.namelist()
            need(len(files)==len(set(files))==12 and 'certifi/cacert.pem' in files
                 and 'certifi-2026.10.23.dist-info/licenses/LICENSE' in files
                 and all(f.startswith(('certifi/','certifi-2026.10.23.dist-info/'))
                         and '..' not in PurePosixPath(f).parts for f in files),'Unexpected trust bundle layout')
        (ctx/'certifi.whl').write_bytes(data)
        commands = BAZARR_INSTALL
        identity = sha(data)
    else:
        need(role == 'ml', 'Unexpected installation')
        wheel = pins()['anyio']
        data = download(wheel['url'],limit=wheel['size'])
        need(len(data) == wheel['size'] and sha(data)==wheel['sha256'], 'Unexpected AnyIO archive')
        (ctx/'anyio.whl').write_bytes(data)
        pip = download(PIP_URL,limit=1_951_159)
        need(sha(pip)==PIP_SHA,'Unexpected pip archive')
        (ctx/PIP_FILE).write_bytes(pip)
        (ctx/'wheel.py').write_bytes((HERE/'wheel.py').read_bytes().replace(b'\r\n',b'\n'))
        commands = ML_INSTALL
        identity = digest({'wheel':sha(data),'installer':sha((ctx/'wheel.py').read_bytes()),'pip':sha(pip)})
    recipe = ('FROM '+base+'\n'+commands).encode()
    (ctx/'Dockerfile').write_bytes(recipe)
    iid = runtime.work/'runtime-image.iid'
    result = runtime.run(['docker','build','--network=none','--pull=false','--platform=linux/amd64',
                          '--progress=plain','--iidfile',iid,ctx],timeout=600,check=False)
    if result.returncode:
        lines = result.stderr.decode(errors='replace').splitlines()
        print(json.dumps({'offline_builder':[s[:160] for s in lines if 'Error' in s or 'wheel.py:' in s][-6:]}))
        raise RuntimeError('Offline overlay failed')
    image = iid.read_text().strip()
    out = inspect_image(runtime, image)
    need(out['Id'] == image and image != info['Id'] and out['RootFS']['Layers'][:-1] == info['RootFS']['Layers'],
         'Expected a single added runtime layer')
    for k in ('Entrypoint','Cmd','Env','User','WorkingDir','Healthcheck','ExposedPorts','Volumes'):
        need(out['Config'].get(k) == info['Config'].get(k), 'Runtime settings drift')
    if role == 'lidarr':
        actual, final_modes = capture(runtime, image)
        need(actual == {**files, **changes} and modes == final_modes, 'Unverified server file change')
    return image, {'parent':info['Id'],'payload_sha256':identity,'recipe_sha256':sha(recipe)}
