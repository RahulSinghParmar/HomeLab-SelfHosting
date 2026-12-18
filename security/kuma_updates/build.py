"""Prepare an offline layer on the reviewed Kuma Go candidate."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import urllib.request

from homelab.config import need
from security.node_updates import packages
from security.personal_data.package_patch import inspect_image
from security.spawn_updates.build import diagnostic

HERE = Path(__file__).resolve().parent
LOCK = '90d0d167cf4e93f92d32d3311c283ab9aecdf3a45a5da898214f46aaf4320bae'
FILES = ('Dockerfile','install.cjs','tar-compat.cjs','lock.json')
TYPES = '@types/whatwg-url'


def source(name):
    return (HERE/name).read_bytes().replace(b'\r\n',b'\n')


def lock():
    data = source('lock.json')
    need(packages.digest(data)==LOCK,'Unreviewed archive manifest')
    return json.loads(data)


def read(url):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),packages.Direct)
    with opener.open(url,timeout=60) as response:
        raw = response.read(packages.LIMIT+1)
    need(len(raw)<=packages.LIMIT,'Input exceeds limit')
    return raw


def types(raw, dest):
    """One historical DefinitelyTyped archive used a named root and the retired npm key."""
    spec = lock()['replacements'][TYPES]
    row,expected = spec['package'],spec['expected']
    need(packages.digest(raw)==expected['archive_sha256'] and
         'sha512-'+base64.b64encode(hashlib.sha512(raw).digest()).decode()==row['integrity'],'Type archive drift')
    keys = json.loads(read('https://registry.npmjs.org/-/npm/v1/keys'))['keys']
    public, = [k['key'] for k in keys if k['keyid']=='SHA256:jl3bwswu80PjjokCgh0o2w5c2U4LhQAE57gj9cz1kzA']
    need(packages.digest(base64.b64decode(public,validate=True))==
         '1e908a55459fe6ddac1ccbc137ea8631ee837032fec2a2ccc528b38d81f17108','Wrong historic public key')
    check = subprocess.run(['node','-e',packages.VERIFY],input=json.dumps(dict(key=public,row=row)).encode(),
                           capture_output=True,timeout=20)
    need(check.returncode==0,'Type signature mismatch')
    files = expected['members']
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as stream:
        for member in stream:
            if member.isdir():
                continue
            name = member.name.removeprefix('whatwg-url/')
            need(member.name=='whatwg-url/'+name and name in files and member.isfile()
                 and member.size<=500_000,'Unexpected type file')
            data = stream.extractfile(member).read()
            need(packages.digest(data)==files.pop(name),'Type file drift')
            path = dest/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o644)
    need(not files,'Missing type files')


def prepare(directory):
    directory.mkdir()
    for f in FILES:
        (directory/f).write_bytes(source(f))
    for name,r in lock()['replacements'].items():
        dest = directory/'payload'/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        row = r['package']
        need(row['url']==f"https://registry.npmjs.org/{name}/-/{name.split('/')[-1]}-{row['version']}.tgz",
             'Wrong registry path')
        raw = read(row['url'])
        if name==TYPES:
            types(raw,dest)
        else:
            need(packages.extract(raw,row,dest)==r['expected'],'Unverified file or license')
    for p in directory.rglob('*'):
        if p.is_dir():
            p.chmod(0o755)


def context(parent):
    files = {f:packages.digest(source(f)) for f in (*FILES,'smoke.cjs','build.py','mongo.cjs','mongo.py')}
    data = dict(parent=parent,files=files)
    return {**data,'sha256':packages.digest(json.dumps(data,sort_keys=True).encode())}


def patch(r,parent):
    r.mark('verify-signed-runtime-inputs')
    directory = r.work/'kuma-dependencies'
    prepare(directory)
    original = inspect_image(r,parent)
    user = original['Config']['User']
    need(user=='0' and original['Config']['Cmd']==['node','server/server.js'],'Different Kuma startup')
    target = r.work/'dependencies.iid'
    tag = 'kuma-security:verified-go'
    r.text(['docker','tag',parent,tag])
    r.mark('install-offline-application-dependencies')
    diagnostic(r.run(['docker','build','--progress=plain','--network=none','--pull=false','--platform=linux/amd64',
                      '--iidfile',target,'--build-arg','BASE='+tag,'--build-arg','RUNTIME_USER='+user,directory],
                     check=False,timeout=450))
    image = target.read_text().strip()
    candidate = inspect_image(r,image)
    need(re.fullmatch('sha256:[0-9a-f]{64}',image) and candidate['Id']==image!=parent and
         original['RootFS']['Layers']==candidate['RootFS']['Layers'][:-1],'Unexpected output ancestry')
    for k in ('User','Entrypoint','Cmd','Healthcheck','Env','Volumes','WorkingDir','Labels','ExposedPorts'):
        need(original['Config'].get(k)==candidate['Config'].get(k),'Runtime drift')
    r.mark('archive-and-driver-smoke')
    smoke = r.work/'archive-smoke'
    smoke.mkdir()
    # The recovery umask is private. Expose only these two public inputs to
    # the capability-free container through its read-only mount.
    smoke.chmod(0o755)
    for f in ('smoke.cjs','lock.json'):
        (smoke/f).write_bytes(source(f))
        (smoke/f).chmod(0o644)
    result = r.run(['docker','run','--rm','--network=none','--read-only','--cap-drop=ALL','--memory=400m',
                    '--pids-limit=64','--security-opt=no-new-privileges:true','--tmpfs','/tmp:rw,noexec,nosuid,size=16m',
                    '--mount','type=bind,src='+str(smoke)+',dst=/patch,readonly',
                    '--entrypoint','node',image,'/patch/smoke.cjs'],timeout=90,check=False)
    diagnostic(result)
    need(result.stdout.strip()==b'archive-and-driver-ok','Failed smoke test')
    return image,context(parent)
