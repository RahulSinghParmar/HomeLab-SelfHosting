"""Hosted-only custom-image build, actual-output scan and synthetic recovery trial."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
import traceback
import shutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from security.custom_images.builder import Build, policy, safe_reason
from security.custom_images.functional import Functional
from homelab.io import write_private


def main(args):
    build = None
    try:
        build = Build(args.module, args.work_root, args.controller_sha)
        if args.baseline_probe:
            build.build('before')
            Functional(build).baseline_probe()
            write_private(args.output, {'kind': 'homelab-custom-image-baseline-diagnostic',
                          'controller_commit': args.controller_sha, 'module': args.module,
                          'status': 'diagnostic-only-not-acceptance', 'upgrade_tested': False,
                          'recovery_tested': False, 'output_scans_performed': False, 'production_services_changed': False})
            return
        for phase in ('before', 'after'): build.build(phase)
        build.prepare_scanner()
        for phase in ('before', 'after'):
            build.scan(phase)
            write_private(args.output.with_name('custom-'+args.module+'-'+phase+'-sbom.json'), build.sboms[phase])
        checks, details = Functional(build).run()
        report = build.report(checks, details)
        before, after = (build.scans[phase]['vulnerability_counts'] for phase in ('before', 'after'))
        report['security_counts_improved'] = after['CRITICAL'] <= before['CRITICAL'] and after['HIGH'] < before['HIGH']
        write_private(args.output, report)
        for phase, sbom in build.sboms.items():
            write_private(args.output.with_name('custom-'+args.module+'-'+phase+'-sbom.json'), sbom)
        print(json.dumps({'module': args.module, 'checks_passed': len(checks),
                          'before': before, 'after': after, 'production_services_changed': False}))
    except Exception as error:
        screenshot = build.work/'browser-evidence/browser.png' if build else None
        if screenshot is not None and screenshot.is_file():
            shutil.copyfile(screenshot, args.output.with_name('custom-'+args.module+'-browser.png'))
        failure = {'kind': 'homelab-custom-image-security-failure', 'contract': 'custom-image-security-v1',
                   'controller_commit': args.controller_sha, 'module': args.module, 'stage': build.stage if build else 'initialize-hosted-guard',
                   'error_class': type(error).__name__, 'reason': safe_reason(error), 'completed': False, 'production_services_changed': False,
                   'partial_scans': build.scans if build else {}, 'contexts': build.contexts if build else {},
                   'synthetic_service_states': getattr(build, 'failure_diagnostics', []) if build else [],
                   'public_stack': [{'source': str(Path(frame.filename).resolve().relative_to(ROOT)), 'function': frame.name, 'line': frame.lineno}
                                    for frame in traceback.extract_tb(error.__traceback__) if Path(frame.filename).resolve().is_relative_to(ROOT)]}
        write_private(args.output, failure)
        print(json.dumps(failure), file=sys.stderr)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--module', choices=('code-server', 'nextcloud'), required=True)
    parser.add_argument('--controller-sha', required=True)
    parser.add_argument('--work-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline-probe', action='store_true')
    args = parser.parse_args()
    try: main(args)
    except Exception: raise SystemExit(2)
