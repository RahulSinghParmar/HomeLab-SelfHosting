ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
ARG RUNTIME_USER=0
ARG DEBIAN_SNAPSHOT=20261211T000000Z
COPY --chmod=0755 freeze-debian-sources.sh /usr/local/bin/freeze-debian-sources
RUN set -eu; \
    origin=/etc/apt/sources.list.d/cloudflared.list; \
    test "$(cat "$origin")" = 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared bookworm main'; \
    sha256sum "$(command -v cloudflared)" "$(command -v node)" > /tmp/retained-binaries.sha256; \
    mv "$origin" "$origin.disabled"; \
    freeze-debian-sources; \
    apt-get update; \
    apt-get upgrade -y --no-install-recommends --no-remove; \
    sha256sum --check /tmp/retained-binaries.sha256; \
    mv "$origin.disabled" "$origin"; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/* /tmp/retained-binaries.sha256
USER ${RUNTIME_USER}
