"""Exercise one shared menu and confirm that all URLs respond concurrently."""
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
import re
import subprocess
import time


def together(launcher, wsl, source):
    assert os.environ['RUNNER_ENVIRONMENT'] == 'github-hosted'
    # Read the exact catalog/probes of the unpacked kit.
    import sys
    sys.path.insert(0, str(source))
    from homelab.start import APPS, PROBES

    assert len(APPS) == 11 and set(PROBES) == set(APPS)
    opts = ['-Apps', ','.join(APPS), '-RootName', 'Together']
    subprocess.run(launcher + opts + ['-PlanOnly'], check=True, timeout=240)
    assert not subprocess.check_output(wsl + ['docker','ps','-aq']).strip()

    plans = {}
    for name, (_, port) in APPS.items():
        p = json.loads(subprocess.check_output(wsl + ['cat', '/home/kittrial/Together/'+name+'.json']))
        assert p['port'] == port and p['platform'] == 'linux' and p['access']=='loopback'
        assert p['root']=='/home/kittrial/Together/'+name and not p['docker_socket']
        assert re.fullmatch('[a-f0-9]{64}', p['plan_id'])
        plans[name] = p
    assert len({p['port'] for p in plans.values()}) == len({p['plan_id'] for p in plans.values()}) == 11
    print('OK all plans and unique ports',flush=True)
    answers = ''.join(p['plan_id']+'\n' for p in plans.values())
    result = subprocess.run(launcher + opts + ['-Resume'], input=answers, timeout=4000,
                            text=True, capture_output=True)
    for line in (result.stdout+'\n'+result.stderr).splitlines():
        if line.startswith(('Starting ', 'Checking the local ', 'ERROR: ', 'HomeLab: ')):
            print(line[:220], flush=True)
    assert result.returncode == 0
    for name,p in plans.items():
        assert name + '  running  http://127.0.0.1:'+str(p['port']) in result.stdout

    def probe(name):
        client = http.client.HTTPConnection('127.0.0.1', plans[name]['port'], timeout=15)
        try:
            client.request('GET', PROBES[name])
            response = client.getresponse()
            if response.status==200:
                assert response.read(1)
            else:
                assert name in ('affine','paperless-ngx') and response.status in (301,302,303,307,308)
                assert response.getheader('Location')
            return name, response.status
        finally:
            client.close()

    def state():
        ids = subprocess.check_output(wsl+['docker','ps','-aq'],text=True).split()
        assert len(ids) >= 11
        # Inspect only synthetic project IDs, role and lifecycle fields. The
        # one-shot migration must have completed successfully exactly once.
        # Docker omits Health when no healthcheck was defined. Accessing
        # .State.Health directly can fail the entire multi-container query.
        fields = ('{{.Id}} {{index .Config.Labels "org.homelab.plan"}} '
                  '{{index .Config.Labels "com.docker.compose.service"}} '
                  '{{.State.Status}} {{.State.ExitCode}} {{.RestartCount}} '
                  '{{.State.StartedAt}} {{.State.OOMKilled}} '
                  '{{with index .State "Health"}}{{.Status}}{{else}}none{{end}}')
        rows = subprocess.check_output(wsl+['docker','inspect','--format',fields,*ids],
                                       text=True).splitlines()
        projects, active, migrations, pending = set(), set(), 0, []
        assert len(rows)==len(ids)
        for line in rows:
            cid, key, role, status, code, restarts, started, oom, health = line.split()
            assert oom == 'false', (role, 'memory exhaustion')
            if role == 'migration':
                assert key==plans['affine']['plan_id'] and status=='exited' and code=='0'
                migrations += 1
                continue
            assert status=='running' and health in ('healthy','none','starting'), (role, status, health, restarts)
            if health == 'starting':
                pending.append(role)
            projects.add(key)
            active.add((cid, restarts, started))
        assert migrations==1 and projects=={p['plan_id'] for p in plans.values()}
        assert len(active) == 28, ('unexpected active count', len(active))
        return active, pending

    # Observe the same running instances throughout startup and both probe
    # rounds. A fresh start time invalidates the check even when the Docker
    # restart count did not change. Never accept a pending or unhealthy probe.
    initial, pending = state()
    deadline = time.monotonic() + 180
    while pending:
        print('Waiting for initial probes', sorted(pending), flush=True)
        assert time.monotonic() < deadline, ('initial health timeout', pending)
        time.sleep(5)
        current, pending = state()
        assert current == initial, 'Container start or identity changed during initialization'
    print('OK all AFFiNE migration exited successfully', flush=True)
    print('OK all stable initial health', flush=True)
    time.sleep(45)
    for iteration in range(2):
        time.sleep(30)
        with ThreadPoolExecutor(max_workers=11) as pool:
            for name, code in pool.map(probe, plans):
                print('OK all', name, 'Windows HTTP',code)
        current, pending = state()
        assert not pending, ('health became starting after readiness', pending)
        assert current == initial, 'Container start or identity changed after readiness'
        print('OK all AFFiNE migration exited successfully', flush=True)
    print('OK all',len(initial),'containers running across all 11 apps on one Windows machine')
