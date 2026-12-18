"""Run paired scans and independent application recovery on disposable Linux only."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from homelab.config import need
from homelab.io import write_private
from security.control_images import trial as control
from security.control_images.stateful import exercise
from security.custom_images.builder import hosted_guard
from security.custom_images.verify import scan_binding
from security.media_images import trial as media
from security.node_updates.trial import candidate as previous_node
from security.node_updates.verify import SCOPE
from security.personal_data.functional import Functional, candidate_spec, SERVICE_KEYS
from security.personal_data.package_patch import inspect_image, TARGET_PATCHES
from security.personal_data.runtime import Runtime
from security.spawn_updates import build, verify


def observe(r,container,phase):
    version = '7.0.6' if phase=='original' else '7.1.2'
    paths = build.paths(r.profile,version)
    script = ("const dirs=JSON.parse(process.argv[1]);for(const d of dirs){"
              "const p=require(d+'/package.json');if(p.name!=='cross-spawn'||p.version!==process.argv[2]"
              "||typeof require(d).sync!=='function')process.exit(1);}console.log('verified')")
    need(r.text(['docker','exec',container,'node','-e',script,json.dumps(paths),version])=='verified',
         'Running application dependency mismatch')
    return {'version':version,'paths':paths}


class Affine(Functional):
    def upgrade_spec(self, original):
        return candidate_spec('affine',original,self.selected['after'],self.r.actual['after'],package_only=True)

    def versions(self,module,plan,pair,phase):
        version = super().versions(module,plan,pair,phase)
        rows = self.r.rows(pair)
        ids = {s:inspect_image(self.r,self.r.actual[phase][k])['Id'] for s,k in SERVICE_KEYS['affine'].items()}
        need(ids=={s:v['Image'] for s,v in rows.items()},'Application or migration image mismatch')
        app = rows['affine']['Id']
        spec = TARGET_PATCHES['affine']
        perl = self.execute(app,'dpkg-query','-W','-f=${Version}',spec['package'])
        need(perl==spec['after'],'Previous Perl fix regressed')
        key = 'original' if phase=='before' else 'candidate'
        self.details['version_observations'][-1].update(service_images=ids,package_version=perl,
                                                      dependency=observe(self.r,app,key))
        return version


class Kuma(control.ControlRuntime):
    def candidate(self,pair,mapping):
        need(mapping=={'kuma':'kuma','fixture':'kuma'},'Unexpected companion')
        config = json.loads(pair[0].read_bytes())
        need(set(config['services'])==set(mapping),'Unexpected role')
        for service in config['services'].values():
            need(service['image']==self.images['original'],'Unverified upgrade source')
            service['image']=self.images['candidate']
        path = self.work/'candidate.compose.json'
        path.write_text(json.dumps(config))
        self.register(path,pair[1])
        return path,pair[1]

    def bind_images(self,pair,*args):
        rows = super().bind_images(pair,*args)
        key, = [k for k,v in self.images.items() if v==rows['kuma']['Image']]
        need(rows['fixture']['Image']==self.images[key], 'Kuma fixture drift')
        if rows['kuma']['State']['Running']:
            self.observed[pair[0].parent.name+'/'+pair[0].name] = {
                'image':self.images[key],**observe(self,rows['kuma']['Id'],key)}
        return rows


class Seerr(media.MediaLifecycle):
    reviewed_baseline = True

    def content(self,plan,pair,cred,phase,label,shared,*,seed=False):
        result = super().content(plan,pair,cred,phase,label,shared,seed=seed)
        row = self.runtime.bind_images(pair)['seerr']
        key = 'original' if phase=='before' else 'candidate'
        need(row['Image']==self.runtime.images[key], 'Seerr image drift')
        self.details.setdefault('runtime',{})[label] = {
            'image':row['Image'],**observe(self.runtime,row['Id'],key)}
        if key=='candidate':
            script = ("const fs=require('node:fs');const d='/app/node_modules/.pnpm';"
                      "const slots=fs.readdirSync(d).filter(s=>s.startsWith('next@16.4.2_'));"
                      "const p=d+'/'+slots[0]+'/node_modules/next/dist/compiled/cross-spawn';"
                      "if(slots.length!==1||require(p)!==require(process.argv[1]))process.exit(1);"
                      "console.log(require(p+'/package.json').version)")
            version = self.runtime.text(['docker','exec',row['Id'],'node','-e',script,build.paths('seerr','7.1.2')[0]])
            need(version=='7.1.2','Next.js dependency regression')
            self.details.setdefault('next_runtime',{})[label] = version
        return result


def baseline(args):
    name = args.profile
    if name=='seerr':
        media.GROUPS[name] = (name,)
        data = media.policy()
        row = data['components'][name]
        row['before'] = row['after']
        r = media.MediaRuntime(args,media.selected_images(name,data))
        r.probe_image = media.probe_image(ROOT)
        r.pull(r.probe_image)
        image = inspect_image(r,r.actual['before'][name])['Id']
        need(image==row['after']['image_id'],'Unexpected Seerr publisher')
        return r, image, {'sha256':row['after']['image'].split('@sha256:')[1]}, Seerr(r,data)
    if name=='affine':
        r = Runtime(name,args.work_root,args.controller_sha,package_only=True)
        os.environ.clear()
        os.environ.update(r.env)
        r.package_only = False
        lifecycle = Affine(r)
    else:
        r = Kuma(args,control.read_policy()[name])
        r.observed = {}
        lifecycle = None
    parent = r.actual['after'][name]
    image,context = previous_node(r,parent)
    r.actual['before'].update(r.actual['after'])
    r.actual['before'][name] = image
    return r,image,context,lifecycle


def trial(args):
    hosted_guard()
    name = args.profile
    r, original, inputs, lifecycle = baseline(args)
    image, context = build.patch(r,original)
    r.actual['after'][name] = image
    r.images = {'original':original,'candidate':image}
    r.contexts = {'original':inputs,'candidate':context}
    r.prepare_scanner()
    for phase,iid in r.images.items():
        r.scan(phase)
        scan = scan_binding(r.scans[phase],iid,r.contexts[phase])
        write_private(args.output.with_name(name+'-'+phase+'-sbom.json'),r.sboms[phase])
        print(json.dumps({'phase':phase,'counts':scan['vulnerability_counts']}),flush=True)
    if name=='affine':
        checks,details = lifecycle.run()
    else:
        try:
            if name=='kuma':
                checks,details = exercise(r)
                details['runtime'] = r.observed
            else:
                checks,details = lifecycle.run()
        finally:
            r.cleanup()
        need(not r.text(['docker','ps','-aq']),'Incomplete trial cleanup')
        checks.append('owned-containers-volumes-networks-removed' if name=='kuma' else 'owned-resources-cleaned')
    proof = {'kind':'homelab-cross-spawn-v1','controller_commit':args.controller_sha,'profile':name,
             'platform':'linux/amd64','scan_time_utc':datetime.now(timezone.utc).isoformat(),
             'lock_sha256':build.LOCK,'images':r.images,'contexts':r.contexts,'policy_input':r.selected,
             'checks':checks,'details':details,'scans':r.scans,'scanner_version':'0.77.0',
             'frozen_databases':r.database,'os_build':r.custom_builds.get(name),
             'perl_build':getattr(r,'package_build',None),'runtime_smoke':True,
             **dict.fromkeys(SCOPE,False)}
    write_private(args.output,proof)
    r.mark('verify-runtime-inventories-and-recovery')
    verify.verify(name,args.controller_sha,proof,r.sboms)
    print(json.dumps({'completed':name,'checks':len(checks)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=build.PROFILES,required=True)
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
