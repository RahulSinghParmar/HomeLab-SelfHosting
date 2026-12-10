"""Opt-in synthetic application installation, upgrade and fresh-root recovery rehearsal."""
from __future__ import annotations
import argparse
import ast
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import threading
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from homelab import affine, glance, operator_walkthrough as contract, releases
from homelab.config import ConfigError, load_json, need
from homelab.io import write_private
from homelab.privatefs import atomic_json, create_private_directory, safe_path, verify_private
from homelab.sandbox import digest
from homelab import docker_updates as updates

STAGE = 'initialize'


def mark(value):
    global STAGE
    STAGE=value
    print(json.dumps({'stage':value}),flush=True)


def extract_source(archive_path, destination, expected_sha=None):
    safe_path(destination)
    need(not destination.exists(), 'Source extraction refuses an existing directory')
    if expected_sha:
        need(hashlib.sha256(archive_path.read_bytes()).hexdigest()==expected_sha,'Source ZIP checksum mismatch')
    with zipfile.ZipFile(archive_path) as archive:
        entries=archive.infolist()
        names=[item.filename for item in entries]
        need(len(names)==len(set(names)) and len(names)<1000 and sum(item.file_size for item in entries)<50_000_000,
             'Invalid source ZIP member set')
        for item in entries:
            parts=Path(item.filename).parts
            need(not item.is_dir() and not Path(item.filename).is_absolute() and '..' not in parts
                 and '\\' not in item.filename and item.file_size<10_000_000
                 and stat.S_IFMT(item.external_attr>>16) in (0,stat.S_IFREG),'Unsafe source ZIP member')
            releases.portable_name(item.filename)
        manifests=[name for name in names if name.endswith('/RELEASE-MANIFEST.json')]
        need(len(manifests)==1,'One release manifest required')
        prefix=manifests[0].split('/')[0]+'/'
        manifest=json.loads(archive.read(manifests[0]))
        need(set(names)=={prefix+name for name in manifest['files']}|{manifests[0]},'Source member coverage mismatch')
        for name,expected in manifest['files'].items():
            need(hashlib.sha256(archive.read(prefix+name)).hexdigest()==expected,'Source member checksum mismatch')
        create_private_directory(destination)
        archive.extractall(destination)
    return destination/prefix.rstrip('/'),manifest


class Trial:
    def __init__(self,args):
        self.args=args; self.work=safe_path(args.work_root); self.spec=contract.policy()
        self.runtime=glance.local_runtime(); self.owner=uuid.uuid4().hex
        self.checks={name:False for name in contract.CHECKS}; self.module_plans=[]; self.managed=[]
        self.sequence=0

    def docker(self,arguments,timeout=120):
        need(glance.local_runtime()==self.runtime,'Local Docker engine changed during rehearsal')
        return glance.docker(arguments,context=self.runtime['context'],timeout=timeout)

    def snapshot(self):
        ids=self.docker(['ps','-aq']).split()
        if not ids: return []
        template='{"id":{{json .Id}},"image":{{json .Image}},"started":{{json .State.StartedAt}},"status":{{json .State.Status}}}'
        return sorted((json.loads(row) for row in self.docker(['inspect','--format',template,*ids]).splitlines()),key=lambda row:row['id'])

    def cli(self,*arguments,source=None,expected=0,json_result=True):
        need(glance.local_runtime()==self.runtime,'Local Docker engine changed before CLI command')
        self.sequence+=1
        environment={key:value for key,value in os.environ.items() if not key.startswith('COMPOSE_')}
        environment['DOCKER_CONTEXT']=self.runtime['context']; environment['COMPOSE_DISABLE_ENV_FILE']='true'
        result=subprocess.run([sys.executable,'-I','-B',str((source or self.source)/'homelab_cli.py'),*map(str,arguments)],
                              cwd=source or self.source,env=environment,capture_output=True,timeout=1200)
        (self.work/f'{self.sequence:02d}-cli.log').write_bytes((result.stdout+result.stderr)[:2_000_000])
        need(result.returncode==expected,'Documented CLI result did not match; inspect private rehearsal log')
        return json.loads(result.stdout) if json_result and expected==0 else result.stdout

    def module(self,label,port,restore=None):
        path=self.work/(label+'-plan.json')
        arguments=['glance','plan','--root',self.work/label,'--port',port,'--output',path]
        if restore: arguments+=['--restore-config',restore]
        self.cli(*arguments)
        plan=load_json(path)
        self.module_plans.append((plan,path))
        return plan,path

    def action(self,plan,path,action):
        args=['glance',action,'--plan',path]
        if action!='status': args+=['--confirm',plan['plan_id']]
        return self.cli(*args)

    def wait_http(self,port):
        import urllib.request
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        deadline=time.monotonic()+60
        while time.monotonic()<deadline:
            try:
                with opener.open(f'http://127.0.0.1:{port}/home',timeout=5) as response:
                    if response.status==200: return
            except OSError: pass
            time.sleep(1)
        raise ConfigError('Synthetic loopback application did not become ready')

    def browser(self,network,screenshot=None):
        labels=['--label','org.homelab.walkthrough='+self.owner,'--label','org.homelab.module=operator-browser']
        arguments=['create','--init','--read-only','--network',network,'--memory','512m','--cpus','1',
                   '--pids-limit','256','--cap-drop','ALL','--security-opt','no-new-privileges:true',
                   '--shm-size','512m','--tmpfs','/tmp:rw,nosuid,size=256m,uid=1001,gid=1001,mode=0700',
                   '--tmpfs','/home/pwuser:rw,nosuid,size=64m,uid=1001,gid=1001,mode=0700',
                   '--mount','type=volume,destination=/evidence','--mount',
                   f'type=bind,src={self.source / "tools/operator_browser.mjs"},dst=/validation/operator_browser.mjs,readonly',
                   *labels,'--entrypoint','node',self.browser_image,'/validation/operator_browser.mjs']
        cid=self.docker(arguments)
        need(re.fullmatch('[a-f0-9]{64}',cid),'Owned browser identity missing')
        try:
            row=json.loads(self.docker(['inspect',cid]))[0]
            need(row['Config']['Labels'].get('org.homelab.walkthrough')==self.owner
                 and row['Config']['Image']==self.browser_image,'Owned browser labels changed')
            output=self.docker(['start','--attach',cid],180)
            result=json.loads(output)
            need(result=={'kind':'homelab-glance-rendered-proof','home':True,'operations':True,
                          'monitor_ok':True,'expected_error':True,'reload':True},'Rendered walkthrough failed')
            if screenshot:
                affine.copy_browser_evidence({'runtime':self.runtime},cid,'/evidence/screenshot.png',self.shots/screenshot)
        finally:
            # Only this freshly created labelled browser and its anonymous evidence volume.
            row=json.loads(self.docker(['inspect',cid]))[0]
            need(row['Config']['Labels'].get('org.homelab.walkthrough')==self.owner,'Browser cleanup ownership changed')
            logs=subprocess.run(['docker','--context',self.runtime['context'],'logs',cid],capture_output=True,timeout=15)
            (self.work/(STAGE+'-browser.log')).write_bytes((logs.stdout+logs.stderr)[-64_000:])
            if row['State']['Running']: self.docker(['stop','--time','5',cid])
            self.docker(['rm','--volumes',cid])

    def managed_spec(self,root,name,port,image,config):
        root.mkdir(mode=0o700)
        user=f'{os.getuid()}:{os.getgid()}' if os.name!='nt' else '0:0'
        text=f'''name: {name}
services:
  dashboard:
    image: {image}
    user: {json.dumps(user)}
    read_only: true
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    mem_limit: 128m
    cpus: 0.5
    pids_limit: 100
    restart: "no"
    labels:
      org.homelab.walkthrough: {self.owner}
    ports:
      - "127.0.0.1:{port}:8080"
    volumes:
      - type: bind
        source: {json.dumps(str(config))}
        target: /app/config
        read_only: true
        bind:
          create_host_path: false
    logging:
      driver: json-file
      options: {{max-size: "2m", max-file: "2"}}
networks:
  default:
    labels:
      org.homelab.walkthrough: {self.owner}
'''
        compose=root/'compose.yml'; compose.write_text(text,encoding='utf-8',newline='\n')
        fixture={'name':name,'root':root,'compose':compose,'port':port,'config':config}
        self.managed.append(fixture)
        return fixture

    def owned(self,fixture):
        ids=self.docker(['ps','-aq','--filter','label=com.docker.compose.project='+fixture['name']]).split()
        need(len(ids)==1,'Exactly one owned update-fixture container required')
        row=json.loads(self.docker(['inspect',ids[0]]))[0]
        host=row['HostConfig']; mounts=row['Mounts']
        need(row['Config']['Labels'].get('org.homelab.walkthrough')==self.owner
             and row['Config']['Labels'].get('com.docker.compose.service')=='dashboard'
             and row['Config']['Image'] in (self.spec['source_image'],self.spec['target_image'])
             and host['ReadonlyRootfs'] and not host['Privileged'] and not host.get('CapAdd')
             and host['CapDrop']==['ALL'] and not host.get('Devices') and not host.get('DeviceRequests')
             and host['PortBindings']=={'8080/tcp':[{'HostIp':'127.0.0.1','HostPort':str(fixture['port'])}]}
             and len(mounts)==1 and mounts[0]['Type']=='bind' and mounts[0]['RW'] is False
             and Path(mounts[0]['Source'])==fixture['config'], 'Owned update-fixture specification changed')
        return row

    def version(self,fixture,expected):
        row=self.owned(fixture)
        output=self.docker(['exec',row['Id'],'/app/glance','--version'])
        need(re.search(r'(?<![\d.])v?'+re.escape(expected)+r'(?![\d.])',output),'Actual application binary version differs')
        return row

    def cleanup_managed(self,fixture):
        row=self.owned(fixture)
        if row['State']['Running']: self.docker(['stop','--time','10',row['Id']])
        self.docker(['rm',row['Id']])
        network=fixture['name']+'_default'
        info=json.loads(self.docker(['network','inspect',network]))[0]
        need(info['Labels'].get('org.homelab.walkthrough')==self.owner and not info.get('Containers'),
             'Owned cleanup network has foreign attachments')
        self.docker(['network','rm',info['Id']])

    def run(self):
        need(self.args.execute,'Explicit --execute required for disposable Docker changes')
        need(not self.work.exists(),'Choose a new absent rehearsal root')
        create_private_directory(self.work)
        self.shots=self.work/'screenshots'; create_private_directory(self.shots)
        before=self.snapshot()
        mark('source-and-private-settings')
        kit=self.work/'source-kit'; packaged=releases.package(kit,self.args.recovery_review)
        self.source,manifest=extract_source(kit/('HomeLab-SelfHosting-'+releases.__version__+'.zip'),self.work/'candidate')
        baseline,old_manifest=extract_source(self.args.baseline_zip,self.work/'baseline',self.spec['baseline_archive_sha256'])
        need(old_manifest['source_commit']==self.spec['baseline_commit'],'Baseline source commit changed')
        settings=self.work/'settings.json'
        platform='windows' if os.name=='nt' else 'linux'
        self.cli('configure','--from',baseline/'examples'/f'{platform}.settings.example.json','--output',settings,source=baseline,json_result=False)
        saved=settings.read_bytes()
        self.cli('validate','--config',settings,json_result=False)
        plan=self.cli('plan','--config',settings,'--json')
        need(plan['execution_allowed'] is False,'General planner unexpectedly enabled execution')
        self.cli('validate','--config',settings,source=baseline,json_result=False)
        need(settings.read_bytes()==saved,'Source upgrade mutated private settings')
        self.checks['toolkit_settings_upgrade_and_return']=True
        mark('pull-reviewed-fixtures')
        for image in (self.spec['source_image'],self.spec['target_image'],affine.browser_specification()['image']):
            self.docker(['pull','--platform','linux/amd64',image],900)
        self.browser_image=affine.build_browser_image({'runtime':self.runtime})
        mark('fresh-module-installation')
        initial,initial_path=self.module('new-user',self.args.base_port)
        self.cli('glance','up','--plan',initial_path,'--confirm','wrong',expected=2)
        need(not Path(initial['root']).exists(),'Bad confirmation created application storage')
        self.checks['confirmation_refused']=True
        self.action(initial,initial_path,'up'); self.wait_http(initial['port'])
        verify_private(Path(initial['root']),directory=True)
        verify_private(Path(initial['root'])/'glance.yml')
        self.checks['private_configuration_verified']=True
        self.browser(glance.project(initial)+'_default','installation.png')
        self.checks['extracted_source_install']=True; self.checks['fresh_browser_and_monitor_checks']=True
        occupied,occupied_path=self.module('occupied',initial['port'])
        self.cli('glance','up','--plan',occupied_path,'--confirm',occupied['plan_id'],expected=2)
        need(not Path(occupied['root']).exists(),'Occupied port created installation storage')
        self.module_plans.remove((occupied,occupied_path)); self.checks['occupied_port_refused']=True
        self.action(initial,initial_path,'stop'); self.action(initial,initial_path,'up'); self.wait_http(initial['port'])
        self.browser(glance.project(initial)+'_default'); self.checks['module_restart_preserves_content']=True
        exported=self.work/'glance-export.json'
        self.cli('glance','export','--plan',initial_path,'--output',exported,json_result=False)
        export=load_json(exported); need(export['sha256']==digest(export['config']),'Export semantic hash mismatch')
        self.checks['export_verified']=True
        altered=dict(export); altered['sha256']='0'*64; write_private(self.work/'bad-export.json',altered)
        self.cli('glance','plan','--root',self.work/'bad-restore','--port',self.args.base_port+1,
                 '--restore-config',self.work/'bad-export.json','--output',self.work/'bad-plan.json',expected=2)
        self.checks['tampered_export_refused']=True
        restored,restored_path=self.module('module-restored',self.args.base_port+1,exported)
        self.action(restored,restored_path,'up'); self.wait_http(restored['port'])
        self.browser(glance.project(restored)+'_default')
        need((Path(initial['root'])/'glance.yml').read_bytes()==(Path(restored['root'])/'glance.yml').read_bytes(),
             'Restored configuration bytes differ')
        self.checks['independent_module_restore']=True
        for module,path in (self.module_plans.copy()):
            self.action(module,path,'stop'); self.action(module,path,'remove')
        self.module_plans.clear()
        mark('managed-application-upgrade')
        config=self.work/'managed-config'; create_private_directory(config)
        atomic_json(config/'glance.yml',export['config'])
        original=self.managed_spec(self.work/'managed','hl-walkthrough-'+self.owner[:16],
                                   self.args.base_port+2,self.spec['source_image'],config)
        self.docker(['compose','-f',str(original['compose']),'up','-d','--pull','never','--no-build'])
        self.wait_http(original['port']); source_row=self.version(original,self.spec['source_version'])
        self.browser(original['name']+'_default')
        policy={'schema_version':1,'state_root':str(self.work/'update-recovery'),'projects':{original['name']:{
            'mode':'manual','services':{'dashboard':{'enabled':True,'backup_required':True,
            'backup_paths':[str(config)],'health_url':f'http://127.0.0.1:{original["port"]}/home','health_timeout_seconds':30}}}}}
        policy_path=self.work/'update-policy.json'; write_private(policy_path,policy)
        audit_path=self.work/'audit.json'
        self.cli('docker-updates','audit','--policy',policy_path,'--project',original['name'],'--output',audit_path)
        update_path=self.work/'upgrade-plan.json'
        upgrade=self.cli('docker-updates','plan','--policy',policy_path,'--audit',audit_path,'--project',original['name'],
                         '--service','dashboard','--target-image',self.spec['target_image'],'--output',update_path)
        self.owned(original)
        journal=self.cli('docker-updates','apply','--plan',update_path,'--confirm',upgrade['plan_id'])
        need(journal['status']=='complete','Selected application upgrade did not complete')
        recovery=Path(journal['recovery']); verify_private(recovery,directory=True)
        copied=recovery/'application-backup'/('00-'+config.name)
        need(updates._path_manifest(copied)==updates._path_manifest(config),'Pre-upgrade backup content differs')
        self.checks['upgrade_backup_verified']=True
        target_row=self.version(original,self.spec['target_version'])
        need(source_row['Image']!=target_row['Image'],'Upgrade did not change actual image bytes')
        self.checks['new_image_and_version_verified']=True
        self.browser(original['name']+'_default','upgrade.png'); self.checks['upgrade_preserves_rendered_content']=True
        mark('controlled-health-failure')
        class Denied(http.server.BaseHTTPRequestHandler):
            def do_GET(self): self.send_response(503); self.end_headers()
            def log_message(self,*args): pass
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Denied)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            policy['projects'][original['name']]['services']['dashboard']['health_url']=f'http://127.0.0.1:{server.server_port}/'
            failure_policy=self.work/'failed-health-policy.json'; write_private(failure_policy,policy)
            failure_audit=self.work/'failed-health-audit.json'
            self.cli('docker-updates','audit','--policy',failure_policy,'--project',original['name'],'--output',failure_audit)
            failure_plan=self.work/'failed-health-plan.json'
            failed=self.cli('docker-updates','plan','--policy',failure_policy,'--audit',failure_audit,
                            '--project',original['name'],'--service','dashboard','--target-image',self.spec['target_image'],
                            '--output',failure_plan)
            self.cli('docker-updates','apply','--plan',failure_plan,'--confirm',failed['plan_id'],expected=2)
        finally: server.shutdown(); server.server_close()
        failures=[load_json(file) for file in (self.work/'update-recovery').glob('*/journal.json')
                  if load_json(file).get('plan_id')==failed['plan_id']]
        need(len(failures)==1 and failures[0]['status']=='manual-recovery-required','Failed update recovery journal missing')
        self.checks['health_failure_is_detected']=True
        failed_row=self.version(original,self.spec['target_version'])
        self.checks['failed_target_not_auto_downgraded']=True
        self.docker(['stop','--time','10',failed_row['Id']])
        mark('fresh-root-old-version-recovery')
        fresh_config=self.work/'recovered-config'
        shutil.copytree(copied,fresh_config)
        need(updates._path_manifest(fresh_config)==updates._path_manifest(copied),'Fresh recovery copy differs from backup')
        recovered=self.managed_spec(self.work/'recovered','hl-recovered-'+self.owner[:16],
                                    self.args.base_port+2,self.spec['source_image'],fresh_config)
        self.docker(['compose','-f',str(recovered['compose']),'up','-d','--pull','never','--no-build'])
        self.wait_http(recovered['port']); recovered_row=self.version(recovered,self.spec['source_version'])
        need(recovered_row['Image']==source_row['Image'] and recovered_row['Id']!=source_row['Id'],
             'Recovered application does not use the old image in a new container')
        self.browser(recovered['name']+'_default','recovery.png')
        self.checks['old_image_recovered_from_backup']=True; self.checks['recovery_uses_fresh_root']=True
        self.docker(['stop','--time','10',recovered_row['Id']]); self.docker(['start',recovered_row['Id']])
        self.wait_http(recovered['port']); self.browser(recovered['name']+'_default')
        self.checks['recovery_restart_preserves_content']=True
        mark('owned-cleanup-and-evidence')
        for fixture in self.managed: self.cleanup_managed(fixture)
        self.managed.clear(); self.checks['owned_cleanup_completed']=True
        need(self.snapshot()==before,'Unrelated container baseline changed; preserve for review')
        self.checks['unrelated_containers_unchanged']=True
        proof={'kind':'homelab-operator-walkthrough-proof','contract':contract.CONTRACT,
               'controller_commit':packaged['source_commit'],'version':releases.__version__,
               'host':'windows-reference-docker-desktop' if os.name=='nt' else 'linux-hosted-amd64',
               'source_archive_sha256':packaged['source_archive_sha256'],'baseline_commit':self.spec['baseline_commit'],
               'checks':self.checks,'images':{name:self.spec[name] for name in ('source_image','source_version','target_image','target_version')},
               'screenshots':{file.name:hashlib.sha256(file.read_bytes()).hexdigest() for file in self.shots.iterdir()},
               **{name:False for name in contract.SCOPES}}
        contract.verify(proof,packaged['source_commit'])
        write_private(self.args.output,proof)
        return proof


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work-root',type=Path,required=True)
    parser.add_argument('--baseline-zip',type=Path,required=True)
    parser.add_argument('--recovery-review',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--base-port',type=int,default=19381)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--local-windows',action='store_true')
    args=parser.parse_args()
    try:
        need((args.local_windows and os.name=='nt') or
             (sys.platform=='linux' and os.environ.get('GITHUB_ACTIONS')=='true'
              and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'), 'Use hosted Linux or explicit reference Windows mode')
        need(1024<=args.base_port<=65532,'Choose three unprivileged loopback ports')
        result=Trial(args).run()
        print(json.dumps({'passed':True,'checks':len(result['checks']),'scope':result['host']}))
    except Exception as error:
        # Only literal contract messages may leave the runner, never arbitrary
        # subprocess output, private paths, environment or application logs.
        messages=set()
        for name in ('tools/operator_walkthrough_trial.py','homelab/io.py','homelab/privatefs.py',
                     'homelab/glance.py','homelab/operator_walkthrough.py'):
            for node in ast.walk(ast.parse((ROOT/name).read_text(encoding='utf-8'))):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Name):
                    index=1 if node.func.id=='need' else 0 if node.func.id=='ConfigError' else None
                    if index is not None and len(node.args)>index and isinstance(node.args[index],ast.Constant):
                        value=node.args[index].value
                        if isinstance(value,str): messages.add(value)
        result={'passed':False,'stage':STAGE,'error_class':type(error).__name__}
        if isinstance(error,ConfigError) and str(error) in messages: result['contract_error']=str(error)
        print(json.dumps(result),file=sys.stderr)
        raise SystemExit(2)
