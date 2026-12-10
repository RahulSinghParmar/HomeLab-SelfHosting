"""Hosted-only synthetic stateful image upgrade and independent old-version recovery."""
from __future__ import annotations
import argparse
import copy
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
import traceback
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from homelab import glance, releases, security_upgrades, vaultwarden as current_vaultwarden, kuma as current_kuma
from homelab.config import load_json, need
from homelab.io import write_private
from homelab.privatefs import atomic_json, create_private_directory, read_private, safe_path
from homelab.docker_updates import _repository
from tools.operator_walkthrough_trial import extract_source


def handoff(original, replacements):
    """Produce a separate test Compose; never edit an old plan or backup manifest."""
    need(set(replacements)<=set(original['services']) and bool(replacements),'Unknown upgrade service')
    result=copy.deepcopy(original)
    for role,image in replacements.items():
        need(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9./:_-]*@sha256:[a-f0-9]{64}',image) is not None
             and _repository(image)==_repository(original['services'][role]['image']),
             'Upgrade must use immutable images from the existing publisher')
        result['services'][role]['image']=image
    return result


def static_container(row):
    """Runtime permissions, ports, resources, storage and networks cannot drift."""
    host=copy.deepcopy(row['HostConfig'])
    # Compose may reorder equivalent volume bindings while recreating a service.
    if host.get('Binds'):host['Binds']=sorted(host['Binds'])
    if host.get('Mounts'):host['Mounts']=sorted(host['Mounts'],key=lambda m:m['Target'])
    return {'host':host,
            'mounts':sorted(({key:mount.get(key) for key in ('Type','Name','Source','Destination','RW')}
                            for mount in row['Mounts']),key=lambda m:m['Destination']),
            'networks':sorted(row['NetworkSettings']['Networks'])}


def compose_literal(value):
    """Compose turns $$ into a literal dollar before setting Cmd/Entrypoint."""
    return [item.replace('$$','$') for item in value] if isinstance(value,list) else value.replace('$$','$')


def load_baseline(source,name):
    alias='security_baseline_homelab'
    specification=importlib.util.spec_from_file_location(alias,source/'homelab/__init__.py',
                                                        submodule_search_locations=[str(source/'homelab')])
    package=importlib.util.module_from_spec(specification)
    sys.modules[alias]=package
    specification.loader.exec_module(package)
    module=importlib.import_module(alias+'.'+name)
    need(module.ROOT==source,'Baseline modules must use the verified historical source')
    return module


class Trial:
    def __init__(self,args):
        self.args=args;self.work=safe_path(args.work_root);self.module=None
        self.runtime=glance.local_runtime();self.plans=[];self.original=None
        self.candidate=None;self.references=None;self.candidate_active=False
        self.stage='initialize';self.completed=[]
        self.diagnostics=[]
        self.controllers={}

    def mark(self,value):
        self.stage=value
        print(json.dumps({'module':self.args.module,'stage':value}),flush=True)

    def docker(self,arguments,timeout=120,input_text=None):
        need(glance.local_runtime()==self.runtime,'Docker context/engine changed during test')
        return glance.docker(arguments,context=self.runtime['context'],timeout=timeout,input_text=input_text)

    def snapshot(self):
        ids=self.docker(['ps','-aq']).split()
        if not ids:return []
        template='{"id":{{json .Id}},"image":{{json .Image}},"started":{{json .State.StartedAt}},"status":{{json .State.Status}}}'
        return sorted((json.loads(row) for row in self.docker(['inspect','--format',template,*ids]).splitlines()),key=lambda r:r['id'])

    def free_port(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));return sock.getsockname()[1]

    def action(self,plan,action):
        module=self.controllers.get(plan['plan_id'],self.module)
        if action=='up' and (Path(plan['root'])/'state.json').exists():
            # A just-stopped TCP publication can remain in TIME_WAIT. Keep the strict
            # port check and wait for release rather than relaxing exclusivity.
            deadline=time.monotonic()+75
            while True:
                try:glance.port_free(plan['port']);break
                except ValueError:
                    if time.monotonic()>=deadline:raise
                    time.sleep(2)
        return module.operate(plan,action,confirmation=plan['plan_id'])

    def wait(self,plan):
        if self.args.module=='kuma':
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                try:
                    with opener.open('http://127.0.0.1:'+str(plan['port']),timeout=5) as response:
                        if response.status==200:return
                except OSError:pass
                time.sleep(2)
            raise RuntimeError('Synthetic Kuma readiness deadline')
        elif self.args.module=='vaultwarden':self.module.wait_health(plan)
        else:self.module.wait_health(plan,tuple(self.original['services']))

    def kuma_evidence(self,plan):
        rows=self.rows(plan)
        payload={**read_private(Path(plan['root'])/'credentials.json'),'action':'inspect-monitors'}
        value=json.loads(self.docker(['exec','-i',rows['kuma']['Id'],'node','-e',
                                     (self.module.MODULE/'seed.cjs').read_text(encoding='utf-8')],
                                    input_text=json.dumps(payload)))
        need(value['monitor_count']==2 and value['selected_public_monitor_count']==1
             and all(row['heartbeat_count']>0 and row['latest_status']==1 for row in value['monitors']),
             'Actual monitor/status-page/heartbeat evidence failed')
        return value

    def evidence(self,plan,label):
        if self.args.module=='kuma':return self.kuma_evidence(plan)
        if self.args.module=='vaultwarden':
            expected=(self.controllers.get(plan['plan_id'],self.module).verify_backup(Path(plan['recovery']['path']))['browser']
                      if plan.get('recovery') else read_private(Path(plan['root'])/'browser-fixture.json'))
            value=current_vaultwarden.browser_validate(plan,'verify',expected,label)
            return {key:value[key] for key in ('item_id','title_sha256','body_sha256','attachment')}
        if self.args.module=='paperless':return self.module.content_inventory(plan)
        auth=self.module._php_payload(plan,create_user=False)
        return self.module.fixture_inventory(plan,auth['token'])

    def version(self,plan):
        rows=self.rows(plan)
        role='kuma' if self.args.module=='kuma' else 'paperless' if self.args.module=='paperless' else 'app'
        command={'kuma':['node','-p',"require('./package.json').version"],
                 'vaultwarden':['/vaultwarden','--version'],
                 'paperless':['python3','-c','from paperless.version import __full_version_str__; print(__full_version_str__)'],
                 'firefly':['php','-r','require "vendor/autoload.php"; $app=require "bootstrap/app.php"; '
                            '$kernel=$app->make(Illuminate\\Contracts\\Console\\Kernel::class); '
                            '$kernel->bootstrap(); echo config("firefly.version");']}[self.args.module]
        output=self.docker(['exec',rows[role]['Id'],*command],timeout=180)
        versions=(re.findall(r'(?im)^vaultwarden\s+v?(\d+\.\d+\.\d+)',output)
                  if self.args.module=='vaultwarden' else re.findall(r'(?<![\d.])\d+\.\d+\.\d+(?![\d.])',output))
        need(len(versions)==1,'Application must report one actual binary version')
        return versions[0]

    def rows(self,plan):
        original=read_private(Path(plan['root'])/'compose.json')
        ids=self.docker(['ps','-aq','--filter','label=com.docker.compose.project='+self.module.project(plan)]).split()
        rows=json.loads(self.docker(['inspect',*ids])) if ids else []
        result={}
        for row in rows:
            labels=row['Config']['Labels'];role=labels.get('com.docker.compose.service')
            need(role not in result and role in original['services'],'Unexpected test container')
            need(all(labels.get(k)==v for k,v in original['services'][role]['labels'].items()),
                 'Test container ownership drift')
            result[role]=row
        need(set(result)==set(original['services']),'Incomplete upgrade test project')
        return result

    def candidate_owned(self):
        """Explicit temporary handoff guard, independent of historical lifecycle contracts."""
        rows=self.rows(self.source_plan)
        ids={row['Id'] for row in rows.values()}
        for role,row in rows.items():
            image=self.candidate['services'][role]['image']
            expected=json.loads(self.docker(['image','inspect',image]))[0]
            need(row['Config']['Image']==image and row['Image']==expected['Id'],'Candidate image drift')
            actual=static_container(row);reference=self.references[role]
            if actual!=reference:
                differences=[field for field in actual['host'] if actual['host'][field]!=reference['host'].get(field)]
                self.diagnostics.append({'role':role,'host_fields':differences,
                    'mounts_differ':actual['mounts']!=reference['mounts'],
                    'networks_differ':actual['networks']!=reference['networks']})
            need(actual==reference,'Candidate permissions/storage/resources drift')
            spec=self.candidate['services'][role]
            need(all(key+'='+str(value) in row['Config']['Env'] for key,value in spec.get('environment',{}).items()),
                 'Candidate explicit environment drift')
            need(row['Config']['User']==spec.get('user',expected['Config'].get('User','')),'Candidate user drift')
            for name in ('command','entrypoint'):
                if name in spec:
                    need(row['Config']['Cmd' if name=='command' else 'Entrypoint']==compose_literal(spec[name]),'Candidate command drift')
            for mount in row['Mounts']:
                if mount['Type']=='volume':
                    attached=set(self.docker(['ps','-aq','--no-trunc','--filter','volume='+mount['Name']]).split())
                    need(attached<=ids,'Foreign candidate volume attachment')
        networks={name for row in rows.values() for name in row['NetworkSettings']['Networks']}
        for name in networks:
            network=json.loads(self.docker(['network','inspect',name]))[0]
            need(all(network['Labels'].get(k)==v for k,v in self.original['networks'][name.rsplit('_',1)[-1]]['labels'].items()),
                 'Candidate network ownership drift')
            need(set(network.get('Containers') or {})<=ids,'Foreign candidate network attachment')
        return rows

    def candidate_command(self,*arguments):
        self.candidate_owned()
        return self.docker(['compose','--project-name',self.module.project(self.source_plan),
                            '--project-directory',self.source_plan['root'],'-f',str(self.work/'candidate.json'),
                            *arguments],timeout=600)

    def remove_candidate(self):
        rows=self.candidate_owned()
        for row in rows.values():
            if row['State']['Running']:self.docker(['stop','--time','30',row['Id']])
        self.candidate_owned()
        for row in rows.values():self.docker(['rm',row['Id']])
        names={name for row in rows.values() for name in row['NetworkSettings']['Networks']}
        for name in names:
            row=json.loads(self.docker(['network','inspect',name]))[0]
            need(not row.get('Containers'),'Foreign network attachment before removal')
            self.docker(['network','rm',row['Id']])
        self.candidate_active=False

    def run(self):
        need(sys.platform=='linux' and os.environ.get('GITHUB_ACTIONS')=='true'
             and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','Disposable hosted Linux required')
        need(releases.git(ROOT,'rev-parse','HEAD').decode().strip()==self.args.controller_sha,'Executing source mismatch')
        need(not self.work.exists() and self.work.parent.is_dir(),'Use an absent private work root')
        create_private_directory(self.work)
        policy=load_json(ROOT/'modules/releases/security-upgrades.json')
        selected=policy['modules'][self.args.module]
        before=self.snapshot()
        self.mark('verified-historical-source')
        source,manifest=extract_source(self.args.baseline_zip,self.work/'baseline',policy['baseline']['sha256'])
        need(manifest['version']==policy['baseline']['version'],'Historical source version mismatch')
        self.module=load_baseline(source,self.args.module)
        self.source_plan=self.module.make_plan(self.work/'source',self.free_port(),self.runtime)
        self.plans.append(self.source_plan)
        self.controllers[self.source_plan['plan_id']]=self.module
        old_images=[self.source_plan['image']] if self.args.module=='kuma' else list(self.source_plan['images'].values())
        if self.args.module=='vaultwarden':old_images.append(self.module.browser_specification()['image'])
        for image in sorted(set(old_images+list(selected['services'].values()))):
            self.docker(['pull','--platform','linux/amd64',image],timeout=600)
        self.mark('baseline-real-nonempty-content')
        self.action(self.source_plan,'up')
        self.original=read_private(Path(self.source_plan['root'])/'compose.json')
        self.wait(self.source_plan)
        observed_versions={'before':self.version(self.source_plan)}
        if self.args.module=='kuma':
            self.action(self.source_plan,'seed');time.sleep(23)
            self.action(self.source_plan,'fixture-down');time.sleep(25)
            self.action(self.source_plan,'fixture-up');time.sleep(25)
        else:self.module.exercise(self.source_plan,self.source_plan['plan_id'])
        expected=self.evidence(self.source_plan,'baseline')
        if self.args.module=='kuma':
            need({0,1}<=set(next(row for row in expected['monitors'] if row['name']=='Blueprint fixture')['observed_states']),
                 'Real down/recovery history required')
        self.completed.append('baseline-nonempty-content')
        self.mark('application-consistent-pre-upgrade-backup')
        if self.args.module=='kuma':self.action(self.source_plan,'stop')
        backup=self.work/'pre-upgrade-backup'
        self.module.backup(self.source_plan,backup,self.source_plan['plan_id'])
        backup_manifest=self.module.verify_backup(backup)
        backup_hash=hashlib.sha256((backup/'manifest.json').read_bytes()).hexdigest()
        if self.args.module!='kuma':self.action(self.source_plan,'stop')
        self.completed.append('application-consistent-pre-upgrade-backup')
        self.original=read_private(Path(self.source_plan['root'])/'compose.json')
        self.references={role:static_container(row) for role,row in self.module.inventory(
            self.source_plan,read_private(Path(self.source_plan['root'])/'state.json')['owner'])['containers'].items()}
        self.candidate=handoff(self.original,selected['services'])
        atomic_json(self.work/'candidate.json',self.candidate)
        self.mark('explicit-disposable-image-handoff')
        # Historical plan, compose and manifest are not changed or relabelled as current.
        self.module.inventory(self.source_plan,read_private(Path(self.source_plan['root'])/'state.json')['owner'])
        self.docker(['compose','--project-name',self.module.project(self.source_plan),
                     '--project-directory',self.source_plan['root'],'-f',str(self.work/'candidate.json'),
                     'up','-d','--pull','never','--no-build'],timeout=600)
        self.candidate_active=True
        self.candidate_owned();self.wait(self.source_plan)
        observed_versions['after']=self.version(self.source_plan)
        need(observed_versions['after']==selected['version'].split('-')[0]
             and observed_versions['before']!=observed_versions['after'],'Actual upgraded binary version mismatch')
        self.completed.append('different-application-binary-version')
        upgraded=self.evidence(self.source_plan,'upgraded')
        self.compare(expected,upgraded)
        self.completed.append('upgraded-content-preserved')
        self.mark('upgraded-restart-persistence')
        self.candidate_command('restart');self.wait(self.source_plan)
        self.compare(expected,self.evidence(self.source_plan,'upgraded-restart'))
        self.completed.append('upgraded-restart-persistence')
        self.mark('controlled-outage-and-independent-old-version-restore')
        self.candidate_command('stop','--timeout','30')
        need(not any(row['State']['Running'] for row in self.candidate_owned().values()),'Controlled outage failed')
        self.completed.append('controlled-candidate-outage')
        self.remove_candidate()
        need(hashlib.sha256((backup/'manifest.json').read_bytes()).hexdigest()==backup_hash
             and self.module.verify_backup(backup)==backup_manifest,'Historical backup changed during upgrade')
        recovery_module={'kuma':current_kuma,'vaultwarden':current_vaultwarden}.get(self.args.module,self.module)
        recovered=recovery_module.make_plan(self.work/'old-version-recovery',self.free_port(),self.runtime,backup)
        self.plans.append(recovered)
        self.controllers[recovered['plan_id']]=recovery_module
        self.action(recovered,'up');self.wait(recovered)
        # Recovery is a different, fully validated historical module project.
        self.module.inventory(recovered,read_private(Path(recovered['root'])/'state.json')['owner'])
        observed_versions['recovered']=self.version(recovered)
        need(observed_versions['recovered']==observed_versions['before'],'Recovery did not run the old binary')
        self.compare(expected,self.evidence(recovered,'old-version-recovery'))
        self.action(recovered,'stop');self.action(recovered,'up');self.wait(recovered)
        self.compare(expected,self.evidence(recovered,'old-version-recovery-restart'))
        self.completed.extend(['fresh-root-old-version-content-recovery','recovered-restart-persistence'])
        self.action(recovered,'stop');self.action(recovered,'remove')
        self.verify_current_defaults(selected)
        need(self.snapshot()==before,'Unrelated container state changed')
        self.completed.append('unrelated-containers-unchanged')
        return {'kind':'homelab-stateful-security-upgrade','contract':policy['contract'],
                'controller_commit':self.args.controller_sha,'module':self.args.module,'status':'passed',
                'platform':'linux/amd64','candidate_version':selected['version'],
                'observed_application_versions':observed_versions,
                'before_images':{role:spec['image'] for role,spec in self.original['services'].items()},
                'after_images':{role:spec['image'] for role,spec in self.candidate['services'].items()},
                'baseline_source_sha256':policy['baseline']['sha256'],'backup_manifest_sha256':backup_hash,
                'checks':self.completed,'production_services_changed':False,'credentials_published':False,
                'database_migration_interruption_tested':False,'old_binary_on_migrated_data':False,
                'universal_compatibility_claimed':False,'stable_production_approval':False}

    def verify_current_defaults(self,selected):
        """Also test new installation and same-version backup/restore under current guards."""
        current=importlib.import_module('homelab.'+self.args.module)
        self.mark('current-default-fresh-install-and-content')
        source=current.make_plan(self.work/'current-default',self.free_port(),self.runtime)
        images=({'kuma':source['image'],'fixture':source['image']} if self.args.module=='kuma' else source['images'])
        need(images==selected['services'],'Promoted defaults must match the tested candidate')
        self.plans.append(source);self.controllers[source['plan_id']]=current
        self.action(source,'up');self.wait(source)
        need(self.version(source)==selected['version'].split('-')[0],'Fresh default binary mismatch')
        if self.args.module=='kuma':
            self.action(source,'seed');time.sleep(23)
        else:current.exercise(source,source['plan_id'])
        expected=self.evidence(source,'current-source')
        self.completed.append('current-default-fresh-install')
        self.mark('current-default-consistent-backup')
        if self.args.module=='kuma':self.action(source,'stop')
        backup=self.work/'current-default-backup'
        current.backup(source,backup,source['plan_id']);current.verify_backup(backup)
        if self.args.module!='kuma':self.action(source,'stop')
        self.completed.append('current-default-consistent-backup')
        self.mark('current-default-independent-recovery')
        restored=current.make_plan(self.work/'current-default-recovery',self.free_port(),self.runtime,backup)
        self.plans.append(restored);self.controllers[restored['plan_id']]=current
        self.action(restored,'up');self.wait(restored)
        self.compare(expected,self.evidence(restored,'current-recovery'))
        self.completed.append('current-default-content-recovery')
        self.action(restored,'stop');self.action(restored,'up');self.wait(restored)
        self.compare(expected,self.evidence(restored,'current-recovery-restart'))
        self.completed.append('current-default-restart-persistence')
        for plan in (restored,source):
            self.action(plan,'stop');self.action(plan,'remove')

    def install_probe(self):
        """Short UI diagnostic only; it cannot satisfy the upgrade/recovery contract."""
        need(self.args.module in ('vaultwarden','firefly') and sys.platform=='linux'
             and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted',
             'Fresh installation probe requires disposable hosted Vaultwarden or Firefly')
        need(releases.git(ROOT,'rev-parse','HEAD').decode().strip()==self.args.controller_sha,'Probe source mismatch')
        need(not self.work.exists() and self.work.parent.is_dir(),'Use an absent private probe root')
        create_private_directory(self.work);before=self.snapshot();self.module=importlib.import_module('homelab.'+self.args.module)
        self.mark('diagnostic-fresh-install')
        plan=self.module.make_plan(self.work/'fresh-ui',self.free_port(),self.runtime)
        self.plans.append(plan);self.controllers[plan['plan_id']]=self.module
        images=list(plan['images'].values())
        if self.args.module=='vaultwarden':images.append(self.module.browser_specification()['image'])
        for image in images:
            self.docker(['pull','--platform','linux/amd64',image],timeout=600)
        self.action(plan,'up');self.original=read_private(Path(plan['root'])/'compose.json')
        self.mark('diagnostic-fresh-content-and-attachment')
        self.module.exercise(plan,plan['plan_id'])
        self.action(plan,'stop');self.action(plan,'remove')
        need(self.snapshot()==before,'Unrelated containers changed during probe')
        return {'kind':'homelab-application-install-probe','controller_commit':self.args.controller_sha,
                'module':self.args.module,'status':'passed','checks':['fresh-note-and-attachment','owned-cleanup'],
                'upgrade_recovery_acceptance':False,'production_services_changed':False,'stable_production_approval':False}

    def compare(self,expected,actual):
        if self.args.module=='kuma':
            need(expected['monitor_count']==actual['monitor_count'] and actual['selected_public_monitor_count']==1,
                 'Kuma selected status-page content changed')
            for old,new in zip(expected['monitors'],actual['monitors']):
                need((old['id'],old['name'])==(new['id'],new['name']) and new['latest_status']==1
                     and new['heartbeat_count']>=old['heartbeat_count']
                     and set(old['observed_states'])<=set(new['observed_states']),'Kuma history changed')
        else:need(expected==actual,'Actual synthetic content changed across image upgrade/recovery')

    def cleanup_failure(self):
        # Preserve failed fixture data. Stop only resources which still pass ownership guards.
        try:
            if self.candidate_active:self.candidate_command('stop','--timeout','30')
            elif self.module:
                for plan in reversed(self.plans):
                    if (Path(plan['root'])/'state.json').exists():self.action(plan,'stop')
        except Exception:pass

    def failure_diagnostics(self):
        for plan in self.plans:
            try:
                for role,row in self.rows(plan).items():
                    logs=self.docker(['logs','--tail','100',row['Id']])
                    codes=('EACCES','ENOENT','EROFS','SQLITE_CANTOPEN','SQLITE_READONLY','SQLITE_ERROR',
                           'SQLITE_CORRUPT','permission denied','database is locked','migration failed',
                           'Cannot find module','unsupported','FATAL')
                    self.diagnostics.append({'role':role,'recovery':plan.get('recovery') is not None,
                        'status':row['State']['Status'],'exit_code':row['State']['ExitCode'],
                        'oom_killed':row['State']['OOMKilled'],'log_codes':[code for code in codes if code in logs]})
            except Exception:pass


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--module',choices=('kuma','vaultwarden','firefly','paperless'),required=True)
    parser.add_argument('--controller-sha',required=True)
    parser.add_argument('--baseline-zip',type=Path,required=True)
    parser.add_argument('--work-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--install-probe',action='store_true')
    args=parser.parse_args();trial=Trial(args)
    try:proof=trial.install_probe() if args.install_probe else trial.run()
    except Exception as error:
        trial.failure_diagnostics()
        trial.cleanup_failure()
        # Identify only fixed, non-sensitive browser actions/selectors; never echo an exception body.
        selectors=('#email','#masterPassword','#notes','#file','Continue','Log in','Attachments',
                   'Download','Edit item','newItemDropdown','attachment bytes mismatch')
        hints=[value for value in selectors if value in str(error)]
        browser_stages=re.findall(r'"stage"\s*:\s*"([a-z-]{1,50})"',str(error))
        firefly_stages=re.findall(r'Firefly synthetic authentication failed at ([a-z-]+) \(([A-Za-z\\]+)\)',str(error))
        browser_details=[]
        for line in str(error).splitlines():
            try:
                value=json.loads(line[line.index('{'):])
                if value.get('kind')=='vaultwarden-browser-error-v1':
                    details=value.get('details',{})
                    if set(details)<= {'visible_actions','toggles'}:browser_details.append(details)
            except (ValueError,TypeError,AttributeError):pass
        proof={'kind':'homelab-stateful-security-upgrade','contract':'stateful-security-upgrade-v1',
               'controller_commit':args.controller_sha,'module':args.module,'status':'failed',
               'stage':trial.stage,'error_class':type(error).__name__,'checks':trial.completed,
               'diagnostics':trial.diagnostics,'browser_action_hints':hints,'browser_stages':browser_stages,
               'firefly_stages':firefly_stages,
               'browser_details':browser_details,
               'locations':[{'file':Path(frame.filename).name,'function':frame.name,'line':frame.lineno}
                            for frame in traceback.extract_tb(error.__traceback__)[-5:]],
               'production_services_changed':False,'stable_production_approval':False}
        write_private(args.output,proof)
        print(json.dumps(proof),file=sys.stderr)
        raise SystemExit(2)
    if not args.install_probe:security_upgrades.verify(proof,args.controller_sha)
    write_private(args.output,proof)
    print(json.dumps({'module':args.module,'status':proof['status'],'checks':len(proof['checks'])}))
