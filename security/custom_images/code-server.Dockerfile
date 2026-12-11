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
ARG GO_VERSION=1.27.5
ARG GO_SHA256_AMD64=174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91
ARG GO_SHA256_ARM64=6646f0fca41f88090aef3ebbfc2b93a80b33c329f16f8a140302809eea0ebbdb
ARG GH_VERSION=2.107.0
ARG GH_SHA256_AMD64=3ff57ee1d323cf8ccb836f8fa4e59b9490aec0ebf596478e90f2ddd796bbb270
ARG GH_SHA256_ARM64=2aa49071b5cc4665ae6f3af7d513f874fa9a648daf0aa4107f0630444ffbca1f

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
        fd-find fzf g++ gcc gdb git-lfs jq lldb make \
        mariadb-client maven ninja-build php-cli pipx pkg-config \
        postgresql-client python-is-python3 python3 python3-pip python3-venv \
        redis-tools ripgrep ruby-full rustc shellcheck sqlite3 tmux tree \
        unzip xz-utils zip \
    && ln -sf /usr/bin/fdfind /usr/local/bin/fd \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# The fixed UID 1000 entrypoint never calls the publisher's setuid UID helper.
RUN rm -f /usr/local/bin/fixuid /etc/fixuid/config.yml /etc/sudoers.d/nopasswd \
    && test ! -e /usr/local/bin/fixuid

RUN set -eux; \
    case "$TARGETARCH" in \
      amd64) go_sha="$GO_SHA256_AMD64"; gh_sha="$GH_SHA256_AMD64" ;; \
      arm64) go_sha="$GO_SHA256_ARM64"; gh_sha="$GH_SHA256_ARM64" ;; \
      *) exit 64 ;; \
    esac; \
    go_archive="go${GO_VERSION}.linux-${TARGETARCH}.tar.gz"; \
    gh_archive="gh_${GH_VERSION}_linux_${TARGETARCH}.tar.gz"; \
    curl -fsSL "https://go.dev/dl/${go_archive}" -o "/tmp/${go_archive}"; \
    curl -fsSL "https://github.com/cli/cli/releases/download/v${GH_VERSION}/${gh_archive}" -o "/tmp/${gh_archive}"; \
    printf '%s  %s\n' "$go_sha" "/tmp/$go_archive" "$gh_sha" "/tmp/$gh_archive" | sha256sum --check --strict; \
    test ! -e /usr/local/go; \
    tar -xzf "/tmp/${go_archive}" -C /usr/local --no-same-owner; \
    mkdir /tmp/homelab-gh; \
    tar -xzf "/tmp/${gh_archive}" -C /tmp/homelab-gh --strip-components=1 --no-same-owner; \
    install -m 0755 /tmp/homelab-gh/bin/gh /usr/local/bin/gh; \
    cp -R /tmp/homelab-gh/share/man/. /usr/local/share/man/; \
    rm -rf "/tmp/${go_archive}" "/tmp/${gh_archive}" /tmp/homelab-gh; \
    test "$(/usr/local/go/bin/go version | cut -d ' ' -f 3)" = "go${GO_VERSION}"; \
    test "$(gh --version | head -n 1 | cut -d ' ' -f 3)" = "$GH_VERSION"
ENV PATH="/usr/local/go/bin:${PATH}"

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
