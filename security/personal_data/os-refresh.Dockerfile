ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
ARG RUNTIME_USER=0
ARG DEBIAN_SNAPSHOT=20261211T000000Z
ARG ALLOW_PGDG_DISABLE=0
COPY --chmod=0755 freeze-debian-sources.sh /usr/local/bin/freeze-debian-sources
COPY --chmod=0755 prepare-snapshot.sh /usr/local/bin/prepare-homelab-snapshot
RUN prepare-homelab-snapshot \
    && apt-get update \
    && apt-get upgrade -y --no-install-recommends --no-remove \
    && apt-get clean && rm -rf /var/lib/apt/lists/*
USER ${RUNTIME_USER}
