# Release support and known limitations

**1.0.0-rc.2 is an unpublished candidate** with [guided local setup](local-install.md) for 11 application profiles. The latest published candidate is 1.0.0-rc.1. The latest stable milestone remains **0.8.0** with its original scope. Existing application evidence describes the specific releases tested. Image defaults and production acceptance requirements are unchanged.

The Python CLI, private settings, planning and source packaging have automated coverage. All application adapters remain experimental outside their recorded profiles. The general catalog deliberately remains `planned`: it is a selection/dependency map, not an all-module deployment promise. Read the exact module guide and evidence before execution. [First run](first-run.md) covers installation of the toolkit; [maintenance](maintenance-guide.md) covers ongoing ownership.

## Platform matrix

| Platform | Verified foundation | Application boundary |
| --- | --- | --- |
| Windows amd64 | Hosted CLI/regression and private runtime bootstrap; reference-host module and native startup evidence | Selected Docker Desktop profiles only. A fresh Windows desktop full-content restore plus reboot is unverified. Windows Server CI is not that test. |
| Linux amd64 | Native core/private storage and hosted CLI; selected clean-runner application recovery | Four current-default stateful install/upgrade/recovery profiles are validated. This does not certify the complete catalog or physical hardware failure. |
| Linux ARM64 | Native core, private storage, locks and Docker-readiness checks | Application images, encrypted recovery and GPU behavior are not certified. |
| macOS Intel | Native CLI/private filesystem/listener checks | Docker application installation/recovery is unverified; Jellyfin requires explicit native selection. |
| macOS Apple Silicon | Native CLI/private filesystem/listener checks | ARM application recovery and Docker Desktop acceleration are unverified; Jellyfin requires explicit native selection. |

The tested Python lines are **3.12 and 3.14**; this is not an assertion about every intervening or future interpreter. The optional Windows private bootstrap pins CPython **3.14.10**. Native POSIX evidence records Ubuntu 24.04/macOS 15 targets. Hosted `*-latest` job names are runner selections, not a permanent operating-system support guarantee. See the [detailed hardware/recovery matrix](phase9-recovery-review.md).

## Module matrix

“Validated” below means the named synthetic/reference test passed at its recorded source/version. It does not approve migration of existing private data or every optional feature. Older evidence retains its original source identity and is not relabeled as a new run.

| Module | Delivery and validated profile | Experimental or unverified boundary |
| --- | --- | --- |
| [Glance](glance-module.md) | Isolated Compose starter and seven-page filtered operations layout; actual Linux and reference Windows install/render/upgrade/recovery | Production adoption and arbitrary collectors; native scheduler portability |
| [Uptime Kuma](kuma-module.md) | Compose HTTP/SQLite profile; Linux 2.5.13-slim current-default install, content upgrade and recovery | Older Windows proof used 2.5.5 full; Chromium/embedded MariaDB and real notification delivery are outside the current profile |
| [Beszel](beszel-module.md) | Hub/restricted agent plus explicit [Windows adapter](beszel-windows-host.md), reference synthetic charts/lifecycle checks | Newer upstream hub versions, every metric, other host adapters and universal GPU reporting |
| [Glances](runbooks/glances.md) | Native reference Windows lifecycle inventory/reboot evidence | General Linux systemd/macOS launchd installation; unauthenticated public metrics |
| [Host metrics](runbooks/host-metrics.md) | Restricted Windows snapshots and allowlisted dashboard collectors | Cross-platform native installer and unavailable counters; no implicit Docker socket/control |
| [Paperless-ngx](paperless-ngx-module.md) | Consistent exporter/database/files recovery; Linux 3.5.1 current-default install/upgrade/recovery | Historical Windows proof used 3.2.1; every OCR language and optional Tika/Gotenberg pipeline |
| [AFFiNE](affine-module.md) | Historical two-session sync, rendered note and encrypted PostgreSQL/config/storage recovery | Every attachment/client/AI/mail workflow; new version upgrade not covered by the four-app security rehearsal |
| [Nextcloud](nextcloud-module.md) | Historical compatible custom image, WebDAV/cron and maintenance-mode recovery | Reproducible custom builds, arbitrary apps, external storage, encryption and every native client |
| [Firefly III](firefly-iii-module.md) | Linux 6.7.15 current-default transactions, receipt/export/cron and upgrade/recovery | Historical Windows proof used 6.6.6; every importer/native client or real financial dataset |
| [Vaultwarden](vaultwarden-module.md) | Linux 1.37.5-alpine current-default browser decryption/attachment, two sessions and recovery | Historical Windows proof used 1.37.1 Debian; organizations, Sends, passkeys and all native clients are not fully certified |
| [Karakeep](karakeep-module.md) | Historical rendered note/image/search and encrypted SQLite/assets recovery | AI/crawl/OCR providers, arbitrary web content and unpromoted search-image upgrades |
| [Immich](immich-module.md) | Protected original download/hash, database/library recovery and separately limited ML | Every mobile workflow, GPU profile, regeneration or automatic derived-file cleanup |
| [Media management](media-management-module.md) | Eight explicit integrations, rendered definitions and stopped synthetic configuration recovery | Full authenticated multi-app workflows, indexers/downloads and automatic media changes |
| [Jellyfin](jellyfin-module.md) | Explicit deployment choice, same-version application recovery, synthetic direct play and owner-managed media backup | Containers only on Linux; native on Windows/macOS. Hardware codec/driver support is target-specific |
| [Code-server](code-server-module.md) | Persistent developer-environment render/build definition and reference Windows encrypted controlled migration | Reproducible/security-cleared custom builds, every toolchain/extension and desktop VS Code parity |
| [Coolify](coolify-controller.md) | Non-owning existing-controller audit, version-path and Windows compatibility handoff | Universal installer, new-controller takeover and untested controller/API/Reverb upgrades; Windows remains experimental |
| [Matrix](matrix-module.md) | Historical server identity/database/media recovery and [Element/optional TURN](matrix-integration.md) configuration | Full federation/calling/bridge/TURN interoperability; client encryption-key recovery is separate |
| [Stirling-PDF](stirling-pdf-module.md) | Reference Windows synthetic PDF transform and consistent five-volume restore | Every conversion, authentication and public-access profile |
| [Portainer](portainer-module.md) | Optional isolated nested-engine control and exact owned-certificate TLS pin | Host-engine control requires separate explicit permission; managed applications need their own backups |
| [Cloudflare Tunnel](cloudflare-tunnel.md) | Read-only discovery, deterministic route rendering and owner handoff | No automatic DNS, connector enrollment or provider writes; external access policy acceptance remains open |
| [Tailscale](optional-integrations.md) | Opt-in native planning/read-only Serve audit | VPN joining/ACLs/identity and unresolved host-routing cases require owner review |

The machine-readable [support record](release-support.json) must cover every catalog module and all five platforms. Its validation checks completeness and referenced guides, not undocumented functional guarantees.

## Application recovery map

Use the module's consistency procedure before encryption. Keep identities and originals distinct from rebuildable caches.

| Application | Required recovery set and procedure |
| --- | --- |
| AFFiNE | Quiesced PostgreSQL dump, `config`, `storage`, exact configuration; [encrypted recovery](affine-vault.md) and rendered document verification |
| Paperless | Document-exporter result, PostgreSQL dump, `data`, `media`, `export`, configuration; [vault recovery](paperless-vault.md), actual document/search/download checks |
| Nextcloud | Maintenance-mode database, config, data, custom apps/themes and required keys; [vault recovery](nextcloud-vault.md), actual WebDAV content and cron checks |
| Firefly III | Consistent database, uploads/configuration and the original `APP_KEY`; [vault recovery](firefly-vault.md), actual transaction, receipt and export checks |
| Vaultwarden | Consistent SQLite, attachments/Sends, configuration and RSA identity keys; [vault recovery](vaultwarden-vault.md), actual browser decryption and attachment hashes |
| Karakeep | Consistent SQLite/assets/configuration and logical export as a supplement; [vault recovery](karakeep-vault.md). Search indexes are rebuilt rather than treated as authoritative originals |
| Immich | Compatible database plus authoritative upload/library/profile/original paths and configuration; [vault recovery](immich-vault.md). Thumbnails, transcodes and model caches are derived; do not delete or regenerate them implicitly |
| Jellyfin | Quiesced application/configuration state and separately owner-managed media with verified identity; [application/media recovery](jellyfin-vault.md), exact direct-play content |
| Code-server | Workspaces, settings, extension data, secrets/configuration and exact build/source identities; [encrypted migration/recovery](code-server-migration.md). Keep private Git credentials outside public kits |
| Matrix | Server name, signing key, database, media, secrets and configuration; [identity recovery](matrix-module.md). Preserve users' separate E2EE recovery keys; a server restore does not decrypt their history |
| Utilities and controllers | [Kuma](kuma-module.md), [Beszel](beszel-module.md), [Stirling-PDF](stirling-pdf-module.md), [Portainer](portainer-module.md), [media management](media-management-module.md) and [Coolify](coolify-controller.md) each retain their own ownership/backup contract. Dashboard/native service configuration is not a backup of the monitored applications |

## Blocking limitations and evidence

The immutable [alpha.4 security review](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/releases/tag/v1.0.0-alpha.4) scanned **54/54 image references** with zero operational scan errors. Its 45 module/build references contained **272 critical and 9,232 high** package/advisory occurrences; 9 historical recovery/candidate-only references contained **355 critical and 6,378 high**. These are dated observations of selected Linux amd64 image bytes, not unique exploitable issues or a scan of the private server. Digest pins do not make vulnerable packages safe. Historical rollback images are not promoted to running defaults.

Custom built outputs, non-amd64 images and third-party license/legal clearance remain incomplete. Unversioned distro packages prevent a fully reproducible custom-image claim. Newer upstream candidates not covered by actual application recovery tests remain unpromoted. Never remove a scanner finding from the report merely to make a release pass.

The base readiness assessment preserves ten prerequisite gates and does not automatically ingest separate scanner evidence. The post-RC1 [acceptance reconciliation](production-acceptance.md) recognizes the completed scanner gate for the published RC1 commit and preserves nine open gates. It leaves the original report intact. Likewise, bounded browser tests and owner-reported remote successes do not establish all screenshots, independent-human installation or external policy acceptance. See [security findings](security-review.md), [stateful evidence](validation/security-upgrades.md) and [handoff verification](validation/release-handoff.md).

Before stable `1.0.0`, complete the explicit review of the new security evidence and resolve blocking image/dependency/license findings; test fresh Windows desktop restore/reboot, macOS Docker application recovery, Linux ARM64 application recovery, interrupted database migration rollback and physical power-loss/replaced-drive identity. Complete external policy/client acceptance, annotated synthetic application evidence and an independent user's full installation/operations exercise. No boolean waiver or green workflow substitutes for those results. Until then `stable_publication_allowed` and `phase10_complete` remain false.
