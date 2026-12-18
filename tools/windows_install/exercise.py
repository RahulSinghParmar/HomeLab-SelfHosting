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
# The launcher binds a fixture from the extracted kit. Use that exact path for
# status, exercises and restarts so the saved Compose always matches.
src = Path.cwd()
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
    result=subprocess.run(args, cwd=src, text=True, encoding='utf-8',errors='replace',
                          input=reply,capture_output=True,timeout=timeout)
    if result.returncode:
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
        return r.status,r.read(2500000)
    except http.client.HTTPException:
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
    check(os.getenv('RUNNER_ENVIRONMENT')=='github-hosted' and os.getenv('TRIAL_WSL')=='1','test-guest')
    check((src/'RELEASE-MANIFEST.json').is_file(), 'kit-directory')
    plan=json.loads(path.read_bytes())
    check(cmd('status')['state']=='running','initial-state')
    windows_client()
    if name=='affine':
        browser=json.loads((src/'modules/affine/browser.json').read_bytes())['image']
        check(re.fullmatch('mcr.microsoft.com/playwright@sha256:[0-9a-f]{64}',browser),'browser-pin')
        proc(['docker','pull','--platform','linux/amd64',browser],'exercise-browser')
        mark('additional-test-browser')
    suite=data_checks if name in data_checks.CASES else utilities
    suite.exercise(name,cmd,get,check,mark)
    mark('application-exercise')
    check(cmd('stop')['state']=='stopped','stop')
    check(cmd('up')['state']=='running','restart')
    suite.verify_after(name,cmd,get,check,mark)
    if name=='stirling-pdf':
        suite.exercise(name,cmd,get,check,mark)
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
    subprocess.run(['docker','ps','-a','--format','{{.Label "com.docker.compose.service"}} {{.Status}}'],timeout=30)
    sys.exit(1)
