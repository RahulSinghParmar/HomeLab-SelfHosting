"""Print the offline reconciliation, excluding per-role detail by default."""
import argparse
import json
import sys

from . import reconcile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--roles', action='store_true', help='Include all 40 historical and replacement role records')
    args = parser.parse_args()
    try:
        report = reconcile()
    except (KeyError, OSError, TypeError, ValueError):
        print('Candidate evidence is missing, changed or inconsistent.', file=sys.stderr)
        return 1
    if not args.roles:
        del report['roles']
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
