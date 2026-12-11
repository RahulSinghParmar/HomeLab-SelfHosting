ARG NEXTCLOUD_BASE
FROM ${NEXTCLOUD_BASE}
ARG DEBIAN_FRONTEND=noninteractive
ARG DEBIAN_SNAPSHOT=20261211T000000Z
ARG NEXTCLOUD_EXPECTED_VERSION=34.0.7
COPY --chmod=0755 freeze-debian-sources.sh /usr/local/bin/freeze-debian-sources
RUN freeze-debian-sources \
    && apt-get update \
    && apt-get upgrade -y --no-install-recommends --no-remove \
    && apt-get install -y --no-install-recommends smbclient \
    && apt-get clean && rm -rf /var/lib/apt/lists/*
RUN php -r 'require "/usr/src/nextcloud/version.php"; exit($OC_VersionString === $argv[1] ? 0 : 1);' "$NEXTCLOUD_EXPECTED_VERSION"
RUN dpkg --compare-versions "$(dpkg-query -W -f='${Version}' apache2)" ge '2.4.72-1~deb13u1'
LABEL org.homelab.custom-profile="nextcloud-smb" \
      org.homelab.nextcloud.version="${NEXTCLOUD_EXPECTED_VERSION}" \
      org.homelab.debian.snapshot="${DEBIAN_SNAPSHOT}"
