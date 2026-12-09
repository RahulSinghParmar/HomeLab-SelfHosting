"""Owned synthetic crash/restore faults on disposable hosted Linux amd64 only."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
POLICY = json.loads((ROOT / 'modules/portability/readiness.json').read_text())
STAGE = 'initialize'


class TrialError(ValueError): pass


def require(value, message):
    if not value: raise TrialError(message)


def command(arguments, *, timeout=120):
    return subprocess.run([str(arg) for arg in arguments], stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=timeout, check=False)


def attach_release(path, controller_sha):
    require(sys.platform == 'linux' and os.environ.get('GITHUB_ACTIONS') == 'true'
            and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted', 'Disposable hosted Linux required')
    current = command(['git','-C',ROOT,'rev-parse','HEAD'])
    clean = command(['git','-C',ROOT,'status','--porcelain','--untracked-files=no'])
    require(current.returncode == 0 and current.stdout.decode().strip() == controller_sha
            and clean.returncode == 0 and not clean.stdout, 'Exact clean controller source required')
    path = path.resolve()
    release = command(['git','-C',path,'rev-parse','HEAD'])
    state = command(['git','-C',path,'status','--porcelain','--untracked-files=no'])
    require(release.returncode == 0 and release.stdout.decode().strip() == POLICY['application_source']['commit']
            and state.returncode == 0 and not state.stdout, 'Immutable application source required')
    sys.path.insert(0,str(path))
    import homelab
    from homelab.doctor import host_architecture
    require(Path(homelab.__file__).resolve().parent == path/'homelab' and host_architecture() == 'amd64', 'Wrong application import or architecture')
    require(hashlib.sha256((path/'modules/paperless-ngx/images.json').read_bytes()).hexdigest() == POLICY['image_manifest_sha256'], 'Image policy drift')


def run(args):
    global STAGE
    from homelab import paperless
    from homelab.config import ConfigError
    from homelab.io import write_private
    from homelab.privatefs import atomic_json, create_private_directory, read_private, safe_path
    root = safe_path(args.work_root)
    require(not root.exists() and root.parent.is_dir(), 'Use a new private trial root')
    create_private_directory(root)
    checks = {}
    def check(name, value):
        global STAGE
        STAGE = name
        require(value, 'Failure check did not pass: '+name)
        checks[name] = True
        print(json.dumps({'check':name,'passed':True}),flush=True)
    def refusal(name, operation):
        try: operation()
        except (ConfigError, FileNotFoundError): check(name, True)
        else: check(name, False)
    runtime = paperless.local_runtime()
    source = paperless.make_plan(root/'source',18014,runtime)
    STAGE = 'start-synthetic-source'
    paperless.operate(source,'up',source['plan_id'])
    paperless.exercise(source,source['plan_id'])
    expected = paperless.content_inventory(source)
    check('healthy_nonempty_baseline',expected['documents'] > 0)
    check('immutable_source',True)
    backup = root/'consistent-backup'
    paperless.backup(source,backup,source['plan_id'])
    manifest = paperless.verify_backup(backup)
    check('backup_verified',manifest['inventory'] == expected)

    STAGE = 'backup-fault-guards'
    corrupt = root/'corrupt-backup'
    shutil.copytree(backup,corrupt)
    dump = corrupt/'paperless-postgres.dump'
    with dump.open('ab') as stream: stream.write(b'phase9 synthetic corruption')
    damaged_hash = hashlib.sha256(dump.read_bytes()).digest()
    refused_target = root/'must-not-be-created'
    refusal('corrupt_dump_refused',lambda:paperless.make_plan(refused_target,18017,runtime,corrupt))
    check('corrupt_file_preserved',not refused_target.exists() and hashlib.sha256(dump.read_bytes()).digest() == damaged_hash)
    mismatch = root/'mismatched-backup'
    shutil.copytree(backup,mismatch)
    changed = read_private(mismatch/'manifest.json')
    changed['images']['paperless'] = 'example.invalid/unsupported@sha256:'+'f'*64
    atomic_json(mismatch/'manifest.json',changed,replace=True)
    refusal('mismatched_images_refused',lambda:paperless.make_plan(root/'wrong-image-target',18017,runtime,mismatch))
    refusal('missing_backup_refused',lambda:paperless.make_plan(root/'missing-backup-target',18017,runtime,root/'absent-backup'))
    occupied = root/'occupied-target'
    create_private_directory(occupied)
    sentinel = occupied/'owner-content.json'
    atomic_json(sentinel,{'text':'Synthetic owner content must survive refusal'})
    sentinel_hash = hashlib.sha256(sentinel.read_bytes()).digest()
    occupied_plan = paperless.make_plan(occupied,18017,runtime,backup)
    refusal('occupied_target_refused',lambda:paperless.operate(occupied_plan,'up',occupied_plan['plan_id']))
    require(hashlib.sha256(sentinel.read_bytes()).digest() == sentinel_hash
            and not paperless.inventory(occupied_plan,None)['containers'], 'Occupied target changed or resources were created')

    STAGE = 'owned-process-crash'
    context = runtime['context']
    prefix = ['docker','--context',context]
    def owned(plan):
        state = paperless.state_read(plan)
        return paperless.inventory(plan,state['owner'])
    resources = owned(source)
    check('ownership_verified',set(resources['containers']) == {'broker','database','paperless'})
    database = resources['containers']['database']['Id']
    source_volumes = {item['Name'] for item in resources['volumes']}
    psql = ['psql','-U','paperless','-d','paperless','-At','-v','ON_ERROR_STOP=1','-c']
    def query(sql):
        result = command([*prefix,'exec',database,*psql,sql])
        require(result.returncode == 0,'Synthetic database query failed')
        return result.stdout.decode().strip()
    check('postgres_durability_enabled',query('SHOW fsync; SHOW synchronous_commit; SHOW full_page_writes;').splitlines() == ['on','on','on'])
    query("CREATE TABLE homelab_phase9_probe(id integer PRIMARY KEY, note text NOT NULL); INSERT INTO homelab_phase9_probe VALUES(1,'committed-before-crash');")
    transaction = [*prefix,'exec','-e','PGAPPNAME=homelab-phase9-interrupt',database,*psql,
                   "BEGIN; INSERT INTO homelab_phase9_probe VALUES(2,'uncommitted'); SELECT pg_sleep(90); COMMIT;"]
    child = subprocess.Popen(transaction,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    def kill_owned(plan, role):
        global STAGE
        STAGE = role+'-crash-and-restart'
        cid = owned(plan)['containers'][role]['Id']
        start = str(int(time.time())-1)
        killed = command([*prefix,'kill','--signal','KILL',cid])
        require(killed.returncode == 0,'Owned synthetic container kill failed')
        # Other services intentionally remain live during this fault. Do not run
        # whole-stack provisioning against their occupied application port.
        require(owned(plan)['containers'][role]['Id'] == cid,'Owned container identity changed after crash')
        restarted = command([*prefix,'start',cid])
        require(restarted.returncode == 0,'Owned synthetic container restart failed')
        paperless.wait_health(plan,paperless.SERVICES)
        events = command([*prefix,'events','--since',start,'--until',str(int(time.time())+1),
                          '--filter','container='+cid,'--format','{{json .}}'],timeout=20)
        require(events.returncode == 0,'Crash event evidence unavailable')
        rows = [json.loads(line) for line in events.stdout.splitlines() if line]
        return any(row.get('Action') == 'die' and row.get('Actor',{}).get('Attributes',{}).get('exitCode') == '137' for row in rows)
    try:
        deadline = time.monotonic()+20
        staged = False
        while time.monotonic() < deadline and child.poll() is None:
            if query("SELECT count(*) FROM pg_stat_activity WHERE application_name='homelab-phase9-interrupt' AND wait_event='PgSleep';") == '1':
                staged = True; break
            time.sleep(.5)
        require(staged,'Uncommitted database transaction was not staged')
        check('database_sigkill_observed',kill_owned(source,'database'))
        child.communicate(timeout=15)
        require(child.returncode != 0,'Database transaction unexpectedly completed')
    finally:
        if child.poll() is None:
            child.kill(); child.communicate(timeout=10)
    logs = command([*prefix,'logs',database])
    check('postgres_crash_recovery_observed',b'automatic recovery in progress' in (logs.stdout+logs.stderr).lower())
    check('committed_transaction_preserved',query('SELECT count(*) FROM homelab_phase9_probe WHERE id=1;') == '1')
    check('uncommitted_transaction_lost',query('SELECT count(*) FROM homelab_phase9_probe WHERE id=2;') == '0')
    check('document_preserved_after_crash',paperless.content_inventory(source) == expected)
    check('application_sigkill_observed',kill_owned(source,'paperless'))
    check('application_recovered_after_crash',paperless.content_inventory(source) == expected)
    paperless.operate(source,'stop',source['plan_id'])

    STAGE = 'interrupted-restore-orchestration'
    interrupted = paperless.make_plan(root/'interrupted-restore',18015,runtime,backup)
    interrupted_plan = root/'interrupted-plan.json'
    write_private(interrupted_plan,interrupted)
    child_result = command([sys.executable,'-I','-B',Path(__file__).resolve(),'restore-child',
                            '--release-root',args.release_root,'--controller-sha',args.controller_sha,'--plan',interrupted_plan],timeout=600)
    require(child_result.returncode == 74,'Child did not exit before the import checkpoint')
    partial_state = paperless.state_read(interrupted)
    check('interrupted_restore_recorded',partial_state['status'] == 'restoring')
    refusal('interrupted_restore_resume_refused',lambda:paperless.operate(interrupted,'up',interrupted['plan_id']))
    require(paperless.state_read(interrupted) == partial_state,'Refusal changed partial restore state')
    # Quarantined resources remain owned and are never resumed/adopted. Only stop
    # their validated disposable project; preserve its files and named volumes.
    owned(interrupted)
    stopped = command([*prefix,*paperless.compose_args(interrupted),'stop','--timeout','60'],timeout=120)
    require(stopped.returncode == 0,'Could not stop owned quarantined project')

    STAGE = 'fresh-root-semantic-restore'
    restored = paperless.make_plan(root/'fresh-restore',18016,runtime,backup)
    paperless.operate(restored,'up',restored['plan_id'])
    check('fresh_root_restore_verified',paperless.content_inventory(restored) == expected)
    restored_volumes = {item['Name'] for item in owned(restored)['volumes']}
    check('restored_volumes_distinct',bool(restored_volumes) and not source_volumes.intersection(restored_volumes))
    paperless.operate(restored,'stop',restored['plan_id'])
    paperless.operate(restored,'up',restored['plan_id'])
    check('recovered_restart_verified',paperless.content_inventory(restored) == expected)
    paperless.operate(restored,'stop',restored['plan_id'])
    paperless.operate(restored,'remove',restored['plan_id'])
    paperless.operate(source,'remove',source['plan_id'])
    proof = {'kind':'homelab-failure-recovery-proof','contract':POLICY['contract'],'controller_commit':args.controller_sha,
             'application_source':POLICY['application_source'],'image_manifest_sha256':POLICY['image_manifest_sha256'],
             'target':'linux-amd64','checks':checks,'documents':expected['documents'],
             'fixture_sha256':hashlib.sha256(paperless.synthetic_pdf()).hexdigest(),
             'elapsed_seconds':round(time.monotonic()-args.started,3),'synthetic_only':True,'production_data_used':False,
             'physical_power_loss_tested':False,'database_upgrade_interruption_tested':False,
             'same_runner_independent_root':True,'phase9_complete':False}
    write_private(args.output,proof)
    return proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('run','restore-child'))
    parser.add_argument('--release-root',type=Path,required=True)
    parser.add_argument('--controller-sha',required=True)
    for name in ('work-root','output','plan'): parser.add_argument('--'+name,type=Path)
    args = parser.parse_args(); args.started = time.monotonic()
    try:
        attach_release(args.release_root,args.controller_sha)
        if args.action == 'restore-child':
            from homelab import paperless
            from homelab.privatefs import read_private
            plan = read_private(args.plan)
            def interrupt(_): os._exit(74)
            paperless.import_recovery = interrupt # Inject failure before import, not a mock successful restore.
            paperless.operate(plan,'up',plan['plan_id'])
            raise TrialError('Restore interruption hook was not reached')
        proof = run(args)
        print(json.dumps({'passed':True,'checks':len(proof['checks']),'documents':proof['documents']}),flush=True)
        return 0
    except Exception as error:
        print(json.dumps({'passed':False,'stage':STAGE,'error_class':type(error).__name__,
                          'reason':str(error) if isinstance(error,TrialError) else 'Isolated failure trial could not complete'}),file=sys.stderr)
        return 2


if __name__ == '__main__': raise SystemExit(main())
