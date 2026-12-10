"""Pinned scanners on isolated hosted Linux; only reduced public-source results leave the runner."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
STAGE='initialize'
sys.path.insert(0,str(ROOT))
from homelab import releases, security_review as review
from homelab.config import need
from homelab.io import write_private
from homelab.privatefs import safe_path


def fetch(url, digest):
    request=urllib.request.Request(url,headers={'User-Agent':'HomeLab-SelfHosting security review'})
    with urllib.request.urlopen(request,timeout=60) as response:
        payload=response.read(128*1024**2+1)
    need(len(payload)<=128*1024**2 and hashlib.sha256(payload).hexdigest()==digest,'Pinned scanner download checksum mismatch')
    return payload


def install(name, root):
    global STAGE
    STAGE='install-'+name
    entry=review.policy()[name]
    base='https://github.com/'+entry['repository']+'/releases/download/v'+entry['version']+'/'
    checksums=fetch(base+entry['checksums'],entry['checksums_sha256']).decode()
    need(any(line.split()==[entry['sha256'],entry['archive']] for line in checksums.splitlines()),'Official checksum list does not match reviewed scanner')
    payload=fetch(base+entry['archive'],entry['sha256'])
    destination=root/name
    with tarfile.open(fileobj=io.BytesIO(payload),mode='r:gz') as archive:
        candidates=[item for item in archive if item.name==name and item.isfile()]
        need(len(candidates)==1 and candidates[0].size<200*1024**2,'Scanner archive binary missing or invalid')
        destination.write_bytes(archive.extractfile(candidates[0]).read())
    destination.chmod(0o700)
    return destination


def run(args):
    global STAGE
    need(sys.platform=='linux' and os.environ.get('GITHUB_ACTIONS')=='true'
         and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','Only disposable hosted Linux is permitted')
    need(releases.git(ROOT,'rev-parse','HEAD').decode().strip()==args.controller_sha,'Controller commit mismatch')
    work=safe_path(args.work_root)
    need(not work.exists(),'Use an absent scanner root')
    work.mkdir(mode=0o700)
    home=work/'home'; home.mkdir(mode=0o700)
    empty_config=work/'empty.yaml'; empty_config.write_text('{}\n')
    ignore=work/'empty.ignore'; ignore.write_text('')
    env={'PATH':os.environ['PATH'],'HOME':str(home),'TMPDIR':str(work),
         'TRIVY_CACHE_DIR':str(work/'cache'),'GIT_CONFIG_GLOBAL':str(ignore),
         'GIT_CONFIG_NOSYSTEM':'1','LANG':'C.UTF-8'}
    # No application credentials, Docker socket mounts, provider tokens or GitHub
    # artifact runtime credentials are passed to scanner subprocesses.
    def execute(arguments, timeout=600):
        return subprocess.run(list(map(str,arguments)),cwd=home,env=env,stdin=subprocess.DEVNULL,
                              capture_output=True,timeout=timeout)
    trivy=install('trivy',work)
    version=execute([trivy,'--version'])
    need(version.returncode==0 and '0.77.0' in version.stdout.decode(),'Wrong scanner runtime')
    metadata={'contract':review.CONTRACT,'controller_commit':args.controller_sha,
              'tool_policy_sha256':hashlib.sha256((ROOT/'modules/releases/security-tools.json').read_bytes()).hexdigest(),
              'services_changed':False,'scan_time_utc':datetime.now(timezone.utc).isoformat()}
    def trivy_scan(target, destination, image=False):
        global STAGE
        STAGE='trivy-image' if image else 'trivy-source'
        if shutil.disk_usage(work).free<3*1024**3:
            return {'status':'error','error_class':'insufficient-scratch-space'}
        command=[trivy,'image' if image else 'fs','--config',empty_config,'--ignorefile',ignore,
                 '--scanners','vuln,license','--format','json','--output',destination,'--timeout','4m',
                 '--exit-code','0','--no-progress','--parallel','2']
        if image: command+=['--image-src','remote','--platform','linux/amd64']
        command+=[target]
        try:
            result=execute(command,timeout=300)
            if result.returncode!=0 or not destination.is_file():
                return {'status':'error','error_class':'scanner-failed'}
            reduced=review.reduce_trivy(json.loads(destination.read_bytes()))
            db=work/'cache/db/metadata.json'
            if db.is_file():
                value=json.loads(db.read_bytes())
                reduced['database']={key:value.get(key) for key in ('Version','UpdatedAt','NextUpdate','DownloadedAt')}
            return reduced
        except subprocess.TimeoutExpired:
            return {'status':'error','error_class':'scanner-timeout'}
        except (ValueError,KeyError,TypeError):
            return {'status':'error','error_class':'report-invalid'}
    if args.action=='images':
        selected=review.images()[args.shard::6]
        rows=[]
        for index,image in enumerate(selected):
            row={'image':image,**trivy_scan(image,work/f'image-{index}.json',True)}
            rows.append(row)
            print(json.dumps({'image_index':index,'status':row['status']}),flush=True)
        return {**metadata,'kind':'homelab-image-security-proof','shard':args.shard,'platform':'linux/amd64','images':rows}
    need(releases.git(ROOT,'rev-parse','--is-shallow-repository').strip()==b'false','Full Git history required')
    gitleaks=install('gitleaks',work)
    need(execute([gitleaks,'version']).stdout.decode().strip()=='8.30.1','Wrong Gitleaks runtime')
    config=work/'gitleaks.toml'; config.write_text('[extend]\nuseDefault = true\n')
    snapshot=work/'source'; snapshot.mkdir(mode=0o700)
    _,files,_=releases.source_files()
    for name,payload in files.items():
        target=snapshot/name; target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(payload)
    kit=work/'release-kit'
    releases.package(kit,args.recovery_review)
    scans={}
    for label,kind,target in (('git-history','git',ROOT),('source-tree','dir',snapshot),('release-kit','dir',kit)):
        STAGE='gitleaks-'+label
        report=work/(label+'.json')
        command=[gitleaks,kind,target,'--config',config,'--gitleaks-ignore-path',ignore,'--ignore-gitleaks-allow',
                 '--redact=100','--no-banner','--report-format','json','--report-path',report,'--max-archive-depth','2']
        if kind=='git': command+=['--log-opts=--all --full-history']
        result=execute(command)
        need(result.returncode in (0,1) and report.is_file(),'Secret scanner did not complete')
        scans[label]=review.classify_secret_findings(review.reduce_gitleaks(json.loads(report.read_bytes()),target),files,args.controller_sha)
        print(json.dumps({'secret_surface':label,'finding_count':scans[label]['finding_count']}),flush=True)
    dependencies=trivy_scan(snapshot,work/'source-dependencies.json')
    if dependencies['status']=='scanned':
        expected=[row['source'] for row in releases.inventory(files)['package_locks']]
        raw=json.loads((work/'source-dependencies.json').read_bytes())
        targets=[row.get('Target','').replace('\\','/') for row in raw.get('Results',[])]
        dependencies['lockfiles_expected']=expected
        dependencies['lockfiles_observed']=[name for name in expected if any(target==name or target.endswith('/'+name) for target in targets)]
    return {**metadata,'kind':'homelab-source-security-proof','full_history':True,
            'history_commits':int(releases.git(ROOT,'rev-list','--count','--all')),
            'secret_scans':scans,'dependencies':dependencies,'raw_reports_public':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('source','images','verify'))
    parser.add_argument('--work-root',type=Path)
    parser.add_argument('--recovery-review',type=Path)
    parser.add_argument('--controller-sha',required=True)
    parser.add_argument('--shard',type=int,choices=range(6))
    parser.add_argument('--reports',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.action=='verify':
            proofs=[json.loads(path.read_bytes()) for path in args.reports.rglob('security-proof.json')]
            tls_files=list(args.reports.rglob('portainer-tls.json'))
            need(len(tls_files)==1,'One actual Portainer TLS proof required')
            result=review.verify(proofs,args.controller_sha,json.loads(tls_files[0].read_bytes()))
        else: result=run(args)
        write_private(args.output,result)
        print(json.dumps({'report_written':True,'kind':result['kind'],'stable_publication_allowed':False}))
    except Exception as error:
        print(json.dumps({'report_written':False,'stage':STAGE,'error_class':type(error).__name__}),file=sys.stderr)
        raise SystemExit(2)
