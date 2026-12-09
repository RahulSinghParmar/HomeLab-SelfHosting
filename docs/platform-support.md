# Platform and architecture support

## Current status

The [Phase 9 support review](phase9-recovery-review.md) is the role-specific closure checklist. A validated core on a platform does not certify fresh-machine application recovery there. The integrated review deliberately remains incomplete while its five hardware/migration gates lack evidence.

The five bounded Phase 4 adapters have module-specific Windows Docker Desktop Linux-amd64 evidence in 0.5.0-rc.1. Paperless-ngx adds bounded Phase 5 application recovery in 0.6.0-alpha.1, encrypted Windows recovery in 0.6.0-alpha.2, and a separately gated Linux amd64 clean-runner rehearsal in 0.6.0-alpha.3. AFFiNE adds isolated Windows application recovery in 0.6.0-alpha.4 and browser-rendered plus encrypted clean-runner recovery gates in 0.6.0-alpha.5. Nextcloud adds isolated Windows WebDAV/cron recovery in 0.6.0-alpha.6 and an encrypted Linux amd64 clean-runner gate in 0.6.0-alpha.7. Firefly III adds isolated Windows transaction, attachment, export, cron and fresh-project local recovery evidence in 0.6.0-alpha.8, followed by an encrypted Linux amd64 clean-runner gate in 0.6.0-alpha.9. Vaultwarden adds isolated Windows Web Vault note/attachment and fresh-project local recovery evidence in 0.6.0-alpha.10, followed by an encrypted Linux amd64 clean-runner gate in 0.6.0-alpha.11. Karakeep adds isolated SQLite/assets recovery with a rebuilt Meilisearch index in 0.6.0-alpha.12 and an encrypted Linux amd64 clean-runner gate in 0.6.0-alpha.13. Version 0.6.0-rc.1 adds one integrated hosted Linux amd64 gate that invokes all six reusable workflows on the same commit. Version 0.6.0-rc.2 adds platform-neutral offline owner-policy validation and a Windows task-design reconciliation. Version 0.6.0 closes the bounded synthetic recovery toolkit with a final consistency/fixture/semantic-proof contract; it does not install or runtime-certify owner scheduling. Their exact limits differ and are summarized below; this does not deployment-certify the complete application catalog. The existing homelab is design evidence, not proof that the installer can recreate it. Standard CI remains static/regression validation; the separately dispatched disaster-recovery workflows deploy synthetic containers only.

| Capability | Windows | Linux | macOS |
| --- | --- | --- | --- |
| Repository validation | Local execution plus CI | CI | CI |
| Settings wizard / offline planner | Implemented; local and CI tests | Implemented; CI tests | Implemented; CI tests |
| Synthetic file executor | Actual Windows ACL/lock tests | Actual POSIX mode/lock tests in CI | Actual POSIX mode/lock tests in CI |
| Read-only doctor | Live local Docker Desktop check plus mocked tests | Native amd64/ARM64 host memory, listeners and local Docker/Compose probes in 0.10.0-alpha.3 | Native Intel/Apple Silicon memory/listener probes; unavailable Docker is correctly blocked in 0.10.0-alpha.3 |
| Docker application installation | Five isolated Phase 4 candidates plus Paperless-ngx, AFFiNE, Nextcloud, Firefly III and Vaultwarden have bounded live evidence; see module records | Bounded Linux amd64 Paperless installation and independent recovery; other modules retain their separate evidence gates; full catalog/ARM64 unverified | Code and mocked tests only; runtime unverified |
| Native metrics / startup / scheduling | Validated interactive-host adapter in 0.8.0: live service/startup/task/Glances audit, controlled task recovery and actual two-snapshot Windows reboot passed | Native tools and systemd adapter planned | Native tools and launchd adapter planned |
| Remote-access discovery | Live read-only applied Cloudflared routes, Docker/native listeners and reduced Tailscale Serve mapping in 0.9.0-alpha.1; client/policy acceptance pending | Offline regression tests; native listeners and live runtime unverified | Offline regression tests; native listeners and live runtime unverified |
| Optional Cloudflare handoff | 0.9.0-alpha.2 native syntax/readiness and three selected routes verified; new Linux-amd64 container tested offline only | Rendering/regression coverage; authenticated deployment unverified | Rendering/regression coverage; authenticated deployment unverified |
| Optional VPN, SMTP and OAuth | 0.9.0-alpha.3 native Serve audit identifies Host-routing gap; Gmail TLS and Google OIDC metadata checked without credentials; application acceptance pending | Offline settings/diagnostic regressions; live VPN/network/authentication unverified | Offline settings/diagnostic regressions; live VPN/network/authentication unverified |
| Phase 9 tagged core / recovery | 0.10.0-alpha.1 core preflight; hosted amd64 core gate; full clean Windows Docker recovery pending | Hosted amd64/arm64 core gates; full tagged Paperless recovery gate only on amd64 | Hosted Intel/ARM64 core gates; Docker application runtime/recovery remains unverified |
| Private CLI bootstrap | 0.10.0-alpha.2 Windows amd64 runtime; native PowerShell 5.1/7 integrity/retry checks; full desktop install/recovery pending | Existing Python 3.12+; versioned/explicit isolated launcher in 0.10.0-alpha.3 | Existing Python 3.12+; versioned/explicit isolated launcher in 0.10.0-alpha.3 |
| Native POSIX compatibility | Not applicable; Windows bootstrap remains separate | 0.10.0-alpha.3 native amd64/ARM64 CPython 3.12/3.14 gate: shell, private storage/locks, interruption/resume and live read-only host probes | 0.10.0-alpha.3 native Intel/Apple Silicon CPython 3.12/3.14 gate; full Docker application recovery unverified |
| GPU acceleration | Conditional, driver/runtime/app dependent | Conditional, driver/runtime/app dependent | Not assumed; CPU fallback |
| Coolify | Existing custom integration; not a portable supported baseline | Upstream-supported installation target | Explicit Linux VM/remote Linux host path |
| ARM64 application images | Unverified | Unverified | Unverified, especially Apple Silicon |

Coolify officially supports Linux servers; a Linux VM is the documented route on other host operating systems. The project's existing Windows integration must be labeled experimental until independently reproduced and tested. [Coolify installation documentation](https://coolify.io/docs/get-started/installation).

## Required test matrix

For each released module record OS/version, CPU architecture, Docker/runtime version, image digest, filesystem/storage type, fresh install result, restart result, restore result, and application-level content checks.

Core unit tests target Windows/Linux/macOS with Python 3.12 and 3.14. Runtime tests require actual supported Docker environments; CI host names alone are insufficient. The Phase 2 Windows reference check used Python 3.14.6, Compose 5.5.1 and a Linux-container Docker Desktop engine. The [0.10.0-alpha.3 native matrix](linux-macos-compatibility.md) adds actual Ubuntu 24.04/macOS 15 amd64/ARM64 CLI and filesystem checks. Linux local Docker readiness is observed separately from application recovery. macOS Docker application recovery, broader ARM64 application support, external/network filesystem suitability and actual clock offset remain unverified.

Preflight must check image architecture before pull or build. The reference code-server image contains a hard-coded Linux x64 Node download; this must be replaced or the module must explicitly refuse unsupported architectures. Emulation is not an automatic production fallback.

## Honest support labels

- **Planned:** documented design only.
- **Experimental:** implemented but incomplete runtime/recovery evidence.
- **Validated:** passed the declared platform, data, lifecycle, and recovery tests for the release.
- **Unsupported:** known incompatible or outside the maintained matrix.

Every release carries its matrix. Never imply "all platforms supported" because a wrapper script exists.

### Phase 4 candidate matrix

| Adapter | Windows Docker Desktop evidence | Explicitly not certified |
| --- | --- | --- |
| Glance | Seven rendered fragments, configuration validation, loopback trial and privacy-filtered collector | Production migration, scheduler, visual screenshot and cross-platform runtime |
| Uptime Kuma | Desired-state idempotence, HTTP/webhook delivery, status page, stopped backup and independent restore | Real SMTP inbox delivery, production import and cross-platform runtime |
| Beszel | Hub/agent metrics, down/up transition, stopped backup and exact record restore; Windows adapter emits fresh GPU/service records | Authenticated chart inspection, controlled Windows service-state/reboot test and cross-platform runtime |
| Stirling-PDF | Real synthetic rotation, bounded runtime, stopped five-volume backup and independent restore | Authentication/public access, advanced conversion workloads and cross-platform runtime |
| Portainer | Isolated nested-engine create/inspect/delete, host invisibility and authenticated independent restore | Host-engine control, public access, real workloads and cross-platform runtime |
| Paperless-ngx | Nonempty upload/search/edit, consistent exporter/dump/files set, reviewed Windows/Linux amd64 Restic encryption/check/decryption, immutable off-host synthetic artifact, clean-runner semantic restore and restart | Production migration, durable production repository, real offline-key custody, scheduling/prune trial, API tokens, public/mail/OCR/load, ARM64 and macOS runtime |
| AFFiNE | Generated workspace, browser-rendered note, independent authenticated sessions, reload/restart persistence, quiesced PostgreSQL/config/storage backup, reviewed Windows/Linux amd64 Restic encryption and independent clean-runner recovery | Desktop/mobile clients, attachments, public/mail/AI/indexing, multi-user/scale/upgrade testing, production migration, durable production repository, real offline-key custody, scheduling, ARM64 and macOS runtime |
| Nextcloud | Exact WebDAV upload/download, deterministic cron execution, maintenance-mode PostgreSQL/config/data/custom-apps/themes backup, private application-role recovery, fresh-project restore and recovered stop/start on Windows Docker Desktop | Personal deployment adoption, desktop/mobile clients, external storage/SMB, custom apps beyond captured files, public/mail/SSO, upgrades, encryption/off-host retention, scale, ARM64 and macOS/Linux runtime |
| Firefly III | Exact synthetic transaction and raw attachment bytes, two CLI exports, integrity report, real cron call, quiesced MariaDB/upload/export/private-input backup, fresh-project restore and recovered stop/start on Windows Docker Desktop; reviewed Restic encryption and independent Linux amd64 clean-runner recovery gate | Personal deployment adoption, importer/bank integrations, public/mail/SSO, multi-user/scale, upgrades, durable off-host storage, scheduling, real offline-key custody, ARM64 and macOS runtime |
| Vaultwarden | Rendered Web Vault registration, encrypted secure-note creation/decryption, exact attachment upload/download, independent browser session, restart persistence, built-in SQLite snapshot and fresh-project restore on Windows Docker Desktop; reviewed Restic encryption and independent Linux amd64 clean-runner browser recovery gate | Personal vault adoption, organizations, Sends semantics, TOTP/passkeys, native clients, SMTP/public access, upgrade/rollback, durable off-host storage, scheduling, real offline-key custody, ARM64 and macOS runtime |

Phase 3's local filesystem adapter is not a general-purpose native-service or Docker adapter. Use local storage with hard links, atomic replacement and supported permission semantics; network shares, unusual filesystems, concurrent privileged tampering and power-loss durability are not certified. Windows tests do not require SACL/audit-policy changes or blanket administrator rights. If scoped DACL/owner checks fail, execution stops rather than elevating or repairing existing permissions.
