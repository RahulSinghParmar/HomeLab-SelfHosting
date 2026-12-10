"""Compare public image candidates on a disposable runner with one frozen CVE database."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from homelab import security_review as review
from homelab import releases
from homelab.config import need
from homelab.io import write_private
from tools.security_review_trial import install
from homelab.docker_updates import _repository


def validate_pairs(value):
    need(set(value)=={'contract','pairs'} and value['contract']=='security-candidate-comparison-v1',
         'Unsupported public candidate plan')
    need(isinstance(value['pairs'],list) and 1<=len(value['pairs'])<=48,'Select 1 to 48 bounded public image pairs')
    allowed={_repository(image) for image in review.images()}
    ids=set()
    for row in value['pairs']:
        need(set(row)=={'id','before','after'} and re.fullmatch('[a-z0-9-]{1,60}',row['id'])
             and row['id'] not in ids,'Invalid or duplicate comparison ID')
        ids.add(row['id'])
        for field in ('before','after'):
            need(isinstance(row[field],str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9./:_-]*@sha256:[a-f0-9]{64}',row[field])
                 and _repository(row[field]) in allowed,'Only existing public repositories with exact digests are allowed')
        need(_repository(row['before'])==_repository(row['after']),'Candidate cannot change publisher/repository')
    return value['pairs']


def main(args):
    need(sys.platform=='linux' and os.environ.get('GITHUB_ACTIONS')=='true'
         and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','Disposable hosted Linux required')
    need(releases.git(ROOT,'rev-parse','HEAD').decode().strip()==args.controller_sha,
         'Candidate comparison must bind the exact executing source')
    pairs=validate_pairs(json.loads(os.environ['PUBLIC_IMAGE_CANDIDATES']))
    work=args.work_root; need(not work.exists() and work.parent.is_dir(),'Choose new scanner scratch storage')
    work.mkdir(mode=0o700); home=work/'home';home.mkdir(mode=0o700)
    env={key:value for key,value in os.environ.items() if key in ('PATH','LANG','LC_ALL','SSL_CERT_FILE','SSL_CERT_DIR')}
    env.update(HOME=str(home),XDG_CONFIG_HOME=str(home),XDG_CACHE_HOME=str(work/'cache'),TRIVY_CACHE_DIR=str(work/'cache'),
               GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null')
    empty=work/'empty.yaml';empty.write_text('{}\n',encoding='utf-8')
    ignore=work/'ignore';ignore.write_text('',encoding='utf-8')
    tool=install('trivy',work)
    def execute(arguments,timeout=600):
        return subprocess.run(list(map(str,arguments)),cwd=home,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
    base=[tool,'image','--config',empty,'--ignorefile',ignore,'--no-progress']
    need(execute(base+['--download-db-only']).returncode==0,'CVE database download failed')
    database=work/'cache/db/metadata.json'
    frozen=database.read_bytes();dbhash=hashlib.sha256(frozen).hexdigest()
    results=[]
    for index,pair in enumerate(pairs):
        if index%8!=args.shard: continue
        result={'id':pair['id']}
        for phase in ('before','after'):
            target=work/f'{index}-{phase}.json'
            command=base+['--skip-db-update','--scanners','vuln,license','--format','json','--output',target,
                          '--timeout','8m','--exit-code','0','--parallel','2','--image-src','remote',
                          '--platform','linux/amd64',pair[phase]]
            try:
                need(shutil.disk_usage(work).free>=3*1024**3,'Insufficient isolated scanner scratch space')
                response=execute(command,540)
                if response.returncode or not target.is_file():
                    # Classify operational failures without publishing raw registry responses/logs.
                    error=response.stderr.decode('utf-8',errors='replace').lower()
                    category=('scanner-timeout' if 'deadline exceeded' in error or 'timeout' in error else
                              'scanner-storage' if 'no space left' in error else
                              'registry-access' if any(term in error for term in ('unauthorized','denied','429','too many requests')) else
                              'scanner-process')
                    result[phase]={'image':pair[phase],'status':'error','error_class':category,
                                   'exit_code':response.returncode}
                    continue
                reduced=review.reduce_trivy(json.loads(target.read_bytes()))
                need(database.read_bytes()==frozen,'CVE database changed during image comparison')
                result[phase]={'image':pair[phase],**reduced}
            except subprocess.TimeoutExpired:
                result[phase]={'image':pair[phase],'status':'error','error_class':'scanner-timeout'}
            except Exception:
                result[phase]={'image':pair[phase],'status':'error','error_class':'scanner-failed'}
        results.append(result)
        print(json.dumps({'pair':pair['id'],'before':result['before']['status'],'after':result['after']['status']}),flush=True)
    proof={'kind':'homelab-security-candidate-comparison','contract':'security-candidate-comparison-v1',
           'controller_commit':args.controller_sha,'shard':args.shard,'platform':'linux/amd64',
           'plan_sha256':hashlib.sha256(json.dumps(pairs,sort_keys=True).encode()).hexdigest(),
           'database_metadata_sha256':dbhash,'database':json.loads(frozen),
           'scanner_version':'0.77.0','scan_time_utc':datetime.now(timezone.utc).isoformat(),
           'pairs':results,'production_services_changed':False,'candidate_promotion_allowed':False}
    write_private(args.output,proof)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work-root',type=Path,required=True)
    parser.add_argument('--controller-sha',required=True)
    parser.add_argument('--shard',type=int,choices=range(8),required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try: main(args)
    except Exception as error:
        print(json.dumps({'completed':False,'error_class':type(error).__name__}),file=sys.stderr)
        raise SystemExit(2)
