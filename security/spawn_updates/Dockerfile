ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ARG PROFILE
ARG RUNTIME_USER
USER root
RUN --mount=type=bind,source=.,target=/patch,ro node /patch/patch.cjs install "$PROFILE"
USER ${RUNTIME_USER}
