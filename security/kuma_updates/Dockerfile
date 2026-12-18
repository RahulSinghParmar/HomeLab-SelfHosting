ARG BASE
FROM ${BASE}
ARG RUNTIME_USER
USER root
RUN --mount=type=bind,source=.,target=/patch,ro node /patch/install.cjs
USER ${RUNTIME_USER}
