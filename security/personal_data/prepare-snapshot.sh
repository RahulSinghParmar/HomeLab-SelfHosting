#!/bin/sh
set -eu
case "${ALLOW_PGDG_DISABLE:-0}" in 0|1) ;; *) exit 64 ;; esac
if [ "${ALLOW_PGDG_DISABLE:-0}" = 1 ]; then
  for source in /etc/apt/sources.list.d/pgdg.list /etc/apt/sources.list.d/pgdg.sources; do
    if [ -f "$source" ]; then
      # The PG major/extension binaries stay installed. Only the reviewed PGDG
      # origin is disabled so frozen Debian security updates cannot change it.
      grep -Eq 'https?://apt.postgresql.org/pub/repos/apt' "$source"
      test -z "$(grep -Ev '^[[:space:]]*#' "$source" | grep -E 'https?://' | grep -Ev 'https?://apt.postgresql.org/pub/repos/apt([ /]|$)' || true)"
      mv "$source" "$source.disabled"
    fi
  done
fi
exec /usr/local/bin/freeze-debian-sources
