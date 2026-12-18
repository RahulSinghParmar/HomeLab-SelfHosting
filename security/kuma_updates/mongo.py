"""Exercise a real, private MongoDB-backed scheduled check, including two restores."""
from contextlib import ExitStack
import io
import json
from pathlib import PurePosixPath
import secrets
import tarfile

from homelab.config import need
from security.control_images.trial import eventually
from security.kuma_updates import build
from security.personal_data.package_patch import inspect_image

STEPS = [('source','original'),('upgrade','candidate'),('restart','candidate'),
         ('old-restore','original'),('fresh','candidate'),('new-restore','candidate'),
         ('restored-restart','candidate')]


def snapshot(r, volume, image, data=None):
    args = ['docker','run','--rm','--network=none','--read-only','--cap-drop=ALL',
            '--security-opt=no-new-privileges:true','--memory=128m','--pids-limit=40',
            '-v',volume+':/state'+(':ro' if data is None else ''),'-i','--entrypoint','tar',image]
    if data is not None:
        r.run(args+['-C','/state','--no-same-owner','-xf','-'],data=data)
        return
    raw = r.run(args+['-C','/state','-cf','-','.']).stdout
    need(0<len(raw)<32*1024**2,'Unexpected test backup size')
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as t:
        paths = set()
        for item in t:
            name = PurePosixPath(item.name)
            need((item.isfile() or item.isdir()) and not name.is_absolute() and '..' not in name.parts
                 and name not in paths and not item.issparse(),'Unsafe backup member')
            paths.add(name)
        need(PurePosixPath('kuma.db') in paths,'Missing monitor database')
    return raw


def exercise(r):
    db = build.lock()['database']
    r.mark('pull-isolated-mongo-fixture')
    ref = db['ref']
    r.pull(ref)
    need(inspect_image(r,ref)['Id']==db['image_id'],'Database test fixture changed')
    prefix = 'kuma-test-'+secrets.token_hex(6)
    root, password = secrets.token_hex(22), secrets.token_hex(22)
    observations,backups = [],{}
    with ExitStack() as owned:
        net = r.text(['docker','network','create','--internal',prefix])
        owned.callback(r.text,['docker','network','rm',net])
        need(r.text(['docker','network','inspect','--format','{{.Internal}}',net])=='true','Fixture network drift')
        r.env['MONGO_INITDB_ROOT_PASSWORD'] = root
        try:
            server = r.text(['docker','run','-d','--network',prefix,'--network-alias','records',
                             '--memory=1g','--cpus=1','--pids-limit=256','--security-opt=no-new-privileges:true',
                             '--tmpfs','/data/db:rw,nosuid,size=512m','--tmpfs','/data/configdb:rw,nosuid,size=32m',
                             '-e','MONGO_INITDB_ROOT_USERNAME=primary','-e','MONGO_INITDB_ROOT_PASSWORD',
                             ref,'--wiredTigerCacheSizeGB','0.25'])
        finally:
            del r.env['MONGO_INITDB_ROOT_PASSWORD']
        owned.callback(r.text,['docker','rm','-fv',server])
        def storage(label):
            name = prefix+'-'+label
            need(r.text(['docker','volume','create',name])==name,'Unexpected fixture volume')
            owned.callback(r.text,['docker','volume','rm',name])
            return name

        def observe(index, volume, account, previous=None):
            step,phase = STEPS[index]
            r.mark('mongo-'+step)
            image = r.images[phase]
            cid = r.text(['docker','run','-d','--network',prefix,'--read-only','--cap-drop=ALL',
                          '--security-opt=no-new-privileges:true','--tmpfs','/tmp:rw,noexec,nosuid,size=64m',
                          '--memory=512m','--cpus=1','--pids-limit=150','-e','UPTIME_KUMA_DB_TYPE=sqlite',
                          '-e','TZ=UTC','--mount','type=volume,src='+volume+',dst=/app/data,volume-nocopy',
                          '--no-healthcheck',image])
            try:
                info = json.loads(r.text(['docker','inspect',cid]))[0]
                need(info['Image']==image and not info['HostConfig']['PortBindings'],'Unexpected running fixture')
                def ready():
                    if r.run(['docker','exec',cid,'/app/extra/healthcheck'],check=False,timeout=40).returncode:
                        state = r.text(['docker','inspect','--format','{{.State.Status}}',cid])
                        if state!='running':
                            logs = r.run(['docker','logs','--tail','80',cid],check=False)
                            data = (logs.stdout+logs.stderr).lower()
                            categories = ('eacces','eperm','read-only','sqlite_cantopen','module_not_found',
                                          'sqlite_readonly','permission denied','migration failed','syntaxerror')
                            print(json.dumps({'stage':step,'status':state,'diagnostics':[
                                s for s in categories if s.encode() in data]}),flush=True)
                            raise RuntimeError('Synthetic monitor service exited')
                        raise ValueError('Waiting for test service')
                eventually(ready,100)
                request = dict(root=root,password=password,account=account,initialize=index==0,seed=previous is None,
                               count=0,first=None,id=None)
                if previous:
                    request.update(previous)
                result = r.run(['docker','exec','-i',cid,'node','-e',build.source('mongo.cjs').decode()],
                               data=json.dumps(request).encode(),check=False,timeout=150)
                if result.returncode:
                    print(json.dumps({'stage':step,'probe_exit':result.returncode}),flush=True)
                    raise RuntimeError('MongoDB probe failed')
                stats = json.loads(result.stdout)
                need(set(stats)=={'id','count','first','latest'} and all(type(v) is int and v>0 for v in stats.values()),
                     'Unexpected synthetic monitor result')
                observations.append(dict(stage=step,image=image,**stats))
                return stats
            finally:
                r.text(['docker','stop','-t','40',cid])
                r.text(['docker','rm','-v',cid])

        for index,label,phase in ((0,'old','original'),(4,'new','candidate')):
            account = 'Aa5-'+secrets.token_hex(22)
            volume = storage(label)
            base = observe(index,volume,account)
            data = snapshot(r,volume,r.images[phase])
            backups[label] = build.packages.digest(data)
            if index==0:
                upgraded = observe(1,volume,account,base)
                observe(2,volume,account,upgraded)
            restored = storage(label+'-restored')
            need(build.packages.digest(data)==backups[label],'Backup changed after upgrade')
            snapshot(r,restored,r.images[phase],data)
            current = observe(3 if index==0 else 5,restored,account,base)
            if index:
                observe(6,restored,account,current)
    need(not r.text(['docker','volume','ls','-q','--filter','name='+prefix]) and
         not r.text(['docker','network','ls','-q','--filter','name='+prefix]),'Residual fixture storage')
    return dict(fixture=db,observations=observations,backup_sha256=backups,internal_only=True,
                bad_password_rejected=True,scheduled_count_verified=True,cleaned=True)
