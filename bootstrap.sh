#!/bin/sh
# Thin launcher only. Uses an existing interpreter; no package or system changes.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
supports_python() {
    homelab_python_probe=$("$1" -I -B -c 'import sys; print("homelab-python-ok" if sys.version_info >= (3,12) else "unsupported")' 2>/dev/null) || return 1
    [ "$homelab_python_probe" = 'homelab-python-ok' ]
}
if [ "${HOMELAB_PYTHON+x}" = x ]; then
    if [ -n "$HOMELAB_PYTHON" ] && command -v "$HOMELAB_PYTHON" >/dev/null 2>&1 &&
        supports_python "$HOMELAB_PYTHON"; then
        exec "$HOMELAB_PYTHON" -I -B "$script_dir/homelab_cli.py" "$@"
    fi
    printf '%s\n' 'HOMELAB_PYTHON must select one executable running Python 3.12 or newer.' >&2
    exit 2
fi
for candidate in python3 python python3.14 python3.13 python3.12; do
    if command -v "$candidate" >/dev/null 2>&1 && supports_python "$candidate"; then
        exec "$candidate" -I -B "$script_dir/homelab_cli.py" "$@"
    fi
done
printf '%s\n' 'Python 3.12 or newer was not found. Install Python manually and rerun.' >&2
exit 2
