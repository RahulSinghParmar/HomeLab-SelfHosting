"""Build the recorded hardened parents, then change one application image per trial."""
import copy
import json
import lzma
from pathlib import Path
import re
import time
from urllib.error import URLError

from homelab.config import need
from security.custom_images.builder import Build, sha
from security.personal_data.package_patch import inspect_image, package_inventory, RECIPE
from security.personal_data.runtime import Runtime, load_controller
from security.refresh import inventory
from tools.security_review_trial import fetch

ROOT = Path(__file__).resolve().parents[2]
HISTORY = 'b9cd23dbd13d76126368169c05f3a517e1caaa263ead30d69442d179d0b551fc'
SNAPSHOT = '20261217T180000Z'
INDEX = {
    'dists/trixie-security/InRelease': '67fefe5cc3f09cc3e19186c56938179d125c57105492ddcdeef6a066b9fa0c3e',
    'dists/trixie-security/main/binary-amd64/Packages.xz': '8239a8f862b79cc034eeae947d39b69c2de51f44492df5b976b98e4979cde439',
    'dists/trixie-security/main/binary-all/Packages.xz': 'ba5648eace102c1920245dc48c72585220bcada8531eb3274fbeafb42edf9f98',
    'pool/updates/main/l/linux/linux-libc-dev_6.12.122-1_all.deb': '28d7001731d5b2401fa88ec2010691db8a86b3194f13e6905e7b7afd82bf19b3',
}
ROLES = {
    'paperless': (2,'paperless','after-paperless'),
    'firefly': (2,'firefly','after-app'),
    'nextcloud-data': (2,'nextcloud','after-app'),
    'nextcloud-custom': (1,'nextcloud','after'),
    'code-server': (1,'code-server','after'),
}
HEADER = 'linux-libc-dev'
VERSIONS = ['6.12.121-1','6.12.122-1']
PAPERLESS = 'ghcr.io/paperless-ngx/paperless-ngx:3.6.2@sha256:c73251886e7a45378371a3995a8dd29868e2e0473b02caf8c1da40f24df52628'
PUBLISHER_ID = 'sha256:0c6e7ef8c5fcf40e3ea339e15fc5637de3b899f362548c4b5d346c7b52985953'
ID = r'sha256:[a-f0-9]{64}'


def history():
    doc = inventory.locked(inventory.REPORTS/'critical-image-refresh.json', HISTORY)
    package = doc['signed_package_review']['suites']['trixie']['packages'][HEADER]
    publisher = doc['publisher_comparison']['images']['after']
    need(publisher['image'] == PAPERLESS and publisher['config'] == PUBLISHER_ID
         and package['version'] == VERSIONS[1] and package['sha256'] in INDEX.values(),
         'Unexpected update inputs')
    return doc


def definition(profile, parent, user):
    need(re.fullmatch(ID,parent) and re.fullmatch(r'[A-Za-z0-9_.:-]+',user), 'Invalid image or user')
    if profile == 'paperless':
        here = ROOT/'security/personal_data'
        freeze = (ROOT/'security/custom_images/freeze-debian-sources.sh').read_text()
        need(freeze.count('20261211T000000Z') == 1, 'Unexpected snapshot guard')
        files = {'freeze-debian-sources.sh':freeze.replace('20261211T000000Z', SNAPSHOT).encode(),
                 'Dockerfile':(here/'os-refresh.Dockerfile').read_text().encode(),
                 'prepare-snapshot.sh':(here/'prepare-snapshot.sh').read_text().encode()}
        args = dict(BASE_IMAGE=PAPERLESS, RUNTIME_USER=user, DEBIAN_SNAPSHOT=SNAPSHOT)
    else:
        need(profile in ROLES, 'Unexpected header target')
        files = {'Dockerfile':RECIPE.read_text().encode()}
        args = dict(BASE_IMAGE='homelab-trial-'+profile+':original', RUNTIME_USER=user,
                    DEBIAN_SUITE='trixie', PATCH_PACKAGE=HEADER, PATCH_VERSION=VERSIONS[1])
    item = dict(parent=parent, snapshot=SNAPSHOT, args=args, files={k:sha(v) for k,v in files.items()},
                signed_archive=INDEX if profile != 'paperless' else {})
    return files, {**item, 'sha256':sha(json.dumps(item,sort_keys=True).encode())}


def archive(folder):
    for path, checksum in INDEX.items():
        target = folder/'archive'/path
        target.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(3):
            try:
                body = fetch('https://snapshot.debian.org/archive/debian-security/'+SNAPSHOT+'/'+path, checksum)
                break
            except (URLError, TimeoutError):
                if attempt == 2:
                    raise RuntimeError('Snapshot fetch failed') from None
                time.sleep(5)
        target.write_bytes(body)
        if path.endswith('.xz'):
            target.with_suffix('').write_bytes(lzma.decompress(body))


def patch(r, profile):
    r.mark('build-verified-layer')
    if profile == 'paperless':
        r.pull(PAPERLESS)
        base = inspect_image(r,PAPERLESS)
        need(base['Id'] == PUBLISHER_ID, 'Unexpected Paperless platform image')
    else:
        base = inspect_image(r,r.images['before'])
    user = base['Config'].get('User') or '0'
    files, context = definition(profile,base['Id'],user)
    folder = r.work/'verified-build'
    folder.mkdir()
    for key,data in files.items():
        (folder/key).write_bytes(data)
    command = ['docker','build','--platform','linux/amd64','--pull=false','--progress','plain',
               '--iidfile',r.work/'patched.iid']
    if profile != 'paperless':
        archive(folder)
        command += ['--network','none']
        r.text(['docker','image','tag',base['Id'],context['args']['BASE_IMAGE']])
    for key,value in context['args'].items():
        command += ['--build-arg',key+'='+value]
    result = r.run(command+[folder],timeout=1500,check=False)
    if result.returncode:
        lines = (result.stdout+result.stderr).decode(errors='replace').splitlines()
        print(json.dumps([line[:220] for line in lines if 'ERROR:' in line or 'E: ' in line][-5:]),flush=True)
        raise RuntimeError('Candidate image build failed')
    after = inspect_image(r,(r.work/'patched.iid').read_text().strip())
    need(after['Id'] != base['Id'] and after['Config']['User'] == user, 'Runtime user or image identity mismatch')
    for k in ('Entrypoint','Cmd','WorkingDir','Env','Healthcheck','ExposedPorts','Volumes'):
        need(base['Config'].get(k) == after['Config'].get(k), 'Unexpected runtime settings change')
    old, new = (package_inventory(r,t['Id']) for t in (base,after))
    changes = {k:[old.get(k),new.get(k)] for k in old.keys() | new.keys() if old.get(k) != new.get(k)}
    if profile != 'paperless':
        need(changes == {HEADER:VERSIONS} and after['RootFS']['Layers'][:-1] == base['RootFS']['Layers'],
             'Header update must change only the selected package in one layer')
    else:
        need(changes and old.keys() <= new.keys(), 'OS hardening missing or package removed')
    r.images['after'] = after['Id']
    r.contexts['after'] = context
    return changes


def paired(profile,work,controller):
    history()
    batch,name,variant = ROLES[profile]
    supporting = {}
    if batch == 1:
        r = Build(name,work,controller)
        parent = r.build('after')
        prior = r.contexts['after']
        same = copy.deepcopy(r.policy[name]['after'])
        if name == 'code-server':
            same['developer_tool_versions'] = {k:same[k]['version'] for k in ('go','github_cli')}
        r.policy[name]['before'] = same
    else:
        r = Runtime(name,work,controller)
        role = variant.removeprefix('after-')
        r.initialize_scans()
        parent = r.images[variant]
        prior = r.contexts[variant]
        supporting = {k:r.images['after-'+k] for k in r.actual['after'] if k != role}
        r.actual['before'] = dict(r.actual['after'])
        r.selected = copy.deepcopy(r.selected)
        r.selected['versions']['before'] = r.selected['versions']['after']
        if name == 'paperless':
            r.selected['versions']['after'] = '3.6.2'
    r.images = {'before':parent}
    r.contexts = {'before':prior}
    changes = patch(r,profile)
    if batch == 2:
        r.actual['after'][role] = r.images['after']
        r.controllers = {phase:load_controller(name,phase,r.actual[phase]) for phase in ('before','after')}
    return r, supporting, changes
