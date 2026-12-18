"""Hosted Kuma update and recovery with real HTTP and MongoDB checks."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from homelab.config import need
from homelab.io import write_private
from security.control_images import stateful, trial as control
from security.custom_images.builder import hosted_guard
from security.go_updates import build as go
from security.kuma_updates import build, mongo, verify
from security.node_updates.verify import SCOPE
from security.spawn_updates import trial as spawn


class Kuma(spawn.Kuma):
    def bind_images(self,pair,*args):
        rows = control.ControlRuntime.bind_images(self,pair,*args)
        app = rows['kuma']
        need(app['Image']==rows['fixture']['Image'] and app['Image'] in self.images.values(),'Image drift')
        if app['State']['Running']:
            def wait():
                if self.run(['docker','exec',app['Id'],'/app/extra/healthcheck'],check=False,timeout=40).returncode:
                    raise ValueError('Service starting')
            control.eventually(wait)
            source = "console.log(JSON.stringify(process.argv.slice(1).map(p=>require('/app/node_modules/'+p+'/package.json').version)))"
            versions = self.text(['docker','exec',app['Id'],'node','-e',source,'mongodb','tar','cross-spawn'])
            self.observed.append(dict(copy=pair[0].parent.name+'/'+pair[0].name,image=app['Image'],
                                      versions=json.loads(versions),health=True))
        return rows


def baseline(args):
    r = Kuma(args,control.read_policy()['kuma'])
    r.observed = []
    node,inputs = spawn.previous_node(r,r.actual['after']['kuma'])
    js,js_context = spawn.build.patch(r,node)
    original,ctx = go.patch(r,'kuma',js,go.compile_helper(r))
    lineage = dict(os_build=r.custom_builds['kuma'],node_context=inputs,node_image=node,
                   js_image=js,js_context=js_context)
    return r,original,ctx,lineage


def trial(args):
    hosted_guard()
    r,parent,original,lineage = baseline(args)
    image,candidate = build.patch(r,parent)
    r.actual['before']['kuma'] = parent
    r.actual['after']['kuma'] = image
    r.images = dict(original=parent,candidate=image)
    r.contexts = dict(original=original,candidate=candidate)
    r.prepare_scanner()
    for key in r.images:
        r.scan(key)
        write_private(args.output.with_name('kuma-'+key+'-sbom.json'),r.sboms[key])
    verify.paired(r.scans,r.sboms)
    database = mongo.exercise(r)
    try:
        checks,details = stateful.exercise(r)
        details.update(runtime=r.observed,mongodb=database)
    finally:
        r.cleanup()
    need(not r.text(['docker','ps','-aq']),'Residual test containers')
    checks.append('owned-containers-volumes-networks-removed')
    proof = dict(kind='homelab-kuma-dependencies-v1',controller_commit=args.controller_sha,profile='kuma',
                 platform='linux/amd64',scan_time_utc=datetime.now(timezone.utc).isoformat(),lock_sha256=build.LOCK,
                 images=r.images,contexts=r.contexts,policy_input=r.selected,checks=checks,details=details,
                 scans=r.scans,scanner_version='0.77.0',frozen_databases=r.database,lineage=lineage,
                 archive_roundtrip=True,runtime_smoke=True,**dict.fromkeys(SCOPE,False))
    write_private(args.output,proof)
    r.mark('verify-runtime-and-monitor-recovery')
    verify.verify(args.controller_sha,proof,r.sboms)
    print(json.dumps({'completed':'kuma','checks':len(checks),'database_stages':len(mongo.STEPS)}))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.set_defaults(profile='kuma')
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
