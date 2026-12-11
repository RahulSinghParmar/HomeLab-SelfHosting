#!/bin/sh
set -eu
snapshot="${DEBIAN_SNAPSHOT:?A reviewed Debian snapshot is required}"
case "$snapshot" in 20261211T000000Z) ;; *) exit 64 ;; esac
. /etc/os-release
case "$VERSION_CODENAME" in bookworm|trixie) ;; *) exit 65 ;; esac
test -f /usr/share/keyrings/debian-archive-keyring.gpg
# Only signed official Debian repositories are used. Expiry checking is relaxed
# for this immutable historical snapshot; signature and TLS checks remain enabled.
rm -f /etc/apt/sources.list /etc/apt/sources.list.d/debian.sources
test -z "$(find /etc/apt/sources.list.d -type f \( -name '*.list' -o -name '*.sources' \) -print)"
cat > /etc/apt/sources.list.d/homelab-snapshot.sources <<EOF
Types: deb
URIs: https://snapshot.debian.org/archive/debian/$snapshot/
Suites: $VERSION_CODENAME $VERSION_CODENAME-updates
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
Check-Valid-Until: no

Types: deb
URIs: https://snapshot.debian.org/archive/debian-security/$snapshot/
Suites: $VERSION_CODENAME-security
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
Check-Valid-Until: no
EOF
