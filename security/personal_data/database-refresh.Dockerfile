ARG GOSU_BUILD_IMAGE
ARG BASE_IMAGE
FROM ${GOSU_BUILD_IMAGE} AS helper
ARG GOSU_SOURCE_URL
ARG GOSU_SOURCE_SHA256
ARG GOSU_VERSION
ENV GOTOOLCHAIN=local CGO_ENABLED=0
WORKDIR /src
RUN curl -fsSL "$GOSU_SOURCE_URL" -o /tmp/gosu.tar.gz \
    && echo "$GOSU_SOURCE_SHA256  /tmp/gosu.tar.gz" | sha256sum --check --strict \
    && tar -xzf /tmp/gosu.tar.gz --strip-components=1 --no-same-owner \
    && go mod verify \
    && go build -mod=readonly -trimpath -ldflags='-s -w' -o /out/gosu . \
    && /out/gosu --version | grep -F "$GOSU_VERSION" \
    && go version -m /out/gosu | grep -F go1.27.5

FROM ${BASE_IMAGE}
USER root
ARG RUNTIME_USER=0
ARG DEBIAN_SNAPSHOT=20261211T000000Z
ARG OS_REFRESH=0
ARG ALLOW_PGDG_DISABLE=0
ARG EXPECTED_POSTGRES_MAJOR=none
COPY --chmod=0755 freeze-debian-sources.sh /usr/local/bin/freeze-debian-sources
COPY --chmod=0755 prepare-snapshot.sh /usr/local/bin/prepare-homelab-snapshot
RUN set -eu; \
    test "$(command -v gosu)" = /usr/local/bin/gosu; \
    if [ "$EXPECTED_POSTGRES_MAJOR" != none ]; then \
      test "$PG_MAJOR" = "$EXPECTED_POSTGRES_MAJOR"; \
      postgres --version > /tmp/postgres-before.txt; \
      library="/usr/lib/postgresql/$PG_MAJOR/lib"; \
      if [ ! -d "$library" ]; then library=/usr/local/lib/postgresql; fi; \
      test -d "$library"; \
      find "$library" -maxdepth 1 -type f \
        \( -name 'vector*.so' -o -name 'vchord*.so' \) \
        -exec sha256sum '{}' \; > /tmp/extensions-before.sha256; \
    fi; \
    if [ "$OS_REFRESH" = 1 ]; then \
      prepare-homelab-snapshot; apt-get update; \
      apt-get upgrade -y --no-install-recommends --no-remove; \
      apt-get clean; rm -rf /var/lib/apt/lists/*; \
    else test "$OS_REFRESH" = 0; fi; \
    if [ "$EXPECTED_POSTGRES_MAJOR" != none ]; then \
      postgres --version > /tmp/postgres-after.txt; \
      cmp /tmp/postgres-before.txt /tmp/postgres-after.txt; \
      if [ -s /tmp/extensions-before.sha256 ]; then sha256sum --check /tmp/extensions-before.sha256; fi; \
      rm /tmp/postgres-before.txt /tmp/postgres-after.txt /tmp/extensions-before.sha256; \
    fi
COPY --from=helper --chmod=0755 /out/gosu /usr/local/bin/gosu
COPY --from=helper /src/LICENSE /usr/local/share/licenses/gosu/LICENSE
RUN gosu --version && gosu nobody /bin/true
USER ${RUNTIME_USER}
