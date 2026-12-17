"""Fetch only locked npm releases. No package installation or lifecycle scripts on the host."""
from __future__ import annotations

import base64
import hashlib
import io
import json
from pathlib import Path, PurePosixPath

import subprocess
import tarfile
import urllib.request

from homelab.config import need

HERE = Path(__file__).resolve().parent
LOCK_SHA256 = '513b0b1189cac3b75a17511371117e544ede52180e7077da2a9653feb00a4612'
LIMIT = 16 * 1024**2
VERIFY = """
const crypto = require('node:crypto');
const {key, row} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const payload = row.name + '@' + row.version + ':' + row.integrity;
const pub = crypto.createPublicKey({key:Buffer.from(key, 'base64'), format:'der', type:'spki'});
if (pub.asymmetricKeyType !== 'ec' || pub.asymmetricKeyDetails.namedCurve !== 'prime256v1' ||
    !crypto.verify('sha256', Buffer.from(payload), pub, Buffer.from(row.signature, 'base64'))) process.exit(1);
"""


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def source(name):
    return (HERE/name).read_bytes().replace(b'\r\n', b'\n')


def policy():
    raw = source('lock.json')
    need(digest(raw) == LOCK_SHA256, 'Review changed npm release identities before rebuilding')
    return json.loads(raw)


def verify(raw, row):
    key = policy()['key']
    need(len(raw) <= LIMIT and row['integrity'] == 'sha512-' + base64.b64encode(hashlib.sha512(raw).digest()).decode(),
         'Package integrity mismatch')
    process = subprocess.run(['node', '-e', VERIFY], input=json.dumps({'key': key['key'], 'row': row}).encode(),
                             capture_output=True, timeout=15)
    need(process.returncode == 0, 'Invalid npm registry signature')


def extract(raw, row, directory):
    verify(raw, row)
    directory.mkdir()
    members = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as stream:
        for item in stream:
            parts = PurePosixPath(item.name).parts
            need(parts and parts[0] == 'package' and '..' not in parts and '\\' not in item.name
                 and ':' not in item.name and not item.issparse(), 'Unsafe npm entry')
            if item.isdir():
                continue
            need(len(parts) >= 2 and item.isreg() and 'node_modules' not in parts and len(members) < 6000,
                 'Unsupported npm entry')
            relative = '/'.join(parts[1:])
            total += item.size
            need(total <= 4*LIMIT and relative not in members, 'Unexpected npm archive size or duplicate')
            path = directory / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            content = stream.extractfile(item).read()
            with path.open('xb') as output:
                output.write(content)
            path.chmod(0o755 if item.mode & 0o111 else 0o644)
            members[relative] = digest(content)
    pkg = json.loads((directory/'package.json').read_bytes())
    need(all(pkg[key] == row[key] for key in ('name', 'version', 'license')), 'Unexpected npm package identity')
    licenses = {path: sha for path, sha in members.items() if Path(path).name.lower().startswith(('license','licence','notice'))}
    need(licenses, 'Packaged license text missing')
    return {'archive_sha256':digest(raw), 'licenses':licenses, 'file_count':len(members),
            'files_sha256':digest(json.dumps(members,sort_keys=True).encode())}


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def prepare(profile, directory):
    directory.mkdir()
    payload = directory/'payload'
    payload.mkdir()
    for name in ('Dockerfile','install.cjs','lock.json'):
        (directory/name).write_bytes(source(name))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), Direct)
    proof = {}
    for row in policy()['profiles'][profile]:
        pkg = row['name']
        need(row['url'] == f"https://registry.npmjs.org/{pkg}/-/{pkg}-{row['version']}.tgz",
             'Unrecognized package URL')
        with opener.open(row['url'],timeout=50) as resp:
            raw = resp.read(LIMIT+1)
        proof[pkg] = extract(raw, row, payload/pkg)
    return proof


def context(profile, parent, packages):
    data = {'profile':profile,'parent':parent,'packages':packages,
            'files':{x:digest(source(x)) for x in ('Dockerfile','install.cjs','lock.json')}}
    return {**data,'sha256':digest(json.dumps(data, sort_keys=True).encode())}


def expected(profile):
    raw = source('package-files.json')
    need(digest(raw) == '0886d52bc198de2a4b3d642933529ddd3a35956b2536053a721d3b67dac83f16',
         'Reviewed archive contents changed')
    records = json.loads(raw)
    return {x['name']: records[x['name']] for x in policy()['profiles'][profile]}
