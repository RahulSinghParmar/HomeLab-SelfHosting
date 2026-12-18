"""One signed package and exactly one extra runtime layer per Linux image."""
import json
from pathlib import Path
import re
import urllib.request

from homelab.config import need
from security.node_updates import packages
from security.personal_data.package_patch import inspect_image

HERE = Path(__file__).resolve().parent
LOCK = '72b4c33fda137c612090df28a18c7d4e123567d2b6b4594f97a841832a9719d0'
PROFILES = ('affine','kuma','seerr')
NPM = '/usr/local/lib/node_modules/npm/node_modules/cross-spawn'


def source(file):
    return (HERE/file).read_bytes().replace(b'\r\n',b'\n')


def lock():
    raw = source('lock.json')
    need(packages.digest(raw)==LOCK, 'Unreviewed dependency manifest')
    return json.loads(raw)


def paths(name,version):
    need(name in PROFILES and version in ('7.0.6','7.1.2'), 'Unknown package layout')
    folder = '.pnpm/cross-spawn@'+version+'/node_modules/' if name=='seerr' else ''
    return ['/app/node_modules/'+folder+'cross-spawn']+([] if name=='affine' else [NPM])


def sources(name):
    files = {'patch.cjs':'patch.cjs','lock.json':'lock.json','Dockerfile':'Dockerfile'}
    if name=='seerr':
        files.update({'seerr.cjs':'seerr.cjs','Dockerfile':'Dockerfile.seerr'})
    return files


def context(name, image):
    files = {f:packages.digest(source(src)) for f,src in sources(name).items()}
    parts = {'profile':name,'parent':image,'package':lock()['expected'],'files':files}
    return {**parts,'sha256':packages.digest(json.dumps(parts,sort_keys=True).encode())}


def diagnostic(result):
    if result.returncode:
        # No account or application data has been created at this point.
        lines = (result.stderr+result.stdout).decode(errors='replace').splitlines()
        print(json.dumps({'build_diagnostics':[s[:180] for s in lines if any(x in s for x in
              ('Error','patch.cjs:', 'actual:', 'expected:', 'Cannot find module','ERR_ASSERTION'))][:14]}))
        raise RuntimeError('Dependency build or shell-free smoke check failed')


def patch(r,parent):
    name = r.profile
    r.mark('verify-cross-spawn-integrity-signature-and-license')
    ctx = r.work/'spawn-context'
    ctx.mkdir()
    for f,src in sources(name).items():
        (ctx/f).write_bytes(source(src))
    row = lock()['package']
    need(row['url']=='https://registry.npmjs.org/cross-spawn/-/cross-spawn-7.1.2.tgz','Unexpected archive')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),packages.Direct)
    with opener.open(row['url'],timeout=60) as response:
        raw = response.read(packages.LIMIT+1)
    need(packages.extract(raw,row,ctx/'package')==lock()['expected'],'Unexpected signed file set')
    # A restrictive recovery umask must not make public modules root-only.
    for folder in (ctx/'package').rglob('*'):
        if folder.is_dir():
            folder.chmod(0o755)
    before = inspect_image(r,parent)
    user = before['Config'].get('User') or '0'
    need(re.fullmatch('[A-Za-z0-9_.:-]+',user),'Unexpected runtime user')
    tag = 'spawn-security-'+name+':baseline'
    r.text(['docker','tag',before['Id'],tag])
    dst = r.work/'spawn.iid'
    r.mark('offline-package-layer')
    diagnostic(r.run(['docker','build','--network=none','--progress=plain','--pull=false',
                      '--platform=linux/amd64','--iidfile',dst,'--build-arg','BASE_IMAGE='+tag,
                      '--build-arg','RUNTIME_USER='+user,'--build-arg','PROFILE='+name,ctx],timeout=480,check=False))
    iid = dst.read_text().strip()
    after = inspect_image(r,iid)
    need(iid==after['Id'] and before['Id']!=iid and before['RootFS']['Layers']==after['RootFS']['Layers'][:-1],
         'Candidate layer mismatch')
    for k in ('User','Entrypoint','Cmd','Healthcheck','Volumes','Env','WorkingDir','Labels','ExposedPorts'):
        need(before['Config'].get(k)==after['Config'].get(k),'Runtime settings drift')
    smoke = r.work/'spawn-probe'
    smoke.mkdir()
    smoke.chmod(0o755)
    for f in sources(name).keys()-{'Dockerfile'}:
        (smoke/f).write_bytes(source(f))
        (smoke/f).chmod(0o644)
    r.mark('runtime-user-arguments-and-exit-status')
    command = ['docker','run','--rm','--network','none','--cap-drop','ALL','--read-only',
               '--security-opt','no-new-privileges:true','--pids-limit','80','--memory','512m',
               '--mount','type=bind,src='+str(smoke)+',dst=/patch,readonly','--entrypoint','node',iid]
    result = r.run(command+['/patch/patch.cjs','smoke',name],timeout=90,check=False)
    diagnostic(result)
    need(json.loads(result.stdout)==paths(name,'7.1.2'), 'Unprobed package path')
    if name=='seerr':
        result = r.run(command+['/patch/seerr.cjs','smoke'],timeout=60,check=False)
        diagnostic(result)
        need(result.stdout.strip()==b'verified-next-bundle','Unverified Next.js package')
    return iid,context(name,before['Id'])
