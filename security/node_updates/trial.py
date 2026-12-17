"""Build, scan and restore only on disposable GitHub-hosted Linux machines."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from homelab.config import need
from homelab.io import write_private
from security.control_images import trial as control
from security.control_images.stateful import exercise
from security.custom_images.builder import hosted_guard
from security.personal_data.functional import Functional
from security.personal_data.runtime import Runtime
from security.personal_data.package_patch import inspect_image, package_inventory
from security.node_updates import packages
from security.node_updates.verify import SCOPE, verify


def candidate(runtime, parent):
    profile = runtime.profile
    runtime.mark('verify-locked-packages')
    ctx = runtime.work/'node-context'
    inputs = packages.prepare(profile, ctx)
    need(inputs == packages.expected(profile), 'Verified package file set differs')
    image = inspect_image(runtime, parent)
    base = 'homelab-trial-' + profile + ':pre-node'
    runtime.text(['docker', 'image', 'tag', parent, base])
    user = image['Config'].get('User') or '0'
    need(re.fullmatch(r'[A-Za-z0-9_.:-]+', user), 'Unexpected image user')
    runtime.mark('offline-application-layer')
    target = runtime.work/'application.iid'
    result = runtime.run(['docker', 'build', '--progress=plain', '--network=none', '--pull=false',
                          '--platform=linux/amd64', '--iidfile', target,
                          '--build-arg', 'RUNTIME_USER='+user, '--build-arg', 'BASE_IMAGE='+base,
                          '--build-arg', 'PROFILE='+profile, ctx], timeout=360, check=False)
    if result.returncode:
        # Only the offline build of public packages has run. No test accounts exist yet.
        lines = (result.stdout+result.stderr).decode(errors='replace').splitlines()
        print(json.dumps({'build_diagnostics':[s[:240] for s in lines if 'Error' in s or 'install.cjs:' in s][-10:]}))
        raise RuntimeError('Offline build failed')
    iid = target.read_text().strip()
    need(re.fullmatch('sha256:[a-f0-9]{64}',iid), 'Actual candidate ID required')
    after = inspect_image(runtime, iid)
    need(after['Id'] == iid and image['Id'] == parent and image['RootFS']['Layers'] == after['RootFS']['Layers'][:-1],
         'Expected one new application layer')
    for field in ('User','Entrypoint','Cmd','Env','Healthcheck','WorkingDir','Volumes','ExposedPorts','Labels'):
        need(image['Config'].get(field) == after['Config'].get(field), 'Inherited settings changed')
    need(package_inventory(runtime,parent) == package_inventory(runtime,iid),
         'Application layer changed installed OS packages')
    smoke = runtime.work/'smoke'
    smoke.mkdir()
    # Only these committed inputs are shared with the capability-free container.
    # Keep the restrictive umask on the rest of the trial, including recovery data.
    smoke.chmod(0o755)
    for name in ('install.cjs','lock.json'):
        shutil.copyfile(ctx/name, smoke/name)
        (smoke/name).chmod(0o644)
    runtime.mark('runtime-user-imports-and-behavior')
    result = runtime.run(['docker','run','--rm','--network','none','--cap-drop','ALL',
                           '--security-opt','no-new-privileges','--pids-limit','128','--memory','768m',
                           '--mount','type=bind,src='+str(smoke)+',dst=/patch,readonly',
                           '--entrypoint','node',iid,'/patch/install.cjs','smoke',profile], timeout=100, check=False)
    if result.returncode:
        # This offline process runs before any account, service or recovery key exists.
        lines = result.stderr.decode(errors='replace').splitlines()
        print(json.dumps({'smoke_diagnostics':[s[:200] for s in lines if 'Error' in s or
                                               'install.cjs:' in s or 'docker:' in s][:8]}), flush=True)
        raise RuntimeError('Isolated runtime smoke failed')
    output = result.stdout.decode()
    need(output.strip().endswith('verified-'+profile), 'Application dependency smoke did not pass')
    return iid, packages.context(profile, parent, inputs)


def trial(args):
    hosted_guard()
    name = args.profile
    if name == 'affine':
        r = Runtime(name, args.work_root, args.controller_sha, package_only=True)
        os.environ.clear()
        os.environ.update(r.env)
        prior_context = r.package_build['context']
        original_context = r.custom_builds[name]['context']
    else:
        r = control.ControlRuntime(args, control.read_policy()[name])
        prior_context = r.custom_builds[name]['context']
        original_context = {'sha256':r.selected['before'][name].split('@sha256:')[1]}
    parent = r.actual['after'][name]
    final, node_context = candidate(r, parent)
    # Controllers refer to these dictionaries, including in the independent fresh installation.
    r.actual['after'][name] = final
    r.images = {'original':inspect_image(r, r.actual['before'][name])['Id'], 'parent':parent, 'candidate':final}
    r.contexts = {'original':original_context,'parent':prior_context,'candidate':node_context}
    need(len(set(r.images.values())) == 3, 'Original, patched OS and new dependency layer must be distinct')
    r.prepare_scanner()
    for phase in r.images:
        r.scan(phase)
        write_private(args.output.with_name(name+'-'+phase+'-sbom.json'), r.sboms[phase])
    if name == 'affine':
        checks, details = Functional(r).run()
    else:
        try:
            checks, details = exercise(r)
        finally:
            r.cleanup()
        need(not r.text(['docker','ps','-aq']), 'Unrelated containers detected')
        checks.append('owned-containers-volumes-networks-removed')
    r.mark('verify-scans-and-restore')
    record = {'kind':'homelab-node-update-v1','profile':name,'controller_commit':args.controller_sha,
              'platform':'linux/amd64','scan_time_utc':datetime.now(timezone.utc).isoformat(),
              'images':r.images,'contexts':r.contexts,'policy_input':r.selected,'os_build':r.custom_builds[name],
              'checks':checks,'details':details,'scans':r.scans,'frozen_databases':r.database,
              'scanner_version':'0.77.0','lock_sha256':packages.LOCK_SHA256,
              'runtime_smoke':True,'os_packages_preserved':True,'runtime_settings_preserved':True,
              **dict.fromkeys(SCOPE,False)}
    write_private(args.output, record)
    summary = verify(name, args.controller_sha, record, r.sboms)
    print(json.dumps({'validated':name,'checks':len(checks),'counts':summary['severity_counts']}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=['affine','kuma'], required=True)
    parser.add_argument('--controller-sha', required=True)
    parser.add_argument('--work-root',type=Path, required=True)
    parser.add_argument('--output',type=Path, required=True)
    try:
        trial(parser.parse_args())
    except Exception as error:
        print(json.dumps({'failure':type(error).__name__,
                          'frames':[(Path(f.filename).name,f.name,f.lineno)
                                    for f in traceback.extract_tb(error.__traceback__)[-8:]]}),file=sys.stderr)
        raise SystemExit(1)
