ARG NEXTCLOUD_BASE
FROM ${NEXTCLOUD_BASE}
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends samba \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /srv/synthetic /run/samba \
    && printf 'HomeLab isolated SMB transfer fixture v1\n' > /srv/synthetic/marker.txt \
    && chmod 0755 /srv/synthetic && chmod 0644 /srv/synthetic/marker.txt
RUN printf '[global]\nserver role = standalone server\nmap to guest = Bad User\nserver min protocol = SMB2\nserver max protocol = SMB3\nlog file = /dev/stdout\n[synthetic]\npath = /srv/synthetic\nguest ok = yes\nread only = yes\nforce user = nobody\n' > /etc/samba/smb.conf
ENTRYPOINT ["/usr/sbin/smbd"]
CMD ["--foreground", "--no-process-group", "--debug-stdout"]
