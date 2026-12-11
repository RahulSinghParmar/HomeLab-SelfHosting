ARG NEXTCLOUD_BASE
FROM ${NEXTCLOUD_BASE}
RUN apt-get update && apt-get install -y smbclient libsmbclient-dev \
    && rm -rf /var/lib/apt/lists/*
