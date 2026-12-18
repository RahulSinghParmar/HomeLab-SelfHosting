import subprocess, sys, os, json
from pathlib import Path
assert os.getenv('RUNNER_ENVIRONMENT')=='github-hosted'
d=Path(os.environ['RUNNER_TEMP'])
src=d/'Published Kit/HomeLab-SelfHosting-1.0.0'
root=d/'Fresh Test'
r=subprocess.run([os.environ['COMSPEC'],'/d','/c','Start-HomeLab.cmd'],cwd=src,input=f'glance\n\n{root}\n\n\n',text=True,capture_output=True,timeout=150)
print('Menu',r.returncode,'Skipped glance.' in r.stdout)
if r.returncode: print(r.stderr[-280:]);sys.exit(1)
plan=json.loads((root/'glance.json').read_bytes())
assert plan['platform']=='windows' and plan['access']=='loopback'
p=subprocess.run([sys.executable,'-I','-B','homelab_cli.py','start','--resume','--root',str(root),'--apps','glance'],cwd=src,input=plan['plan_id']+'\n',text=True,timeout=400)
if p.returncode:
    subprocess.run(['docker','ps','-a','--format','{{.ID}} {{.Status}}'])
    for cid in subprocess.check_output(['docker','ps','-aq']).decode().split():
        subprocess.run(['docker','inspect','--format','{{json .Mounts}}',cid])
    sys.exit(1)
