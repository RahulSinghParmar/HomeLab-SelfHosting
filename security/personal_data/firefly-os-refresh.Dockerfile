ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
ARG RUNTIME_USER=0
ARG DEBIAN_SNAPSHOT=20261211T000000Z
COPY --chmod=0755 freeze-debian-sources.sh /usr/local/bin/freeze-debian-sources
COPY --chmod=0755 prepare-snapshot.sh /usr/local/bin/prepare-homelab-snapshot
RUN set -eu; \
    sha256sum "$(command -v php)" "$(command -v nginx)" > /tmp/web-binaries.sha256; \
    prepare-homelab-snapshot; apt-get update; \
    apt-get upgrade -y --no-install-recommends --no-remove; \
    sha256sum --check /tmp/web-binaries.sha256; \
    apt-get clean; rm -rf /var/lib/apt/lists/*; rm /tmp/web-binaries.sha256
USER ${RUNTIME_USER}
