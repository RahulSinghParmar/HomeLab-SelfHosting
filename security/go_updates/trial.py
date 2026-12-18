"""Exercise only the reviewed Linux helpers on empty hosted runners."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab.config import need
from homelab.io import write_private
from security.control_images import matrix_profile, stateful, trial as control
from security.custom_images.builder import hosted_guard
from security.go_updates import build, verify
from security.node_updates.verify import SCOPE
from security.personal_data.package_patch import inspect_image
from security.spawn_updates import trial as spawn


class Kuma(spawn.Kuma):
    def bind_images(self, pair, *args):
        rows = control.ControlRuntime.bind_images(self, pair, *args)
        app = rows['kuma']
        need(app['Image'] == rows['fixture']['Image'] and app['Image'] in self.images.values(),
             'Kuma fixture changed')
        if app['State']['Running']:
            def healthy():
                test = self.run(['docker','exec',app['Id'],'/app/extra/healthcheck'],check=False,timeout=40)
                if test.returncode or b'Health Check OK' not in test.stderr:
                    raise ValueError('Waiting for the local HTTP service')
            control.eventually(healthy)
            self.observed.append({'copy':pair[0].parent.name+'/'+pair[0].name,'image':app['Image'],
                                  'health':True, **spawn.observe(self,app['Id'],'candidate')})
        return rows


def prepare(args):
    name = args.profile
    policy = control.read_policy()[name]
    lineage = {}
    if name == 'kuma':
        r = Kuma(args,policy)
        r.observed = []
        node, inputs = spawn.previous_node(r,r.actual['after']['kuma'])
        original, context = spawn.build.patch(r,node)
        lineage = dict(os_build=r.custom_builds[name],node_context=inputs,node_image=node)
        r.actual['before'][name] = original
        r.images['original'] = original
        r.contexts['original'] = context
    else:
        r = control.ControlRuntime(args,verify.matrix_policy())
        for role,ref in r.actual['before'].items():
            iid = inspect_image(r,ref)['Id']
            need(iid == build.lock()['publishers'][role], 'Unreviewed Matrix image')
            if role != 'element':
                r.images['original-'+role] = iid
                r.contexts['original-'+role] = {'sha256':ref.split('@sha256:')[1]}
    binary = build.compile_helper(r)
    for role in build.ROLES[name]:
        src,dst = verify.keys(role)
        image,context = build.patch(r,role,r.images[src],binary)
        r.actual['after'][role] = image
        r.images[dst] = image
        r.contexts[dst] = context
    return r,lineage


def trial(args):
    hosted_guard()
    name = args.profile
    r,lineage = prepare(args)
    r.prepare_scanner()
    for key in r.images:
        r.scan(key)
        write_private(args.output.with_name(name+'-'+key+'-sbom.json'),r.sboms[key])
    try:
        if name == 'matrix':
            checks,details = matrix_profile.exercise(r,helper_rebuild=True)
        else:
            checks,details = stateful.exercise(r)
            details['runtime'] = r.observed
    finally:
        r.cleanup()
    need(not r.text(['docker','ps','-aq']),'Incomplete trial cleanup')
    checks.append('owned-containers-volumes-networks-removed')
    proof = {'kind':'homelab-go-runtime-v1','controller_commit':args.controller_sha,'profile':name,
             'platform':'linux/amd64','scan_time_utc':datetime.now(timezone.utc).isoformat(),
             'lock_sha256':build.LOCK,'images':r.images,'contexts':r.contexts,'policy_input':r.selected,
             'checks':checks,'details':details,'scans':r.scans,'scanner_version':'0.77.0',
             'frozen_databases':r.database,'lineage':lineage,'runtime_smoke':True,
             **dict.fromkeys(SCOPE,False)}
    write_private(args.output,proof)
    r.mark('verify-runtime-inventories-and-recovery')
    verify.verify(name,args.controller_sha,proof,r.sboms)
    print(json.dumps({'completed':name,'checks':len(checks)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=build.ROLES,required=True)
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
