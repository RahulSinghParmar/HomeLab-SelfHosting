#!/bin/sh
set -eu
source=/etc/apt/sources.list.d/nginx.list
test -f "$source"
# The publisher's reviewed PHP/nginx base uses this exact additional origin.
# Keep its installed web-server binary; refresh only frozen Debian packages.
grep -Eq 'https?://nginx.org/packages/debian([ /]|$)' "$source"
test -z "$(grep -Ev '^[[:space:]]*#' "$source" | grep -E 'https?://' | grep -Ev 'https?://nginx.org/packages/debian([ /]|$)' || true)"
mv "$source" "$source.disabled"
exec /usr/local/bin/freeze-debian-sources
