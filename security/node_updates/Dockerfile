ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ARG RUNTIME_USER
ARG PROFILE
USER root
RUN --mount=type=bind,source=.,target=/patch,ro \
    node /patch/install.cjs install "$PROFILE"
USER ${RUNTIME_USER}
