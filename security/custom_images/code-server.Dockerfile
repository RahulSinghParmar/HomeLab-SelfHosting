ARG CODE_SERVER_BASE=ghcr.io/coder/code-server:4.150.0@sha256:7d9dc40e24bc3629179e3faf6902b3878b2947897e1c0ffa57e4f9b4fe201ceb
FROM ${CODE_SERVER_BASE}

USER root

ARG TARGETARCH
ARG CODE_SERVER_VERSION=4.150.0
ARG CODE_SERVER_PLATFORM_DIGEST=unreviewed
ARG NODE_VERSION=24.24.0
ARG NODE_ARCHIVE_SHA256=unreviewed
ARG NODE_SHA256_AMD64=e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17
ARG NODE_SHA256_ARM64=1d72b6c0f94bed300f455af7a57c373b1b899cf6768c51176b336a200db5de31

ARG DEBIAN_FRONTEND=noninteractive
ARG DEBIAN_SNAPSHOT=20261211T000000Z
COPY --chmod=0755 freeze-debian-sources.sh /usr/local/bin/freeze-debian-sources

RUN set -eux; \
    actual="$(code-server --version 2>&1 \
        | sed -n '/^[0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*/{s/ .*//;p;q;}')"; \
    test "$actual" = "$CODE_SERVER_VERSION"

RUN freeze-debian-sources \
    && apt-get update \
    && apt-get upgrade -y --no-install-recommends --no-remove \
    && apt-get install -y --no-install-recommends \
        build-essential cargo clang cmake composer default-jdk-headless \
        fd-find fzf g++ gcc gdb gh git-lfs golang-go jq lldb make \
        mariadb-client maven ninja-build php-cli pipx pkg-config \
        postgresql-client python-is-python3 python3 python3-pip python3-venv \
        redis-tools ripgrep ruby-full rustc shellcheck sqlite3 tmux tree \
        unzip xz-utils zip \
    && ln -sf /usr/bin/fdfind /usr/local/bin/fd \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN set -eux; \
    case "$TARGETARCH" in \
      amd64) node_arch=x64; node_sha="$NODE_SHA256_AMD64" ;; \
      arm64) node_arch=arm64; node_sha="$NODE_SHA256_ARM64" ;; \
      *) echo "Unsupported TARGETARCH: $TARGETARCH" >&2; exit 64 ;; \
    esac; \
    archive="node-v${NODE_VERSION}-linux-${node_arch}.tar.xz"; \
    curl -fsSLO "https://nodejs.org/dist/v${NODE_VERSION}/${archive}"; \
    echo "${node_sha}  ${archive}" | sha256sum --check --strict; \
    tar -xJf "$archive" -C /usr/local --strip-components=1 --no-same-owner; \
    rm "$archive"; \
    test "$(node --version)" = "v${NODE_VERSION}"

COPY --chmod=0755 install-extensions.sh /usr/local/bin/install-code-extensions
COPY --chmod=0755 start-code-server.sh /usr/local/bin/homelab-code-server
COPY extensions.txt /opt/homelab/extensions.txt
COPY settings.json /opt/homelab/settings.json
RUN python3 -c 'import json; p="/opt/homelab/settings.json"; v=json.load(open(p)); v.update({"extensions.autoUpdate":False,"extensions.autoCheckUpdates":False}); open(p,"w").write(json.dumps(v,indent=2)+"\n")'

RUN mkdir -p /opt/homelab/extensions \
        /home/coder/.config /home/coder/.local /home/coder/.secure \
        /home/coder/project \
    && chown -R coder:coder /opt/homelab /home/coder/.config \
        /home/coder/.local /home/coder/.secure /home/coder/project \
    && chmod 0700 /home/coder/.secure

USER coder
RUN install-code-extensions /opt/homelab/extensions.txt /opt/homelab/extensions \
    && rm -f /home/coder/.config/code-server/config.yaml

WORKDIR /home/coder/project
LABEL org.homelab.code-server.version="${CODE_SERVER_VERSION}" \
      org.homelab.code-server.platform-digest="${CODE_SERVER_PLATFORM_DIGEST}" \
      org.homelab.node.version="${NODE_VERSION}" \
      org.homelab.node.archive-sha256="${NODE_ARCHIVE_SHA256}"
ENTRYPOINT ["/usr/local/bin/homelab-code-server"]
CMD ["--config", "/home/coder/.config/code-server/config.yaml", "/home/coder/project"]
