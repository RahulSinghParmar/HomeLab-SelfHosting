"""Exercise the immutable release via its public commands, with disposable storage only."""
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import data_checks
import utilities

APPS = {'glance':'glance', 'uptime-kuma':'kuma', 'beszel':'beszel', 'stirling-pdf':'stirling',
        'paperless-ngx':'paperless', 'affine':'affine', 'nextcloud':'nextcloud', 'firefly-iii':'firefly',
        'vaultwarden':'vaultwarden', 'karakeep':'karakeep', 'immich':'immich'}
base = Path(os.environ['RUNNER_TEMP'])
src = base/'Published Kit/HomeLab-SelfHosting-1.0.0'
python = [sys.executable, '-I', '-B', 'homelab_cli.py']
name = sys.argv[1]
app = APPS[name]
root = base/'Fresh Test'
path = root/(name+'.json')
stages = []

def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)

def mark(label):
    stages.append(label)
    print('OK',name,label,flush=True)

def proc(args, label, reply='', timeout=1000):
    if os.name=='nt' and label in ('exercise','install','seed','up','stop','remove'):
        args = python[:-1] + [str(Path(__file__).with_name('trace_cli.py'))] + args[4:]
    result=subprocess.run(args, cwd=src, text=True, encoding='utf-8',errors='replace',
                          input=reply,capture_output=True,timeout=timeout)
    if result.returncode:
        for s in result.stderr.splitlines():
            if s.startswith('TRACE '):
                print(s,flush=True)
        reason=next((s for s in result.stderr.splitlines() if s.startswith('ERROR: ')), '')
        # Only CLI diagnostics and stage names may appear in logs.
        if not re.fullmatch(r'ERROR: [A-Za-z0-9 ;.,()_/-]{1,180}',reason):
            reason='exit '+str(result.returncode)
        step=[s.split(' ')[0] for s in result.stdout.splitlines() if s.startswith(('Starting ', 'Fetching '))]
        raise RuntimeError(label+' '+str(step[-1:])+' '+reason)
    return result.stdout

def cmd(verb,*extra):
    args=python+[app,verb,'--plan',str(path)]
    if verb not in ('status','inspect-monitors','inspect-metrics'):
        args+=['--confirm', plan['plan_id']]
    return json.loads(proc(args+list(extra),verb,timeout=1450))

def get(url):
    c=http.client.HTTPConnection('127.0.0.1',plan['port'],timeout=8)
    try:
        c.request('GET',url)
        r=c.getresponse()
        body = r.read(2500000)
        print('HTTP',url,r.status,'html',b'<html' in body.lower(),'bytes',len(body),flush=True)
        return r.status,body
    except OSError as exc:
        print('HTTP',url,type(exc).__name__,getattr(exc,'errno',None),flush=True)
        raise
    except http.client.HTTPException as exc:
        print('HTTP',url,type(exc).__name__,flush=True)
        raise OSError('temporary HTTP response')
    finally:
        c.close()

def windows_client():
    if os.environ.get('TRIAL_WSL')!='1':
        return
    endpoint=data_checks.CASES[name][2] if name in data_checks.CASES else {
        'glance':'/home','uptime-kuma':'/dashboard','beszel':'/api/beszel/first-run',
        'stirling-pdf':'/api/v1/info/status'}[name]
    deadline=time.monotonic()+70
    while True:
        p=subprocess.run(['/mnt/c/Windows/System32/curl.exe','-sS','--max-time','8',
                          '--noproxy','*','-o','NUL','-w','%{http_code}',
                          'http://127.0.0.1:'+str(plan['port'])+endpoint],capture_output=True,timeout=15)
        if p.returncode==0 and re.fullmatch(rb'(?:2[0-9][0-9]|30[12378])',p.stdout):
            mark('windows-client-'+p.stdout.decode())
            return
        check(time.monotonic()<deadline,'windows-loopback-unavailable')
        time.sleep(3)

def test():
    global plan
    check(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and not root.exists(),'fresh-root')
    check(not proc(['docker','ps','-aq'],'empty-engine').strip(),'foreign-containers')
    if os.name=='nt':
        output=proc([os.environ['COMSPEC'],'/d','/c','Start-HomeLab.cmd'],'launcher',
                    f'{name}\n\n{root}\n\n\n')
    else:
        output=proc(python+['start'],'launcher',f'{name}\n\n{root}\n\n')
    plan=json.loads(path.read_bytes())
    check(plan['platform']==('windows' if os.name=='nt' else 'linux') and plan['access']=='loopback'
          and not plan['docker_socket'] and 'Skipped '+name+'.' in output,'menu-plan')
    check(not proc(['docker','ps','-aq'],'skip-check').strip(),'unexpected-start')
    mark('launcher-plan-and-skip')
    print('Engine capabilities',proc(['docker','info','--format','{{.MemoryLimit}} {{.SwapLimit}} {{.CgroupVersion}} {{.NCPU}}'],'engine-info').strip(),flush=True)
    response=proc(python+['start','--apps',name,'--resume','--root',str(root)],'install',
                  plan['plan_id']+'\n',timeout=1900)
    check('http://127.0.0.1:'+str(plan['port']) in response and cmd('status')['state']=='running','initial-state')
    mark('confirmed-download-and-install')
    if name in data_checks.CASES:
        deadline=time.monotonic()+80
        consecutive=0
        while consecutive<2:
            try:
                code,_=get(data_checks.CASES[name][2])
                print('Loopback',name,code,flush=True)
                consecutive=consecutive+1 if 200<=code<400 else 0
            except OSError as exc:
                consecutive=0
                print('Loopback',name,type(exc).__name__,getattr(exc,'errno',None),flush=True)
            if time.monotonic()>deadline:
                break
            time.sleep(3)
    if name=='affine':
        browser=json.loads((src/'modules/affine/browser.json').read_bytes())['image']
        check(re.fullmatch('mcr.microsoft.com/playwright@sha256:[0-9a-f]{64}',browser),'browser-pin')
        proc(['docker','pull','--platform','linux/amd64',browser],'exercise-browser')
        mark('additional-test-browser')
    suite=data_checks if name in data_checks.CASES else utilities
    suite.exercise(name,cmd,get,check,mark)
    mark('application-exercise')
    windows_client()
    check(cmd('stop')['state']=='stopped','stop')
    check(cmd('up')['state']=='running','restart')
    suite.verify_after(name,cmd,get,check,mark)
    windows_client()
    mark('restart-verified')
    check(cmd('stop')['state']=='stopped','stop-after-test')
    check(cmd('remove')['state']=='removed','remove')
    check(not proc(['docker','ps','-aq'],'cleanup').strip(),'cleanup')
    mark('cleanup')

try:
    test()
except Exception as exc:
    error=str(exc)[:220] if isinstance(exc,RuntimeError) else type(exc).__name__
    print('FAILED',name,stages,error,flush=True)
    if os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted':
        if 'launcher-plan-and-skip' in stages and name=='glance' and 'mount source drift' in error:
            try:
                utilities.verify_after(name,cmd,get,check,mark)
                print('Direct checks only. Installation failed ownership validation.')
            except Exception:
                print('Direct verification unavailable.')
        if 'launcher-plan-and-skip' in stages:
            if 'confirmed-download-and-install' in stages and os.name == 'nt':
                route=data_checks.CASES.get(name,('','','/'))[2]
                for url in dict.fromkeys([route,'/']):
                    try:
                        get(url)
                    except OSError:
                        pass
                    result=subprocess.run(['wsl.exe','-d','rancher-desktop','--','wget','-T','8','-q','-O','/dev/null',f"http://127.0.0.1:{plan['port']}"+url],timeout=25,capture_output=True)
                    print('WSL HTTP',url,result.returncode)
            for cid in subprocess.check_output(['docker','ps','-aq'],timeout=30).decode().split():
                row=json.loads(subprocess.check_output(['docker','inspect',cid],timeout=30))[0]
                print('container',row['Config']['Labels'].get('com.docker.compose.service'),row['State']['Status'],row['State'].get('Health',{}).get('Status'))
                print('Limits',[(k,row['HostConfig'].get(k)) for k in ('Memory','MemoryReservation','MemorySwap','NanoCpus','PidsLimit')])
                if name=='stirling-pdf':
                    logs=subprocess.run(['docker','logs','--tail','400',cid],capture_output=True,timeout=20)
                    logs=(logs.stdout+logs.stderr).lower()
                    keywords=['permission denied','operation not permitted','read-only file system','failed to start','address already in use','outofmemory','connection refused','no such file','database may be already in use','already exists','accessdeniedexception','invalid','fatal','segmentation fault','not writable','error creating bean','unable to access','oom','denied','failed to bind','cannot create','unsatisfieddependencyexception']
                    print('Health',row['State']['ExitCode'],row['State']['OOMKilled'],row['RestartCount'],[k for k in keywords if k.encode() in logs])
                    print('Health exceptions',sorted(set(re.findall(rb'[a-z]{1,70}exception',logs)))[:14])
                for mount in row['Mounts']:
                    if mount['Type']=='bind' and 'Fresh Test' in mount['Source']:
                        print('test mount', mount['Source'])
        subprocess.run(['docker','ps','-a','--format','{{.Label "com.docker.compose.service"}} {{.Status}}'],timeout=30)
    sys.exit(1)
