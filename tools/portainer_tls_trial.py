"""Actual pinned-TLS Portainer exercise on one owned disposable hosted project."""
import argparse
import ast
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from homelab import portainer
from homelab.config import need
from homelab.io import write_private
from homelab.releases import git


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--controller-sha',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    stage='initialize'
    plan=None
    try:
        need(sys.platform=='linux' and os.environ.get('GITHUB_ACTIONS')=='true'
             and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','Disposable hosted Linux required')
        need(git(ROOT,'rev-parse','HEAD').decode().strip()==args.controller_sha,'Exact source required')
        plan=portainer.make_plan(args.root,19443,portainer.local_runtime(),portainer.GRANT)
        stage='owned-start'
        portainer.operate(plan,'up',plan['plan_id'])
        stage='certificate-readiness'
        deadline=time.monotonic()+90
        ready=False
        last=None
        while time.monotonic()<deadline:
            try:
                context,digest=portainer.owned_tls(plan)
                connection=portainer.PinnedHTTPSConnection('127.0.0.1',19443,context=context,expected_digest=digest,timeout=10)
                connection.connect(); connection.close()
                ready=True; break
            except (portainer.ConfigError,OSError) as error:
                last=error
                time.sleep(2)
        if not ready:
            raise portainer.ConfigError('Owned TLS endpoint did not become ready') from last
        need(context.verify_mode==ssl.CERT_REQUIRED,'TLS verification disabled')
        stage='pinned-authentication'
        portainer.authenticated(plan)  # First prove the correct pinned channel is ready.
        bad=urllib.request.build_opener(urllib.request.ProxyHandler({}),portainer.NoRedirect(),
                                      portainer.PinnedHTTPSHandler(context,'0'*64))
        refused=False
        stage='wrong-peer-pin'
        try: bad.open('https://127.0.0.1:19443/api/status',timeout=15)
        except ssl.SSLCertVerificationError as error:
            refused='Owned Portainer certificate pin mismatch' in str(error)
        except urllib.error.URLError as error:
            refused=isinstance(error.reason,ssl.SSLCertVerificationError) and 'Owned Portainer certificate pin mismatch' in str(error.reason)
        need(refused,'Mismatched pin was accepted')
        stage='authenticated-owned-exercise'
        result=portainer.exercise(plan,plan['plan_id'])
        need(result['status']=='passed' and result['host_engine_access'] is False,'Owned exercise failed')
        portainer.operate(plan,'stop',plan['plan_id'])
        portainer.operate(plan,'remove',plan['plan_id'])
        write_private(args.output,{'kind':'homelab-portainer-pinned-tls-proof','controller_commit':args.controller_sha,
                      'certificate_from_owned_container':True,'chain_verification_required':True,
                      'wrong_peer_pin_refused':True,'authenticated_nested_control_passed':True,
                      'host_engine_access':False,'production_data_used':False,'public_access_tested':False})
        print(json.dumps({'passed':True,'scope':'owned-disposable-portainer-tls'}))
    except Exception as error:
        allowed={'Owned public certificate unavailable; no insecure TLS fallback':'certificate-copy-unavailable',
                 'Invalid owned certificate archive':'certificate-archive-invalid',
                 'Require exactly one owned leaf certificate':'certificate-format-invalid',
                 'Owned Portainer must be running before TLS trust':'owned-service-not-running',
                 'Owned Portainer certificate pin mismatch':'certificate-pin-mismatch'}
        # Static source messages only: never print arbitrary subprocess/log text.
        tree=ast.parse((ROOT/'homelab/portainer.py').read_text(encoding='utf-8'))
        static_messages={node.args[1].value for node in ast.walk(tree)
                         if isinstance(node,ast.Call) and isinstance(node.func,ast.Name)
                         and node.func.id=='need' and len(node.args)>1
                         and isinstance(node.args[1],ast.Constant) and isinstance(node.args[1].value,str)}
        causes=[]; current=error
        for _ in range(5):
            if current is None: break
            item={'class':type(current).__name__}
            if str(current) in allowed: item['code']=allowed[str(current)]
            if isinstance(current,portainer.ConfigError) and str(current) in static_messages:
                item['static_contract_message']=str(current)
            if isinstance(current,ssl.SSLCertVerificationError): item['verify_code']=getattr(current,'verify_code',None)
            causes.append(item); current=current.__cause__
        diagnostics={}
        if plan is not None:
            try:
                state=portainer.state_read(plan)
                # Inspect only the exact labelled owned app for diagnostic booleans.
                # Do not relax the lifecycle/TLS inventory checks after failure.
                ids=portainer.docker(['ps','-aq','--filter','label=com.docker.compose.project='+portainer.project(plan),
                                      '--filter','label=com.docker.compose.service=portainer'],context=plan['runtime']['context']).split()
                need(len(ids)==1,'One owned diagnostic app required')
                container=json.loads(portainer.docker(['inspect',ids[0]],context=plan['runtime']['context']))[0]
                need(all(container['Config']['Labels'].get(key)==value for key,value in portainer.tags(plan,state['owner']).items())
                     and container['Config']['Image']==plan['images']['portainer'],'Owned diagnostic identity required')
                if container:
                    diagnostics={key:container['State'].get(key) for key in ('Running','Restarting','ExitCode','OOMKilled')}
                    logs=subprocess.run(['docker','--context',plan['runtime']['context'],'logs','--tail','40',container['Id']],
                                        capture_output=True,timeout=10)
                    raw=(logs.stdout+logs.stderr).lower()
                    diagnostics['permission_denied_observed']=b'permission denied' in raw
                    diagnostics['secret_path_error_observed']=b'/run/secrets/' in raw
            except Exception: diagnostics={'owned_diagnostics_unavailable':True}
        print(json.dumps({'passed':False,'stage':stage,'error_class':type(error).__name__,'causes':causes,
                          'owned_runtime_diagnostics':diagnostics}),file=sys.stderr)
        raise SystemExit(2)
