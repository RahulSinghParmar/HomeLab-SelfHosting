"""Closed package-only follow-up to the validated personal-data images."""
import json
import lzma
from pathlib import Path
import re
import shutil
import time
from urllib.error import URLError

from homelab.config import need
from security.personal_data.policy import SERVICE_KEYS, TARGET_PATCHES, digest
from tools.security_review_trial import fetch

RECIPE = Path(__file__).with_name('package-refresh.Dockerfile')
SECURITY_SNAPSHOT = '20261215T000000Z'
SECURITY_ARCHIVE = 'https://snapshot.debian.org/archive/debian-security/'+SECURITY_SNAPSHOT+'/'
ARCHIVES = {
    'trixie': {
        'InRelease': '9186a1306695eeed077108632f68f67712c0b06d639e42675940721f88b06290',
        'main/binary-amd64/Packages.xz': '9f7ebbcdfbc988e3ec0f096aa4760af609a3fedd8867e9781ebd130d172fdb6e',
        'main/binary-all/Packages.xz': '9d65e9b91404fcc9189c3c1af046180ec1662fdf9dadc9ba52eeaa7ac88a17a4',
        'deb': ('pool/updates/main/o/openexr/libopenexr-3-1-30_3.2.12-1~deb13u2_amd64.deb',
                'b0bc4b7a993bf91c94b7e552d1fa3f9b891b98d7d7af3a5b1123f1d2017cb32c'),
    },
    'bookworm': {
        'InRelease': 'c37ff58d97a3f21505b9975f69c7783254a2a9e8a59baa5fa515d5a7cee64800',
        'main/binary-amd64/Packages.xz': '69b663240c3a8e36a92d2e942c6135dd27a8137b34288cd3f1658242687df38a',
        'main/binary-all/Packages.xz': '44923c0f8a4518078ea628f20501af747f3a395541078fce00182579e9a661fb',
        'deb': ('pool/updates/main/p/perl/perl-base_5.36.0-7+deb12u4_amd64.deb',
                'd7d1943aec9597629bf73075efcc5ef6dc9bda96d78e80d843156ecd448478b8'),
    },
}

# Exercise a normal image through Immich's bundled Sharp and global libvips.
SHARP_SMOKE = """
const sharp = require('sharp');
(async () => {
  const png = await sharp({
    create: {width: 4, height: 4, channels: 3, background: '#325a94'}
  }).png().toBuffer();
  const { data, info } = await sharp(png).resize(2, 2).raw().toBuffer({resolveWithObject: true});
  if (info.width !== 2 || info.height !== 2 || info.channels !== 3 ||
      !data.equals(Buffer.from([50,90,148,50,90,148,50,90,148,50,90,148]))) process.exit(1);
  console.log('sharp-roundtrip-ok');
})().catch(() => process.exit(1));
"""


def build_args(profile, user):
    row = TARGET_PATCHES[profile]
    need(re.fullmatch(r'[A-Za-z0-9_.:-]+', user), 'Unsupported package patch runtime user')
    return {'BASE_IMAGE': 'homelab-security-'+profile+':package-baseline',
            'RUNTIME_USER': user, 'DEBIAN_SUITE': row['suite'],
            'PATCH_PACKAGE': row['package'], 'PATCH_VERSION': row['after']}


def archive_inputs(suite):
    selected = ARCHIVES[suite]
    entries = {'dists/'+suite+'-security/'+path: sha
               for path, sha in selected.items() if path != 'deb'}
    path, sha = selected['deb']
    return {**entries, path: sha}


def context(args):
    files = {'Dockerfile': digest(RECIPE.read_bytes().replace(b'\r\n', b'\n')),
             **{'archive/'+path: sha for path, sha in archive_inputs(args['DEBIAN_SUITE']).items()}}
    identity = digest(json.dumps({'files': files, 'build_args': args}, sort_keys=True).encode())
    return {'files': files, 'sha256': identity}


def prepare_archive(root, suite):
    for relative, expected in archive_inputs(suite).items():
        destination = root/'archive'/relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(3):
            try:
                payload = fetch(SECURITY_ARCHIVE+relative, expected)
                break
            except (URLError, TimeoutError):
                if attempt == 2:
                    raise RuntimeError('Dated Debian package input could not be fetched') from None
                time.sleep(2*(attempt+1))
        destination.write_bytes(payload)
        if destination.suffix == '.xz':
            # The same InRelease also signs the uncompressed index. APT can
            # use either representation on the local read-only archive.
            destination.with_suffix('').write_bytes(lzma.decompress(payload))


def inspect_image(runtime, reference):
    return json.loads(runtime.text(['docker', 'image', 'inspect', reference]))[0]


def package_inventory(runtime, image):
    output = runtime.text(['docker', 'run', '--rm', '--network', 'none', '--entrypoint', 'dpkg-query',
                           image, '-W', '-f=${binary:Package}\t${Version}\t${db:Status-Status}\n'])
    entries = [line.split('\t') for line in output.splitlines()]
    return {name.removesuffix(':amd64'): version for name, version, status in entries if status == 'installed'}


def build(runtime):
    profile = runtime.profile
    row = TARGET_PATCHES[profile]
    role = row['role']
    parent = runtime.actual['before'][role]
    before = inspect_image(runtime, parent)
    args = build_args(profile, before['Config'].get('User') or '0')
    runtime.text(['docker', 'image', 'tag', before['Id'], args['BASE_IMAGE']])
    runtime.mark('build-package-only-'+row['package'])
    tag = 'homelab-security-'+profile+':package-patch'
    build_root = runtime.work/'package-context'
    build_root.mkdir()
    shutil.copyfile(RECIPE, build_root/'Dockerfile')
    prepare_archive(build_root, row['suite'])
    result = runtime.run(['docker', 'build', '--platform', 'linux/amd64', '--pull=false', '--network', 'none',
                          '--progress', 'plain', '--tag', tag,
                          *(part for key, value in args.items() for part in ('--build-arg', key+'='+value)),
                          build_root], timeout=1200, check=False)
    if result.returncode:
        # Build diagnostics originate solely from the public APT transaction.
        lines = (result.stdout+result.stderr).decode(errors='replace').splitlines()
        print(json.dumps({'package_build_errors': [line[:300] for line in lines
                         if any(mark in line for mark in ('E: ', 'Err:', 'ERROR:', 'error:'))][-8:]}), flush=True)
    need(result.returncode == 0, 'Signed targeted package build failed')
    after = inspect_image(runtime, tag)
    need(after['Config']['User'] == args['RUNTIME_USER'], 'Package image runtime user changed')
    baseline_packages = package_inventory(runtime, before['Id'])
    candidate_packages = package_inventory(runtime, after['Id'])
    changed = {name: [baseline_packages.get(name), candidate_packages.get(name)]
               for name in baseline_packages.keys() | candidate_packages.keys()
               if baseline_packages.get(name) != candidate_packages.get(name)}
    need(changed == {row['package']: [row['before'], row['after']]}, 'Installed package transaction differs from review')
    for key in ('Entrypoint', 'Cmd', 'WorkingDir', 'Env', 'Healthcheck', 'ExposedPorts', 'Volumes'):
        need(before['Config'].get(key) == after['Config'].get(key), 'Published image runtime settings changed')
    need(before['RootFS']['Layers'] == after['RootFS']['Layers'][:-1]
         and before['Id'] != after['Id'], 'Package patch must add one layer to its verified baseline')
    runtime.actual['after'][role] = after['Id']
    runtime.package_build = {'context': context(args), 'build_args': args, 'changed_packages': changed,
                             'parent_image_id': before['Id'], 'candidate_image_id': after['Id']}


def observe(functional, rows, phase):
    runtime = functional.r
    profile = runtime.profile
    row = TARGET_PATCHES[profile]
    role = row['role']
    images = {}
    for service, key in SERVICE_KEYS[profile].items():
        expected = inspect_image(runtime, runtime.actual[phase][key])['Id']
        need(rows[service]['Image'] == expected, 'Package profile used an unexpected image')
        images[service] = expected
    service = 'immich-server' if profile == 'immich' else 'affine'
    container = rows[service]['Id']
    version = functional.execute(container, 'dpkg-query', '-W', '-f=${Version}', row['package'])
    need(version == row[phase], 'Running application package differs from the selected version')
    if profile == 'immich':
        # Debian preserves the former SONAME. Check the dynamic loader and
        # the normal Sharp pipeline in this installation.
        script = ('set -eu; library="$(dpkg-query -L libopenexr-3-1-30 | grep "/libOpenEXR-3_1.so.30$")"; '
                  'test -f "$library"; result="$(ldd -r "$library")"; '
                  'if printf "%s\\n" "$result" | grep -Eq "not found|undefined symbol"; then exit 1; fi; '
                  'cd /usr/src/app/server; exec node -e "$1"')
        smoke = functional.execute(container, 'sh', '-ec', script, 'openexr-smoke', SHARP_SMOKE)
        need(smoke == 'sharp-roundtrip-ok', 'Immich image processing fixture failed')
    else:
        smoke = functional.execute(container, '/usr/bin/perl', '-e', 'print join("-", qw(perl runtime ok))')
        need(smoke == 'perl-runtime-ok', 'AFFiNE Perl runtime fixture failed')
    return {'package_version': version, 'service_images': images, 'runtime_smoke': smoke}
