"""Isolated media dependency comparisons on disposable hosted Linux only."""
import argparse
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from homelab.config import need
from homelab.io import write_private
from security.custom_images.builder import hosted_guard
from security.custom_images.verify import scan_binding
from security.media_images import trial as mt
from security.media_updates.layers import LOCK, pins, digest, overlay
from security.media_updates.recovery import Immich, Media
from security.media_updates.verify import verify
from security.node_updates.verify import SCOPE
from security.personal_data import package_patch as patch
from security.personal_data.runtime import Runtime


def add(r, key, ref, inputs=None):
    r.images[key] = patch.inspect_image(r, ref)['Id']
    context = inputs or {'publisher':ref}
    r.contexts[key] = {'inputs':context,'sha256':digest(context)}


def media(args):
    name = args.profile
    mt.GROUPS[name] = ('bazarr','radarr') if name == 'bazarr' else (name,)
    data = mt.policy()
    if name == 'bazarr':
        # Respect the library manager dependency, keep the companion fixed.
        data['components']['radarr']['before'] = data['components']['radarr']['after']
    row = data['components'][name]
    row['before'] = row['after']
    if name == 'lidarr':
        row['after'] = {'image':pins()[name]['ref'], 'version':'3.1.6.5079'}
    selected = mt.selected_images(name,data)
    if name == 'bazarr':
        # Address LinuxServer's Docker Hub repository directly with the same digests.
        selected = {phase:{role:ref.replace('lscr.io/','docker.io/') for role,ref in refs.items()}
                    for phase,refs in selected.items()}
    r = mt.MediaRuntime(args, selected)
    r.probe_image = mt.probe_image(ROOT)
    r.pull(r.probe_image)
    add(r,'original',r.actual['before'][name])
    need(r.images['original']==row['before']['image_id'],'Baseline drift')
    parent = r.selected['after'][name]
    if name == 'lidarr':
        add(r,'publisher',parent)
    r.mark('verify-and-replace-'+('musl-runtime' if name=='lidarr' else 'bazarr-certifi'))
    candidate, context = overlay(r,name,parent)
    r.actual['after'][name] = candidate
    add(r,'candidate',candidate,context)
    return r, Media(r,data)


def immich(args):
    r = Runtime('immich',args.work_root,args.controller_sha,package_only=True)
    os.environ.clear()
    os.environ.update(r.env)
    r.actual['before'].update(r.actual['after'])
    r.package_only = False
    add(r,'original-server',r.actual['before']['server'],r.package_build['context'])
    add(r,'original',r.actual['before']['machine_learning'])
    refs = {k:pins()[k]['ref'] for k in ('server','ml')}
    for role, ref in refs.items():
        r.mark('pull-matched-'+role)
        r.pull(ref)
        need(patch.inspect_image(r,ref)['Id']==pins()[role]['image_id'], 'Unexpected Immich publisher')
    server = refs['server']
    spec = patch.TARGET_PATCHES['immich']
    installed = patch.package_inventory(r,server)[spec['package']]
    context = {'publisher':server}
    if installed == spec['before']:
        helper = copy.copy(r)
        helper.work = r.work/'new-server'
        helper.work.mkdir()
        helper.actual = {'before':{'server':server},'after':{}}
        patch.build(helper)
        server = helper.actual['after']['server']
        context['package'] = helper.package_build['context']
    else:
        need(installed == spec['after'], 'Review unexpected OpenEXR package')
    add(r,'candidate-server',server,context)
    add(r,'publisher',refs['ml'])
    r.mark('verify-and-replace-anyio')
    final, context = overlay(r,'ml',refs['ml'])
    add(r,'candidate',final,context)
    r.selected['after'] = dict(r.selected['before'],server=refs['server'],machine_learning=refs['ml'])
    r.selected['versions']['after'] = '3.4.3'
    r.actual['after'].update(server=server,machine_learning=final)
    return r, Immich(r)


def trial(args):
    hosted_guard()
    name = args.profile
    r, lifecycle = immich(args) if name=='immich' else media(args)
    need(len(set(r.images.values()))==len(r.images),'Duplicate actual output')
    r.prepare_scanner()
    for key, image in r.images.items():
        r.scan(key)
        scan_binding(r.scans[key],image,r.contexts[key])
        print(json.dumps({'critical_packages':sorted({v['package'] for v in r.scans[key]['vulnerabilities']
                                                       if v['severity']=='CRITICAL'})}),flush=True)
        write_private(args.output.with_name(name+'-'+key+'-sbom.json'),r.sboms[key])
        print(json.dumps({'variant':key,'counts':r.scans[key]['vulnerability_counts']}),flush=True)
    if name == 'immich':
        checks, details = lifecycle.run()
    else:
        try:
            checks, details = lifecycle.run()
        except Exception:
            r.failure_diagnostics()
            raise
        finally:
            r.cleanup()
        need(not r.text(['docker','ps','-aq']), 'Unrelated containers detected')
        checks.append('owned-resources-cleaned')
    record = {'kind':'homelab-media-update-v1','profile':name,'controller_commit':args.controller_sha,
              'platform':'linux/amd64','scan_time_utc':datetime.now(timezone.utc).isoformat(),
              'images':r.images,'contexts':r.contexts,'policy_input':r.selected,'checks':checks,'details':details,
              'scans':r.scans,'frozen_databases':r.database,'scanner_version':'0.77.0','lock_sha256':LOCK,
              **dict.fromkeys(SCOPE,False)}
    write_private(args.output,record)
    r.mark('verify-recovery-and-compare-package-findings')
    verify(name,args.controller_sha,record,r.sboms)
    print(json.dumps({'completed':name,'checks':len(checks)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=['lidarr','bazarr','immich'],required=True)
    parser.add_argument('--controller-sha',required=True)
    parser.add_argument('--work-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    try:
        trial(parser.parse_args())
    except Exception as error:
        print(json.dumps({'failure':type(error).__name__,
                          'frames':[(Path(f.filename).name,f.name,f.lineno)
                                    for f in traceback.extract_tb(error.__traceback__)[-8:]]}),file=sys.stderr)
        raise SystemExit(1)
