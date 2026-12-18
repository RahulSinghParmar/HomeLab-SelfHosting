"""Run the same entry point that Windows users get in the extracted kit."""
from pathlib import Path
import json
import os
import re
import subprocess

assert os.name == 'nt' and os.environ['RUNNER_ENVIRONMENT'] == 'github-hosted'
source = Path(os.environ['RUNNER_TEMP'])/'Installation Kit/HomeLab-SelfHosting-1.0.1'
wsl = ['wsl.exe', '-d', 'TrialUbuntu', '-u', 'kittrial', '--']
launcher = ['powershell.exe', '-NoLogo', '-NoProfile', '-NonInteractive', '-File',
            str(source/'Start-HomeLab-WSL.ps1'), '-Distro', 'TrialUbuntu', '-User', 'kittrial']
app = os.environ['APP_NAME']
assert re.fullmatch('[a-z-]+',app)
assert not subprocess.check_output(wsl + ['docker','ps','-aq']).strip()
subprocess.run(launcher + ['-Check'], check=True, timeout=90)
if app == 'all':
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from together import together
    # Match a user leaving the Ubuntu session open. systemd services alone
    # cannot keep WSL alive during the quiet periods between Windows probes.
    # The pipe is closed automatically on success and on failure.
    with subprocess.Popen(wsl + ['/bin/cat'], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as session:
        session.stdin.write(b'ubuntu-session\n')
        session.stdin.flush()
        assert session.stdout.readline().strip() == b'ubuntu-session'
        together(launcher, wsl, source)
        assert session.poll() is None
    raise SystemExit(0)

opts = ['-Apps',app, '-RootName','Fresh Test']
subprocess.run(launcher + opts + ['-PlanOnly'], check=True, timeout=150)
assert not subprocess.check_output(wsl + ['docker','ps','-aq']).strip()
plan = json.loads(subprocess.check_output(wsl + ['cat', '/home/kittrial/Fresh Test/' + app + '.json']))
assert plan['platform']=='linux' and plan['access']=='loopback' and not plan['docker_socket']
assert plan['root']=='/home/kittrial/Fresh Test/'+app
assert re.fullmatch('[a-f0-9]{64}', plan['plan_id'])
print('OK', app, 'windows-launcher-plan',flush=True)
run = subprocess.run(launcher + opts + ['-Resume'], input=plan['plan_id']+'\n',
                     text=True, capture_output=True, timeout=1800)
if run.returncode:
    print('FAILED',app,'launch',run.returncode)
    for line in (run.stdout + '\n' + run.stderr).splitlines():
        if re.match(r'^(ERROR: |Starting |Fetching |HomeLab: |Checking the local )',line):
            print(line[:230])
    subprocess.run(wsl + ['docker','ps','-a','--format','{{.Label "com.docker.compose.service"}} {{.Status}}'])
    raise SystemExit(1)
assert '  running  http://127.0.0.1:'+str(plan['port']) in run.stdout
print('OK',app,'confirmed-download-and-install',flush=True)
subprocess.run(wsl[:-1] + ['--cd',str(source),'--','env','RUNNER_TEMP=/home/kittrial','RUNNER_ENVIRONMENT=github-hosted',
                      'TRIAL_WSL=1','python3','-I','-B','/home/kittrial/check/exercise.py',app],
               timeout=1400, check=True)
