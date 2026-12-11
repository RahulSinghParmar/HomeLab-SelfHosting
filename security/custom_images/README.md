# Isolated custom-image security candidates

These experimental profiles build actual custom outputs and test synthetic upgrades/recovery on disposable GitHub-hosted Linux amd64. They are separate from application module defaults and never adopt or change a running server. Candidate promotion and stable production approval remain disabled.

See the [dated findings, verified checks and evidence custody](../../docs/validation/custom-image-security.md) before selecting a candidate. The independent `verify.py` consumer refuses baseline diagnostics, mixed sources, incomplete recovery and base-only scan substitutes.

The Nextcloud baseline is a sanitized reconstruction of the SMB recipe on pinned 34.0.5, not an export of a deployed image. The candidate uses pinned 34.0.7, signed snapshot packages, package upgrades and the runtime SMB client without adding development headers. The reusable Nextcloud module itself currently uses an official image; it must not be described as already shipping this custom variant. SMB CLI transfer is tested; the native PHP SMB extension and arbitrary external/AD storage are not certified.

The code-server baseline builds the exact five public context files recorded in `policy.json`. The candidate retains its 18 declared extensions, existing settings, startup helper and four persistence scopes while selecting code-server 4.150.0, checksum-verified Node 24.24.0, Go 1.27.5, GitHub CLI 2.107.0 and signed Debian snapshot package upgrades. Fresh defaults disable automatic extension checking/updating; the baseline fixture explicitly applies those two owner settings too. The fixed UID 1000 profile removes the unused privileged UID helper and passwordless sudo configuration. The snapshot fixes OS repository inputs; extension transitive content and full cross-platform reproducibility remain separate limitations.

`builder.py` refuses Windows, self-hosted runners, Docker endpoint overrides, a nonempty engine and context drift. Only enumerated public context files enter builds. Applications and scanners receive no production credentials or workspace. Output scans operate on the actual built image IDs; base scans do not substitute. Vulnerability/Java databases are frozen for each before/after pair. Reduced findings and CycloneDX SBOM metadata are retained; container images, synthetic credentials, plaintext backups and raw scanner/build logs are not uploaded.

`functional.py` tests original content, consistent backup, a real version upgrade, unchanged runtime permissions/storage/limits, authenticated editor or WebDAV/cron/SMB behavior, restart persistence, a controlled outage and old-version restore into a fresh project. It separately tests candidate fresh installation, backup and independent restore/restart. An unrelated owned reference container must remain unchanged. A stopped container is not an interrupted schema migration.

The browser helper uses the disposable runner's host network to reach an explicitly loopback-published editor port. The editor itself stays on a bridge and retains password authentication, dropped capabilities and fixed resource limits. Browser requests are restricted to that selected origin; no browser security/secure-context override or production TLS claim is used. The optional baseline probe is diagnostic-only and cannot substitute for full output scanning, upgrade or recovery acceptance.

Nextcloud tests use the blueprint's pinned database/cache profile. They do not certify the database version or custom image already deployed on an owner's server. The original image binaries may differ from rebuilt baseline outputs because older recipes used floating packages; the live images remain unscanned by this hosted reconstruction.

Run the [hosted workflow](../../.github/workflows/custom-image-security.yml), selecting one profile or both:

```sh
gh workflow run custom-image-security.yml --ref main --field module=all
```

Each proof binds the exact controller, source context hashes, output image IDs, database hashes, package findings and actual application/recovery checks. An improving count does not clear remaining findings or licenses. Default promotion requires a separate implemented module/plan/recovery review using the actual results. No existing image tag, database, Compose file, secret, route, startup task or resource limit is changed by this workflow.
