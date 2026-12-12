"""Container Jellyfin restore and isolated Playwright helper compatibility."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import zipfile
from urllib.error import HTTPError

from homelab import jellyfin
from homelab.config import need
from security.control_images.stateful import refused
from security.control_images.trial import eventually, free_port
from security.media_images.http_probe import probe
from security.media_images.trial import HERE
from tools import jellyfin_native_trial as jf
from tools.media_management_trial import write_json


def browser_sources(phase):
    original = HERE.parents[1]/'modules/vaultwarden/browser'
    return {
        'Dockerfile': HERE/'browser.Dockerfile',
        'browser-smoke.mjs': HERE/'browser-smoke.mjs',
        'package.json': original/'package.json' if phase == 'before' else HERE/'browser-package.json',
        'package-lock.json': original/'package-lock.json' if phase == 'before' else HERE/'browser-package-lock.json',
    }


def browser_context(phase, base):
    hashes = {name:hashlib.sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
              for name,path in browser_sources(phase).items()}
    metadata = {'files':hashes,'base':base}
    return {**metadata,'sha256':hashlib.sha256(json.dumps(metadata,sort_keys=True).encode()).hexdigest()}


def browser(runtime, data):
    runtime.browser_outputs = {}
    checks = []
    details = {}
    for phase in ('before','after'):
        runtime.mark('build-and-test-browser-'+phase)
        base = runtime.actual[phase]['playwright']
        context = runtime.work/phase
        context.mkdir()
        for filename, source in browser_sources(phase).items():
            shutil.copyfile(source, context/filename)
        tag = 'homelab-batch4-browser:'+phase
        runtime.text(['docker','build','--platform','linux/amd64','--pull=false','--build-arg','BASE_IMAGE='+base,
                      '--tag',tag,context],timeout=900)
        image = runtime.text(['docker','image','inspect','--format','{{.Id}}',tag])
        need(re.fullmatch(r'sha256:[a-f0-9]{64}',image),'Browser image ID missing')
        run = runtime.run(['docker','run','--rm','--network','none','--memory','768m','--shm-size','192m',
                           '--pids-limit','256','--cap-drop','ALL','--security-opt','no-new-privileges:true',
                           '--tmpfs','/tmp:rw,nosuid,size=128m,uid=1001,gid=1001,mode=0700',
                           '--tmpfs','/home/pwuser:rw,nosuid,size=64m,uid=1001,gid=1001,mode=0700',
                           image],check=False,timeout=150)
        if run.returncode:
            diagnosis = re.search(rb'fixture-failure:(launch|anonymous|signin|download|separate):(TimeoutError|AssertionError|Error)',
                                  run.stderr)
            other = {b'EACCES':'permission',b'EPERM':'permission',b'ERR_MODULE_NOT_FOUND':'module',
                     b'Cannot find module':'module',b'cannot find user':'user',b'OCI runtime':'oci',
                     b'failed to start':'start',b'executable file not found':'executable',
                     b'Unable to find image':'image',b'no matching manifest':'manifest',
                     b'Unknown system error':'system',b'SyntaxError':'syntax',b'/tmp':'temporary-files',
                     b'/validation':'workdir',b'/ms-playwright':'browser-files',b'/home/pwuser':'home'}
            print(json.dumps({'synthetic_browser_failure':diagnosis[0].decode() if diagnosis else None,
                              'exit_code':run.returncode,
                              'diagnostics':sorted({label for pattern,label in other.items() if pattern in run.stderr})}), flush=True)
            # Browser exceptions inside the fixture already emit only a stage and type.
            # A startup/loader exception can occur before the fixture creates any values.
            if not diagnosis:
                message = run.stderr.decode(errors='replace')
                for line in message.splitlines():
                    if re.match(r'^[A-Za-z]*(?:Error|Exception)(?: \[ERR_[A-Z_]+\])?:',line):
                        print(json.dumps({'synthetic_browser_startup':
                                          re.sub(r'[A-Za-z0-9_-]{24,}','[redacted]',line[:300])}), flush=True)
                        break
        need(run.returncode==0,'Synthetic browser compatibility failed')
        value = json.loads(run.stdout)
        need(value['authenticated_download_exact'] is True and value['separate_session_denied'] is True,
             'Browser authentication or attachment bytes changed')
        observed = runtime.text(['docker','run','--rm','--network','none','--entrypoint','node',image,
                                 '-p',"require('playwright/package.json').version"])
        expected = '1.64.0' if phase == 'before' else data['helpers']['playwright']['release']['tag'].removeprefix('v')
        need(observed==expected,'Playwright browser package version mismatch')
        key = phase+'-playwright'
        runtime.browser_outputs[key] = {'image_id':image,'base':base,'kind':'actual-browser-helper',
                                        'context':browser_context(phase,base)}
        details[phase] = {**value, 'playwright':observed}
        checks.append(phase+'-browser-authenticated-download')
    need(details['before']['chromium'] != details['after']['chromium'], 'Chromium release did not change')
    checks.append('matching-pinned-package-and-browser-update')
    return checks, details


def jellyfin_response(data):
    # Container and native releases have used different serializer naming policies.
    fields = ('Version','StartupWizardCompleted','AccessToken','User','Id','State','Name',
              'Items','Path','MediaSources','ServerVersion')
    canonical = {key.casefold():key for key in fields}

    def walk(value):
        if isinstance(value, dict):
            return {canonical.get(key.casefold(),key):walk(item) for key,item in value.items()}
        if isinstance(value, list):
            return [walk(item) for item in value]
        return value

    return walk(json.loads(data))


def jellyfin_recovery(runtime, data):
    reference = runtime.actual['before']['jellyfin']
    need(reference == runtime.actual['after']['jellyfin'], 'Jellyfin recovery requires the same approved image')
    media = runtime.work/'media'
    media.mkdir()
    fixture = media/jf.FIXTURE_NAME
    fixture.with_suffix('.nfo').write_text(f'<movie><title>{fixture.stem}</title></movie>',encoding='utf-8')
    owner = f'{os.getuid()}:{os.getgid()}'
    runtime.text(['docker','run','--rm','--network','none','--user',owner,'--cap-drop','ALL',
                  '--mount',f'type=bind,src={media},dst=/out','--entrypoint','/usr/lib/jellyfin-ffmpeg/ffmpeg',reference,
                  '-nostdin','-hide_banner','-loglevel','error','-f','lavfi','-i','color=c=blue:size=160x90:rate=24',
                  '-t','1','-c:v','libx264','-pix_fmt','yuv420p','/out/'+fixture.name],timeout=60)
    initial_sha = jf.sha256(fixture)
    port = free_port()
    base = f'http://127.0.0.1:{port}'
    password = secrets.token_urlsafe(40)
    checks = []
    active_pair = None

    def api(origin,method,route,*,body=None,token=None,timeout=30,binary=False):
        need(origin == base and active_pair is not None, 'Jellyfin API requires its owned local project')
        container = runtime.rows(active_pair)['jellyfin']['Id']
        headers = {'Authorization':jf.auth_header(token)}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        result = probe(runtime, container, 8096, route, method, headers,
                       None if body is None else json.dumps(body).encode())
        if result['status'] >= 400:
            if result['status'] not in (401,403):
                print(json.dumps({'jellyfin_local_http_status':result['status'],'method':method}), flush=True)
            raise HTTPError(base+route,result['status'],'Synthetic HTTP failure',None,None)
        if binary:
            return result['status'], result['content_type'], result['data']
        return jellyfin_response(result['data']) if result['data'] else None
    jf.request = api

    def prepare(label):
        root = runtime.work/label
        root.mkdir()
        for name in ('config','cache'):
            (root/name).mkdir()
        observed = jellyfin.audit()
        plan = jellyfin.make_plan('container', observed, port)
        mapping = {'kind':'homelab-jellyfin-media-map','contract':jellyfin.CONTRACT,
                   'mounts':[{'source':str(media),'target':'/media/fixture','read_only':True}]}
        spec = jellyfin.compose(plan, root, mapping, os.getuid(), os.getgid())
        spec['networks']['frontend']['internal'] = True
        spec['services']['jellyfin']['restart'] = 'no'
        pair = root/'compose.json','hl-jellyfin-'+label
        write_json(pair[0],spec)
        runtime.register(*pair)
        return root,pair

    def start(pair):
        nonlocal active_pair
        active_pair = pair
        runtime.compose(pair,'up','-d','--pull','never','--no-build',timeout=240)
        runtime.bind_images(pair)
        def ready():
            row = runtime.rows(pair)['jellyfin']
            need(row['State'].get('Health',{}).get('Status')=='healthy','Jellyfin health is starting')
            info = jf.request(base,'GET','/System/Info/Public',timeout=8)
            observed = info.get('Version') if isinstance(info,dict) else None
            need(isinstance(observed,str) and re.fullmatch(r'12\.4(?:\.0){0,2}',observed),
                 'Unexpected Jellyfin runtime version')
            return info
        return eventually(ready,150)

    def playback():
        auth = jf.login(base,password)
        item = jf.find_fixture(base,auth['token'])
        result = jf.direct_play(base,auth['token'],item,fixture)
        need(result['exact'] and result['sha256']==initial_sha,'Jellyfin did not return original bytes')
        refused(lambda: jf.request(base,'GET','/Users/Me'),(401,403))
        return auth

    runtime.mark('jellyfin-baseline-direct-play')
    root, source = prepare('original')
    start(source)
    auth = jf.setup(base,password)
    jf.add_library(base,auth['token'],Path('/media/fixture'))
    jf.wait_library_idle(base,auth['token'])
    playback()
    checks.append('same-image-authenticated-direct-play')
    runtime.mark('jellyfin-built-in-backup')
    manifest = jf.request(base,'POST','/Backup/Create',token=auth['token'],timeout=150,
                          body={'Database':True,'Metadata':True,'Subtitles':True,'Trickplay':True})
    path = PurePosixPath(manifest['Path'])
    if not path.is_absolute():
        path = PurePosixPath('/config/data/backups')/path
    need(path.is_absolute() and path.is_relative_to('/config') and '..' not in path.parts,'Unexpected Jellyfin backup path')
    original_archive = root/'config'/path.relative_to('/config')
    saved = runtime.work/'backup.zip'
    shutil.copyfile(original_archive,saved)
    with zipfile.ZipFile(saved) as archive:
        names = {name.lower() for name in archive.namelist()}
        need(archive.testzip() is None and {'manifest.json','database/users.json','database/baseitems.json'} <= names,
             'Incomplete Jellyfin backup archive')
    backup_sha = jf.sha256(saved)
    runtime.down(source)
    checks.append('built-in-archive-content-verified')
    runtime.mark('jellyfin-independent-original-image-recovery')
    _, target = prepare('restored')
    need(start(target)['StartupWizardCompleted'] is False,'Jellyfin target was not fresh')
    jf.setup(base,secrets.token_urlsafe(40))
    runtime.compose(target,'stop','--timeout','60',timeout=120)
    spec = json.loads(target[0].read_bytes())
    spec['services']['jellyfin']['volumes'].append({'type':'bind','source':str(saved),
                                                 'target':'/restore.zip','read_only':True})
    spec['services']['jellyfin']['command'] = ['--restore-archive','/restore.zip']
    override = target[0].with_name('restore.compose.json')
    write_json(override,spec)
    restore_pair = override,target[1]
    runtime.register(*restore_pair)
    runtime.compose(restore_pair,'up','-d','--pull','never','--no-build',timeout=240)
    active_pair = restore_pair
    def restored_state():
        row = runtime.rows(restore_pair)['jellyfin']
        state = row['State']
        if state['Status']=='exited':
            need(state['ExitCode']==0,'Jellyfin archive restore process failed')
            start(target)
        return playback()
    restored = eventually(restored_state,150)
    need(restored['user_id']==auth['user_id'],'Jellyfin restored user identity changed')
    checks.append('independent-built-in-archive-recovery')
    runtime.compose(target,'stop','--timeout','60',timeout=120)
    start(target)
    playback()
    need(jf.sha256(saved)==backup_sha and jf.sha256(fixture)==initial_sha,'Jellyfin archive or original changed')
    checks.append('recovered-playback-after-normal-restart')
    return checks, {'version':'12.4','publisher_image_unchanged':True,'built_in_archive_sha256':backup_sha,
                    'original_media_sha256':initial_sha,'native_windows_validated_in_batch':False,'gpu_tested':False}


def exercise(runtime,data):
    return browser(runtime,data) if runtime.profile == 'browser' else jellyfin_recovery(runtime,data)
