"""Verify the released Windows picker can prepare all 11 plans in one fresh directory."""
import json
from pathlib import Path
import os, subprocess

assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.name=='nt'
base=Path(os.environ['RUNNER_TEMP'])
src=base/'Published Kit/HomeLab-SelfHosting-1.0.0'
root=base/'All Plans'
names=["glance","uptime-kuma","beszel","stirling-pdf","paperless-ngx","affine","nextcloud","firefly-iii","vaultwarden","karakeep","immich"]
result=subprocess.run([os.environ['COMSPEC'],'/d','/c','Start-HomeLab.cmd'],cwd=src,text=True,
                      input=','.join(names)+'\n'+'\n'*11+str(root)+'\n'+'\n'*12,capture_output=True,timeout=360)
assert result.returncode==0
plans = [json.loads((root/(name+'.json')).read_bytes()) for name in names]
assert all('Skipped '+name+'.' in result.stdout for name in names)
assert len({p['port'] for p in plans})==len({p['plan_id'] for p in plans})==11
assert all(p['platform']=='windows' and p['access']=='loopback' and not p['docker_socket'] for p in plans)
assert not subprocess.check_output(['docker','ps','-aq']).strip()
print('OK Windows menu, 11 app plans, distinct ports, loopback and skip.')
