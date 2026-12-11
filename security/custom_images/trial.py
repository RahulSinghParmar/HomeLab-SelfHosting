"""Hosted-only custom-image build, actual-output scan and synthetic recovery trial."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from security.custom_images.builder import Build, policy
from security.custom_images.functional import Functional
from homelab.io import write_private


def main(args):
    build = None
    try:
        build = Build(args.module, args.work_root, args.controller_sha)
        for phase in ('before', 'after'): build.build(phase)
        build.prepare_scanner()
        for phase in ('before', 'after'): build.scan(phase)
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
        failure = {'kind': 'homelab-custom-image-security-failure', 'contract': 'custom-image-security-v1',
                   'controller_commit': args.controller_sha, 'module': args.module, 'stage': build.stage if build else 'initialize-hosted-guard',
                   'error_class': type(error).__name__, 'completed': False, 'production_services_changed': False}
        write_private(args.output, failure)
        print(json.dumps(failure), file=sys.stderr)
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--module', choices=('code-server', 'nextcloud'), required=True)
    parser.add_argument('--controller-sha', required=True)
    parser.add_argument('--work-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try: main(args)
    except Exception: raise SystemExit(2)
