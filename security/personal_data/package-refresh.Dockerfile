ARG BASE_IMAGE
FROM ${BASE_IMAGE}
USER root
ARG RUNTIME_USER
ARG DEBIAN_SUITE
ARG PATCH_PACKAGE
ARG PATCH_VERSION
RUN --mount=type=bind,source=archive,target=/debian-security set -eu; \
    . /etc/os-release; \
    test "$ID" = debian; \
    test "$VERSION_CODENAME" = "$DEBIAN_SUITE"; \
    test -f /usr/share/keyrings/debian-archive-keyring.gpg; \
    temp="$(mktemp -d)"; \
    chmod 0755 "$temp"; \
    mkdir "$temp/lists"; \
    printf '%s\n' 'Types: deb' \
        'URIs: file:/debian-security' \
        "Suites: $DEBIAN_SUITE-security" 'Components: main' \
        'Architectures: amd64' 'By-Hash: no' \
        'Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg' \
        'Check-Valid-Until: no' > "$temp/security.sources"; \
    apt_security() { \
        apt-get -o Dir::Etc::sourcelist="$temp/security.sources" \
                -o Dir::Etc::sourceparts=- -o Dir::State::Lists="$temp/lists" \
                -o Acquire::Languages=none -o APT::Update::Error-Mode=any "$@"; \
    }; \
    installed="$(dpkg-query -W -f='${Version}' "$PATCH_PACKAGE")"; \
    dpkg --compare-versions "$installed" lt "$PATCH_VERSION"; \
    apt_security update; \
    DEBIAN_FRONTEND=noninteractive apt_security install -y --only-upgrade \
        --no-install-recommends --no-remove "$PATCH_PACKAGE=$PATCH_VERSION"; \
    test "$(dpkg-query -W -f='${Version}' "$PATCH_PACKAGE")" = "$PATCH_VERSION"; \
    apt-get clean; \
    rm -rf "$temp"
USER ${RUNTIME_USER}
