# Security policy

This repository is a versioned blueprint, not a production installer.

The experimental Glance command operates a new loopback-bound container on a dedicated bridge network. Outbound connectivity is allowed; this is not an egress firewall. It does not mount the Docker socket or modify existing applications. The upstream image defaults to root inside the container, constrained by a read-only filesystem, dropped capabilities, no-new-privileges and resource limits. The digest is reproducible, not a claim of current vulnerability clearance. Read the [Glance boundaries](docs/glance-module.md) before use. Localhost access is not user authentication; other local processes/users can reach the dashboard.

Version 0.4.0's opt-in synthetic executor creates local test credentials and owned files only. Read its [security and recovery boundaries](docs/safe-execution.md) before use. Private files are permission-protected, not encrypted, and privileged/same-account tampering is outside the threat model. Do not publish sandbox state or treat its backup-staging directory as a recovery copy.

The experimental [Kuma module](docs/kuma-module.md) uses the same loopback/dedicated-bridge boundary, dropped capabilities, read-only root filesystem and no Docker socket. Its generated account is used only for synthetic checks. Snapshots contain the full application database and plaintext recovery credentials: permission checks and checksums do not encrypt or authenticate a backup against privileged tampering. Docker administrators can read named-volume data. Do not publish snapshots, expose this trial publicly, import production monitors or reuse its credentials. The pinned internal API and tested HTTP checks do not certify other monitor types or a vulnerability-free image.

The Phase 4 release candidate adds Beszel, Stirling-PDF and opt-in Portainer under separate boundaries. Beszel and Stirling-PDF publish only loopback trial ports and do not receive the host Docker socket. Portainer requires the exact `isolated-engine-only` grant and controls a disposable nested daemon; it must not be presented as host-engine administration. Module-owned backup directories and named volumes can contain credentials, databases or documents and remain private even after disposable containers are removed. Read each module's validation record before use.

The experimental [Paperless vault](docs/paperless-vault.md) encrypts a previously verified application backup with a checksum-locked Restic binary. Key files are owner-restricted and never printed, but an administrator or malware running as the same account can still read an online operational key or delete an online repository. Version 0.6.0-alpha.3 validates the portable mechanism with synthetic data, an immutable hosted artifact and a separately injected Actions secret on a fresh runner. It does not certify the user's production repository, real offline-key custody or long-term artifact retention. Keep production recovery keys and repository copies on independently recoverable systems and remove plaintext staging after verification.

The Phase 6 [media-management module](docs/media-management-module.md) contains no provider, indexer, download-client or Jellyfin credential. Published UIs are loopback-only, qBittorrent peer ports are omitted and FlareSolverr is internal-only with bounded scratch space; do not expose FlareSolverr through a tunnel or public proxy. The recovery runner uses an internal network and generated state, stops applications before capture and removes its disposable projects. The [Jellyfin acceleration module](docs/jellyfin-acceleration-module.md) accepts only generated video and does not read Jellyfin configuration or production media. A synthetic QSV pass is not permission to enable HDR, low-power encoding, NVENC or additional concurrency.

Never publish plaintext credentials, keys or production recovery bundles in issues, pull requests, screenshots, logs or workflow artifacts. The short-lived 0.6.0-alpha.3 artifact contains only encrypted generated test data and a nonsecret fingerprint manifest. If a credential is exposed, revoke or rotate it first; deleting the file or commit is not sufficient.

Report vulnerabilities through the repository's private vulnerability reporting feature if enabled. If unavailable, open a minimal issue requesting a private contact without disclosing exploit details or sensitive configuration.

## Release requirements

- Review an allowlist of staged files, not only `.gitignore`.
- Scan generated examples, documentation, images, Git history, and release artifacts for secrets and private identifiers.
- Pin and review third-party images and CI actions; document update and rollback procedures.
- Keep Docker API access restricted. A mounted Docker socket, including a read-only socket bind, can still provide powerful daemon access; filesystem read-only is not API authorization.
- Run applications without unnecessary privileges. Record justified exceptions rather than applying incompatible blanket restrictions.
- Do not publish databases, Redis, administration APIs, metrics endpoints, or Docker ports by default.
- Backups and exported support bundles are sensitive even when credentials have been removed.
- Never disable TLS verification to make a deployment appear healthy.

The repository validator performs structural checks. `python tools/check_publication.py --history` checks the staged index and locally reachable history for a small explicit set of credential patterns and prohibited artifact paths, without printing matched values. It requires a Git checkout and intentionally fails on unreviewed binary artifacts. A synthetic credentialed-URL fixture has one narrow allowlist entry.

These tools are not a complete secret detector, vulnerability scanner, or security audit. Manual staged-diff review and installation-specific private-identifier checks remain mandatory. A dedicated maintained secret scanner and dependency/image checks are release gates in later phases. No raw private reports are uploaded by CI.

## Maintained release review

The [Phase 10 review](docs/security-review.md) runs pinned Gitleaks and Trivy on isolated hosted workers, retains every reduced finding and refuses mixed/incomplete evidence. The isolated Portainer adapter now requires an owned-container certificate and exact peer-leaf pin before HTTP credentials. Current image findings, manual licensing/custom-build review and wider acceptance gates still block stable production approval. The small publication guard remains an additional check, not a substitute for these reviews.
