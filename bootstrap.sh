#!/bin/sh
# Thin launcher only. Uses an existing interpreter; no package or system changes.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "${HOMELAB_PYTHON+x}" = x ]; then
    if [ -n "$HOMELAB_PYTHON" ] && command -v "$HOMELAB_PYTHON" >/dev/null 2>&1 &&
        "$HOMELAB_PYTHON" -I -B -c 'import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)' >/dev/null 2>&1; then
        exec "$HOMELAB_PYTHON" -I -B "$script_dir/homelab_cli.py" "$@"
    fi
    printf '%s\n' 'HOMELAB_PYTHON must select one executable running Python 3.12 or newer.' >&2
    exit 2
fi
for candidate in python3 python python3.14 python3.13 python3.12; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -I -B -c 'import sys; sys.exit(0 if sys.version_info >= (3,12) else 1)' >/dev/null 2>&1; then
        exec "$candidate" -I -B "$script_dir/homelab_cli.py" "$@"
    fi
done
printf '%s\n' 'Python 3.12 or newer was not found. Install Python manually and rerun.' >&2
exit 2
