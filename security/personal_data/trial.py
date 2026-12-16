"""Hosted-only personal-data scans, candidate compatibility and original/candidate recovery."""
import argparse
import ast
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import traceback
import shutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from homelab.io import write_private
from homelab.config import need
from security.personal_data.policy import DIRECTORIES, TARGET_PATCHES, changed_roles, digest
from security.personal_data.runtime import Runtime
from security.personal_data.functional import Functional, CHECKS


def safe_reason(error):
    messages = set()
    paths = list((ROOT/'security/personal_data').glob('*.py'))+[ROOT/'homelab'/(name+'.py') for name in DIRECTORIES]
    paths += [ROOT/'homelab/privatefs.py', ROOT/'security/custom_images/builder.py']
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                index = 1 if node.func.id == 'need' else 0 if node.func.id in ('RuntimeError','ConfigError') else None
                if index is not None and len(node.args)>index and isinstance(node.args[index], ast.Constant) and isinstance(node.args[index].value,str):
                    messages.add(node.args[index].value)
    if str(error) in messages: return str(error)
    # Browser exceptions can contain URLs, typed values or page text. Retain
    # only fixed diagnostic classes, never the raw message or page contents.
    detail = str(error)
    for marker in ('net::ERR_CONNECTION_REFUSED','net::ERR_CONNECTION_RESET','net::ERR_NAME_NOT_RESOLVED',
                   'sign-in form unavailable','new-page control unavailable','AFFiNE browser sync engine is unavailable',
                   'full-text search did not return the synthetic bookmark'):
        if marker in detail: return marker
    import re
    for path in ('/api/v1/admin/jobs/trigger/reindex','/api/v1/bookmarks/search','/api/v1/bookmarks','/api/v1/assets'):
        match=re.search(r'(GET|POST) '+re.escape(path)+r'(?:\?[^ ]*)? failed ([1-5][0-9]{2})',detail)
        if match:return 'synthetic-api '+match[1]+' '+path+' '+match[2]
    if 'Timeout' in detail or 'timeout' in detail: return 'browser-or-operation-timeout'
    if "Executable doesn't exist" in detail: return 'browser-executable-unavailable'
    return 'detail-withheld'


def main(args):
    runtime = None
    try:
        if args.package_only:
            need(args.profile in TARGET_PATCHES and not (args.baseline_probe or args.functional_probe),
                 'Package-only evidence requires the full Immich or AFFiNE profile')
        runtime = Runtime.__new__(Runtime)
        Runtime.__init__(runtime, args.profile, args.work_root, args.controller_sha,
                         prepare_candidates=not args.baseline_probe, package_only=args.package_only)
        # Controller subprocesses also inherit only the isolated public environment.
        os.environ.clear(); os.environ.update(runtime.env)
        if args.baseline_probe or args.functional_probe:
            need(not (args.baseline_probe and args.functional_probe),'Select only one diagnostic mode')
            checks, details = Functional(runtime).run(probe=args.baseline_probe)
            write_private(args.output, {'kind':'homelab-personal-data-functional-diagnostic' if args.functional_probe else 'homelab-personal-data-baseline-diagnostic','controller_commit':args.controller_sha,
                'profile':args.profile,'status':'diagnostic-only-not-acceptance','checks':checks,'details':details,
                'output_scans_performed':False,'upgrade_recovery_acceptance':False,'production_services_changed':False})
            return
        runtime.initialize_scans(); runtime.prepare_scanner()
        for key in runtime.scan_keys:
            runtime.scan(key)
            write_private(args.output.with_name('personal-'+args.profile+'-'+key+'-sbom.json'), runtime.sboms[key])
        checks, details = Functional(runtime).run()
        need(len(checks)==len(CHECKS) and set(checks)==CHECKS, 'Complete application/database and recovery evidence required')
        changed = ([TARGET_PATCHES[args.profile]['role']] if args.package_only else
                   sorted(role for role in runtime.selected['before']
                          if runtime.images['before-'+role] != runtime.images['after-'+role]))
        record = {'kind':'homelab-personal-data-security','contract':'personal-data-security-v1','profile':args.profile,
            'controller_commit':args.controller_sha,'platform':'linux/amd64','status':'validated-candidate-with-open-security-gates',
            'policy_input':runtime.selected,'scan_time_utc':datetime.now(timezone.utc).isoformat(),'scanner_version':'0.77.0',
            'image_inputs':runtime.image_inputs,'effective_references':runtime.actual,'contexts':{k:runtime.contexts[k] for k in runtime.scan_keys},
            'scans':runtime.scans,'frozen_database_files_sha256':runtime.database,'checks':checks,'details':details,
            'changed_published_roles':changed_roles(runtime.selected),
            'changed_actual_roles':changed,'unchanged_image_revalidation':not changed,
            'production_services_changed':False,'production_data_used':False,'private_configuration_uploaded':False,
            'module_defaults_promoted':False,'stable_production_approval':False,'database_major_upgrade_tested':False,
            'database_migration_interruption_tested':False,'physical_storage_recovery_tested':False,
            'non_amd64_runtime_tested':False,'encrypted_off_host_recovery_tested':False,'licenses_legally_cleared':False}
        if args.package_only:
            record.update(kind='homelab-personal-data-package-security', contract='personal-data-package-security-v1')
            from security.personal_data.verify import verify
            verify(record, runtime.sboms, args.profile, args.controller_sha)
        write_private(args.output, record)
        print(json.dumps({'profile':args.profile,'checks_passed':len(checks),'production_services_changed':False}),flush=True)
    except Exception as error:
        if runtime is not None and hasattr(runtime,'work') and runtime.work.is_dir():
            screenshots=list(runtime.work.glob('**/browser-evidence/error-*.png'))
            if screenshots:
                screenshot=max(screenshots,key=lambda path:path.stat().st_mtime)
                if not screenshot.is_symlink() and screenshot.stat().st_size<20_000_000:
                    shutil.copyfile(screenshot,args.output.with_name('personal-'+args.profile+'-browser.png'))
        failure = {'kind':'homelab-personal-data-security-failure','controller_commit':args.controller_sha,'profile':args.profile,
            'stage':getattr(runtime,'stage','hosted-initialization'),'error_class':type(error).__name__,'reason':safe_reason(error),
            'completed':False,'production_services_changed':False,
            'partial_scans':getattr(runtime,'scans',{}),
            'public_stack':[{'source':str(Path(frame.filename).resolve().relative_to(ROOT)),'function':frame.name,'line':frame.lineno}
                            for frame in traceback.extract_tb(error.__traceback__) if Path(frame.filename).resolve().is_relative_to(ROOT)]}
        write_private(args.output, failure); print(json.dumps({key:value for key,value in failure.items() if key!='partial_scans'}),file=sys.stderr)
        raise SystemExit(2)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile',choices=tuple(DIRECTORIES),required=True)
    parser.add_argument('--controller-sha',required=True)
    parser.add_argument('--work-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--baseline-probe',action='store_true')
    parser.add_argument('--functional-probe',action='store_true')
    parser.add_argument('--package-only',action='store_true')
    main(parser.parse_args())
