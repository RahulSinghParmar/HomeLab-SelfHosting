# Roadmap and release gates

The version numbers below are proposed milestone targets, not promises that unfinished work is released. Each phase ends with reviewed evidence, a coherent commit, a pushed tag/release, and a handoff before the next phase. If a phase is too large, use prerelease milestones and stop at a safe application boundary.

## Phase summary

| Phase | Target | Deliverable | Required exit evidence |
| --- | --- | --- | --- |
| 0 | 0.1.0 | Public foundation, sanitized inventory, architecture, prompts | Catalog/docs validate; tests pass; publication review |
| 1 | 0.2.0 | Detailed configuration discovery and extraction mapping | Every service has an evidence source, data map, secret map and owner; no live changes |
| 2 | 0.3.0 | Cross-platform coordinator, doctor, selection wizard and plan | Dependency/port/resource checks; deterministic dry run; no deployment yet |
| 3 | 0.4.0 | Storage, secrets, owned-state journal and safe execution | Synthetic module deploy/retry/failure tests; no adoption or data deletion |
| 4 | 0.5.0 | Visibility and utility modules | Glance, Kuma, Beszel, Stirling-PDF and opt-in Portainer tested in isolation |
| 5 | 0.6.0 | Personal-data apps and application-aware recovery | AFFiNE, Paperless, Nextcloud, Firefly, Vaultwarden, Karakeep tested one by one |
| 6 | 0.7.0 | Media stack and resource policies | Immich, optional media management, Jellyfin adapter; originals survive restore |
| 7 | 0.8.0 | Development, communications and host integrations | code-server, Matrix, Coolify adapter and native lifecycle tests |
| 8 | 0.9.0 | Optional public/private remote access | Tunnel/VPN/proxy setup with external browser/client/WebSocket tests |
| 9 | 0.10.0 | Portability and clean-machine disaster recovery | Declared platforms tested; off-host restore with nonempty data; support matrix published |
| 10 | 1.0.0 | Production release and final handoff | All selected supported modules meet security, lifecycle, recovery and documentation gates |

## Phase 0 — Repository foundation

Deliver the working catalog validator, tests, architecture, design plans, service runbook requirements, public-access boundary, and this phased execution plan. Do not label the future installer production-ready. Do not import production secrets or data.

## Phase 1 — Discover and document the real deployment

Delivered in the 0.2.0 discovery milestone: [evidence and boundaries](discovery/evidence.md), [runbooks](discovery/runbooks.md), and [findings requiring later work](discovery/findings.md). Completion means the declared discovery scope is mapped, not that the applications are already reproducibly deployable.

- Inventory effective Compose sources and overrides, versions/digests, custom image sources, native services, scheduled tasks, storage, backup scripts and external integrations.
- Read sensitive settings locally only as necessary; publish secret **names/purposes**, never values. Keep any detailed inventory outside the repository.
- Map existing customization to upstream default, safe reusable template, private installation value, or unsupported/manual step.
- Verify original licensing and patch provenance before copying any third-party code.
- Produce one human runbook per module with install/configuration/operations/backup/recovery/update sections and evidence links.
- Identify missing backups and nonportable paths/builds. Do not fix the production environment during discovery.

Exit: coverage ledger explains every discovered component, including intentionally excluded experimental deployments. No unsupported values are silently guessed.

## Phase 2 — Coordinator and planning

Delivered in the 0.3.0 planning milestone: [CLI and safety boundaries](planning.md). This implements selection and review, not application execution. No module is deployment-certified by this milestone.

- Implement shared Python CLI, thin platform bootstrap wrappers, interactive and file-based configuration, and schema validation.
- Doctor checks OS/architecture/runtime/context, available resources, free disk, path permissions, port conflicts, time synchronization and prerequisite readiness.
- Resolve selected modules and dependencies; calculate a resource budget and emit a redacted deterministic execution plan.
- Support Windows paths with spaces, Linux/macOS paths, missing drives, unavailable Docker, remote Docker contexts, and invalid selections.

Exit: unit tests on all three operating systems and a reviewed plan; no application deployment command permitted yet.

## Phase 3 — Safe installation primitives

Delivered in the 0.4.0 synthetic-files milestone: [safe execution guide](safe-execution.md). The executor has no Docker/network operations and accepts no production module. Recovery at completed operation boundaries is tested; incomplete initialization or atomic-publication residue is preserved and requires manual review.

- Implement private storage setup, permissions, credentials, protected manifests, operation locking and ownership tracking.
- Execute only a synthetic disposable module first. Test interruption, retry, failed dependencies, occupied resources and cleanup.
- Add reviewed-plan confirmation and per-operation scoped elevation; no global always-admin requirement.
- Preserve data on stop/removal. Destructive operations remain separate and explicit.

Exit: repeated application is idempotent; failure recovery does not rotate keys, delete data, or touch foreign resources.

## Phase 4 — Visibility and utility modules

First bounded milestone: **0.5.0-alpha.1**, an experimental isolated Glance starter with Windows live lifecycle/rendering and starter-configuration recovery evidence. See [module guide](glance-module.md) and [release scope](releases/v0.5.0-alpha.1.md).

Additional Glance candidate work: the [reusable operations profile and collectors](glance-operations-layout.md) provide seven sanitized pages, strict allowlisted host snapshots and an internal read-only metrics sidecar. The generated profile passed pinned Glance validation and a disposable Windows Docker rendered-fragment trial. Production migration, scheduler installation, cross-platform runtime evidence and rollback rehearsal remain pending, so this work is not a new release by itself.

Second bounded milestone: **0.5.0-alpha.2**, [synthetic Uptime Kuma](kuma-module.md) with real up/down/up transitions, selected status-page rendering, idempotent registration, restart persistence and independent stopped-state recovery. Full Glance customization, production-monitor import/notifications, Beszel/host adapter, Stirling-PDF and opt-in Portainer remain pending. Phase 4 is not complete; 0.5.0 is not released by these milestones. The next bounded module is Beszel, subject to a separate go-ahead.

Unreleased Kuma candidate work now adds a [closed-schema desired-state adapter](kuma-configuration.md) for bounded HTTP monitors, grouped status-page membership, private webhook/SMTP providers, explicit test delivery, drift inspection and notification-aware v2 backups. Its pinned Windows Docker Desktop [live trial and independent recovery](validation/kuma-configuration.md) passed without touching the observed household deployment. SMTP inbox delivery, cross-platform runtime evidence and release packaging remain pending.

In progress: [upstream Beszel hub and restricted agent](beszel-module.md), with [explicit validation gates](validation/beszel-trial.md). This candidate does not include the custom native Windows host adapter or authentication-origin email patch; those remain separate follow-up work, not implicitly completed by upstream deployment.

In progress separately: the [Windows host adapter](beszel-windows-host.md) packages a reviewed 0.18.7 source patch and a drift-checked, rollback-safe existing-service binary upgrade. The live reference agent was upgraded successfully, returned to automatic/running and produced fresh GPU and restricted Windows-service records in the hub; its rollback copy remains retained. It does not install a fresh service or include the authentication-origin patch. Authenticated rendered-UI, controlled service-state and Windows reboot acceptance gates remain pending.

Candidate complete locally: the [isolated Stirling-PDF module](stirling-pdf-module.md) pins 2.14.2 by digest, enforces loopback/read-only/bounded execution, verifies a real in-memory 90-degree PDF rotation and restores a stopped five-volume snapshot into an independent healthy project. The [Windows Docker Desktop record](validation/stirling-pdf.md) documents measured near-1-GiB memory use and the intentionally narrow certified scope. Authentication/public exposure, advanced conversion workloads, encrypted off-host recovery, cross-platform evidence and release packaging remain pending.

Candidate complete locally: the [optional Portainer module](portainer-module.md) requires an explicit `isolated-engine-only` grant, gives Portainer control of only an ephemeral internal Docker-in-Docker daemon, and never mounts the host socket. A real create/inspect/delete API exercise and stopped backup into an independent authenticated restore both passed on Windows Docker Desktop; see the [validation record](validation/portainer.md). Host-engine control, public access, real workloads, encrypted off-host recovery, cross-platform evidence and release packaging remain intentionally uncertified.

Integrated release review: **0.5.0-rc.1** packages all five bounded adapters and adds one offline contract validator covering CLI surfaces, documentation/evidence presence and exact image digests. The [combined validation record](validation/phase4-integrated.md) and [release review](releases/v0.5.0-rc.1.md) intentionally retain a **no-go for stable 0.5.0** until the authenticated Beszel chart is inspected, the Windows host adapter passes its controlled state/reboot checks, and the stable platform-runtime policy is settled. Linux/macOS application-runtime support is not inferred from Python CI.

Substages: Glance/Kuma -> Beszel/host adapter -> Stirling-PDF -> optional Portainer. Use independent test names and ports. Synthetic endpoints and credentials only.

Migrate approved dashboard layouts and metric collectors without publishing personal statistics. Register checks idempotently. Keep administrative Docker control opt-in. Measure idle and active resources rather than guessing minimal limits.

Exit: rendered dashboard, real monitoring state transitions, restart persistence, permissions checks, and settings restore for each module.

## Phase 5 — Personal data and backups

Substages: Paperless -> AFFiNE -> Nextcloud -> Firefly -> Vaultwarden -> Karakeep. Stop after each tested application's milestone if further work would broaden the current approved scope.

First bounded milestone: **0.6.0-alpha.1**, an [isolated Paperless-ngx recovery candidate](paperless-ngx-module.md) with a nonempty synthetic PDF, quiesced exporter/database/filesystem set, independent importer restore and Windows Docker Desktop evidence. The snapshot remains plaintext-sensitive; encrypted restic storage, production migration and the remaining five applications are not delivered by this prerelease.

Second bounded milestone: **0.6.0-alpha.2**, a [Paperless encrypted recovery vault](paperless-vault.md) that validates a reviewed restic 0.19.1 Windows amd64 binary, binds one verified nonempty application backup, checks all encrypted repository data, decrypts and revalidates it, then proves independent Paperless importer recovery and restart persistence. The live repository and key copies were local and disposable; off-host media, offline-key recovery, scheduling, production migration and the remaining five applications are still not delivered.

Third bounded milestone: **0.6.0-alpha.3**, a portable [Paperless off-host recovery gate](validation/paperless-off-host-recovery.md). It adds reviewed Linux amd64 Restic support and separates an encrypted synthetic repository artifact from its Actions recovery secret, then decrypts and application-restores it on a fresh hosted runner without source-machine state. It proves the mechanism only: production data, durable off-host storage, real offline-key custody, scheduling and the remaining five applications are still not delivered.

Fourth bounded milestone: **0.6.0-alpha.4**, an isolated [AFFiNE application-aware recovery candidate](affine-module.md). It proves two-session server sync, restart persistence, an application-quiesced PostgreSQL/config/storage backup and semantic restore into a fresh project on Windows Docker Desktop. Browser-rendered editor fidelity, client sync, encryption/off-host recovery, production migration and the remaining four applications are still not delivered.

Fifth bounded milestone: **0.6.0-alpha.5**, the [AFFiNE browser and encrypted off-host recovery gate](validation/affine-off-host-recovery.md). It adds a digest-pinned Chromium check that creates and renders a synthetic note across reloads, independent sessions, backup, restore and restart, plus a reviewed Restic vault and path-independent clean-runner recovery workflow. Native clients, attachments, multi-user editing, durable production storage, real offline-key custody, scheduling, production migration and the remaining four applications are still not delivered.

Sixth bounded milestone: **0.6.0-alpha.6**, an isolated [Nextcloud application-aware recovery candidate](nextcloud-module.md). It proves exact WebDAV upload/download, a quiesced cron cycle, maintenance-mode PostgreSQL/config/data/custom-apps/themes backup, application-role recovery, independent restore and recovered stop/start persistence on Windows Docker Desktop. Desktop/mobile clients, external storage, custom SMB support, public access, upgrades, encryption/off-host recovery, production migration and the remaining three applications are still not delivered.

Seventh bounded milestone: **0.6.0-alpha.7**, the [Nextcloud encrypted off-host recovery gate](validation/nextcloud-off-host-recovery.md). It adds a reviewed Restic vault, distinct operational/recovery key paths, full-data checks, portable manifests, encrypted-only artifact transfer, independent clean-runner application recovery and restore-gated 7/4/3 retention. Durable owner storage, real offline-key custody, scheduling, production migration, external-drive recovery and the remaining three applications are still not delivered.

Eighth bounded milestone: **0.6.0-alpha.8**, an isolated [Firefly III application-aware recovery candidate](firefly-iii-module.md). It proves one synthetic finance transaction and attachment, two supported exports, database integrity and a real cron call; then captures an independently checked MariaDB dump, upload/export files and required private inputs, restores them into a fresh project and repeats semantic verification after stop/start on Windows Docker Desktop. Encryption, off-host storage, scheduling, production migration and the remaining two applications are still not delivered.

Ninth bounded milestone: **0.6.0-alpha.9**, the [Firefly III encrypted off-host recovery gate](validation/firefly-off-host-recovery.md). It adds a reviewed Restic vault, distinct operational/recovery key paths, full-data checks, a finance-evidence portable manifest, encrypted-only artifact transfer, independent clean-runner application recovery and restore-gated 7/4/3 retention. Durable owner storage, real offline-key custody, scheduling, production migration and the remaining two applications are still not delivered.

Tenth bounded milestone: **0.6.0-alpha.10**, an isolated [Vaultwarden application-aware recovery candidate](vaultwarden-module.md). It creates and decrypts one synthetic secure note in the rendered Web Vault, uploads and downloads exact attachment bytes, repeats those checks after restart, captures a built-in consistent SQLite snapshot plus RSA keys, attachments and sends, and restores the complete set into a fresh project. The staging backup remains plaintext-sensitive. Organizations, Sends semantics, TOTP/passkeys, native clients, SMTP, public access, upgrades, encrypted off-host recovery, production migration and Karakeep are still not delivered.

Eleventh bounded milestone: **0.6.0-alpha.11**, the [Vaultwarden encrypted off-host recovery gate](validation/vaultwarden-off-host-recovery.md). It adds a reviewed Restic vault, distinct operational/recovery key paths, full-data checks, a vault-evidence portable manifest, encrypted-only artifact transfer, independent clean-runner Web Vault recovery and restore-gated 7/4/3 retention. Durable owner storage, real offline-key custody, scheduling, production migration and Karakeep are still not delivered.

Twelfth bounded milestone: **0.6.0-alpha.12**, an isolated [Karakeep application-aware recovery candidate](karakeep-module.md). It creates a rendered searchable text bookmark and exact PNG asset, verifies the text-only built-in logical export as supplementary evidence, captures a quiesced SQLite database plus assets, excludes queue and Meilisearch state, restores into an unrelated project, rebuilds search and repeats rendered/search/asset checks after restart. The staging set remains plaintext-sensitive. Link crawling, OCR, external AI, public access, upgrades, encrypted off-host recovery and production migration are not delivered.

Thirteenth bounded milestone: **0.6.0-alpha.13**, the [Karakeep encrypted off-host recovery gate](validation/karakeep-off-host-recovery.md). It adds a reviewed Restic vault, distinct operational/recovery key paths, full-data checks, a bookmark/asset evidence portable manifest, encrypted-only artifact transfer, independent clean-runner recovery with Meilisearch rebuild, and restore-gated 7/4/3 retention. Durable owner storage, real offline-key custody, scheduling, integrated Phase 5 review and production migration remain undelivered.

Integrated release review: **0.6.0-rc.1** combines the six bounded recovery pairs behind one [machine-readable assurance contract and manual exact-commit workflow](validation/phase5-integrated.md). Each existing workflow remains independently dispatchable and becomes reusable with an explicit module-specific secret; the integrated caller contains no duplicate recovery implementation. The release-candidate decision remains a **no-go for stable 0.6.0 and production adoption** until durable owner-controlled storage, real offline-key custody, scheduling/alerts and representative production-data restore drills pass.

Owner design candidate: **0.6.0-rc.2** adds a strict [owner-operated backup policy](owner-operated-backups.md) for two off-host repositories, two offline recovery-key devices, capacity, RPO/RTO, staggered hidden scheduling, notifications and restore-drill readiness. Planning remains disabled and non-activating. Task installation, real keys, replica transport and production-data recovery remain required before stable release or adoption.

Phase closure: **0.6.0** adds the final [encrypted recovery-kit contract](phase5-recovery-kit.md) and [closure validator](validation/phase5-closure.md). All six modules bind an application-specific consistency method and authoritative material to nonempty synthetic fixture content, full-data-checked separate-key encryption, independent clean-runner semantic restoration and restart persistence. Phase 5 is complete for the public reusable toolkit; owner production adoption remains separate private operational work.

Implement application-consistent backup/restore before considering a module complete. Build a portable encrypted recovery kit and retention policy. Test with nonempty synthetic data. Choose a maintained encryption/backup tool after validating its current platform support; do not invent cryptography.

Exit: upload/open/edit/restart/backup/restore checks and a verified recovery-secret workflow for every implemented module. No real financial records or password vaults in test fixtures.

## Phase 6 — Media and acceleration

First bounded milestone: **0.7.0-alpha.1** adds a non-activating [media and acceleration safety foundation](phase6-media-foundation.md). It pins the Immich 3.3.5-compatible image set, classifies originals/database/profile/configuration as authoritative, separates derivatives and caches, keeps heavy work manual and fails closed to CPU. The read-only reference-host audit records the installed GT 730/391.35 combination as below current Immich CUDA requirements; no GPU container, application deployment or production-media operation is included.

Second bounded milestone: **0.7.0-alpha.2** adds an isolated [Immich application-aware recovery candidate](immich-module.md). It proves byte-exact upload/download with machine learning independently stopped, captures a quiesced PostgreSQL archive with protected `library`, `upload` and `profile` content, excludes derived media/model caches while retaining required integrity markers, and restores through the application in a fresh project with stop/start persistence. Encrypted off-host recovery, production adoption, external libraries, large-media/mobile evidence and scheduling remain pending.

Third bounded milestone: **0.7.0-alpha.3** adds an [Immich encrypted recovery vault](immich-vault.md). It stores only a verified application-consistent recovery set, uses a checksum-pinned Restic binary and separately referenced recovery key, reads the complete encrypted repository, transports no plaintext backup or key, then restores exact original bytes through Immich on an independent clean runner with restart persistence. Owner storage, real offline key custody, scheduling, representative production-media drills and production adoption remain pending.

Fourth bounded milestone: **0.7.0-alpha.4** adds a [Jellyfin deployment-selection module](jellyfin-module.md). It performs a privacy-bounded ownership audit, requires an explicit native or container choice, blocks unsupported Windows/macOS containers, refuses implicit deployment-type migration and renders a restricted Linux container definition only after an explicit supported selection. The [reference validation](validation/jellyfin.md) confirms the existing Windows installation is native Jellyfin 12.4.0 and remains unchanged. Playback, application restore, encrypted off-host recovery, production adoption and GPU transcoding remain pending.

Fifth bounded milestone: **0.7.0-alpha.5** adds the [Jellyfin application-recovery trial](jellyfin-recovery.md). It creates an application-aware built-in archive from a disposable 12.4 source, deletes the source state, initializes an unrelated same-version target, restores the archive and proves byte-exact synthetic direct play before backup, after restore and after restart. The [reference validation](validation/jellyfin-recovery.md) confirms the live production service remained healthy and unchanged. Media-original backup, encrypted off-host recovery, production adoption, clients/concurrency and transcoding/GPU work remain pending.

Sixth bounded milestone: **0.7.0-alpha.6** adds [encrypted Jellyfin application and media recovery](jellyfin-vault.md). It binds the built-in archive and a separately owner-managed synthetic original, encrypts both with checksum-pinned Restic, performs complete repository-data reads, deletes source state/media/operational custody and recovers through a clean same-version target using transported encrypted material plus an independent recovery key. The [reference validation](validation/jellyfin-off-host-recovery.md) proves exact playback after recovery and restart while production remains healthy. Physical owner off-host storage, scheduling, retention execution, representative-library capacity, clients/concurrency and transcoding/GPU work remain pending.

Final milestone: **0.7.0** adds the [selectable media-management module](media-management-module.md), stopped-state recovery for all eight integrations, and the [native Jellyfin acceleration contract](jellyfin-acceleration-module.md). Two low-memory rehearsals cover every media component with independent restore, 24 SQLite checks, shared `/data` semantics and measured idle resources. A synthetic 1080p workload proves one- and two-stream Intel QSV above real time with decoded-output validation and CPU fallback; the legacy NVIDIA path remains blocked. The [Phase 6 kit](phase6-media-kit.md) and [closure record](validation/phase6-closure.md) bind the stable public contract without adopting production media or services.

Implement compatible Immich releases, separately limited ML, and correct storage mappings. Add media-management modules only as selected. Rebuildable thumbnails are distinct from originals; no automatic mass regeneration, deletion, or transcoding.

Jellyfin native versus container deployment must be an explicit platform choice. GPU enablement requires a capability probe and real synthetic workload test; unsupported systems use CPU mode. Media integrations must respect lawful ownership and user-provided credentials.

Exit achieved for the synthetic public toolkit: verified original-file integrity, content browsing and restoration, measured bounded concurrency, and explicit backend-specific GPU results. Owner production adoption, physical off-host storage, schedules, representative-library capacity and client tests remain installation-specific work rather than public-release blockers.

## Phase 7 — Development, chat and native lifecycle

Reproduce the code-server build, extension/settings persistence and architecture-correct toolchain downloads. Preserve private workspaces and authentication. Implement Matrix identity/key handling, Element and TURN tests; bridges remain optional.

The `0.8.0-alpha.3` milestone adds a non-owning existing-instance Coolify adapter for the reference Windows Docker Desktop installation. It records real lifecycle owners and update/recovery blockers without offering an unsupported fresh install or adopting generated resources.

The `0.8.0-alpha.4` milestone closes the reference Windows code-server migration gate. It uses separate physical disks for source, encrypted repository and recovery key, proves an independent decrypted candidate before cutover, removes plaintext trials, and retains both encrypted state recovery and the prior Compose/image rollback path. Off-machine key custody and non-Windows production migration remain future gates.

The `0.8.0-alpha.5` milestone adds live Matrix/Element HTTPS integration and optional TURN validation gates. It preserves the server identity, separates tunnelled HTTP from direct TURN networking, adds secret-free external STUN checks and refuses to certify TURN without authenticated relay and real cross-network call evidence. The reference TURN record remains blocked by its dedicated DDNS credential until the owner repairs the token's client-IP policy.

The `0.8.0-alpha.6` milestone adds the [Docker update manager](docker-update-manager.md). It makes registry checking read-only, binds each plan to one audited Compose service and exact target image, requires a reviewed backup policy and full plan-ID confirmation, and refuses Coolify-generated, unknown or database services until their own recovery gates exist. It intentionally does not provide unattended whole-host updates.

The `0.8.0-alpha.7` milestone adds the [Coolify controller integration](coolify-controller.md). The central operator command now audits the existing controller without taking over its resources, validates Windows Docker Desktop/WSL/task/shim assumptions, discovers the official stable channel and detects the Soketi-to-Reverb boundary. The reference update remains blocked until encrypted instance recovery, active-deployment API visibility and a disposable migration rehearsal pass.

The `0.8.0-alpha.8` milestone corrects cross-platform interpretation of the reviewed Windows custom-Compose locator after Linux/macOS CI rejected alpha.7. It does not loosen any controller or update gate.

The `0.8.0-rc.1` milestone adds the [native Windows lifecycle adapter](native-lifecycle.md). The reference host passed a blocker-free current-boot audit and a corrected controlled Glances/resource restart. Stable `0.8.0` remains gated on the owner-controlled two-snapshot reboot proof; the tool deliberately cannot initiate that reboot.

The `0.8.0` release closes Phase 7 after a later real Windows boot advanced the checkpoint identifier while task/configuration fingerprints persisted. Post-reboot services, user startup, all scheduled tasks, private Glances and collector samples passed. A pending-backup timestamp parser and AFFiNE quiescence race found by the first audit were corrected and revalidated before the final proof.

Handle Coolify as its own controller. Document upstream Linux support and prove any Windows adapter separately. Do not absorb dynamically managed projects into generic Compose ownership.

Native startup/scheduling and Glances are implemented for the reviewed interactive Windows Docker Desktop host. Optional VPN deployment remains Phase 8; native task definitions and configuration are fingerprinted across the explicit reboot workflow.

Exit: editing/compilation/session persistence, chat and call behavior where enabled, controlled deployment and reboot recovery evidence.

Exit achieved for the declared Phase 7 scope. Optional TURN remains disabled without relay/real-call proof, and blocked Coolify updates remain correctly blocked rather than being treated as completed deployments.

## Phase 8 — Remote access

First milestone, `0.9.0-alpha.1`: [read-only discovery and exposure mapping](remote-access-discovery.md) reads the applied connector configuration, correlates Docker/native origins and reduces Tailscale Serve metadata. The [reference record](validation/remote-access-discovery.md) maps 23 routes over 22 hostnames, identifies unavailable Glances and legacy-office origins and records the remaining policy/client gates. No route, credential, service or provider policy is changed. This completes discovery only; Phase 8 remains open.

Document dashboard-assisted and optional automated setup for user-owned DNS, tunnels, VPN, SMTP and OAuth. External credentials and changes require explicit user configuration. Test real clients and WebSockets, not just home-page HTTP status.

Second milestone, `0.9.0-alpha.2`: [public-access documentation](public-access.md) and an [optional Cloudflare handoff](cloudflare-tunnel.md) add disabled settings, private deterministic plans, selected-route verification and profile-gated secret-file Compose rendering. Native/offline-container ingress validation and three existing healthy-route comparisons passed. The [evidence record](validation/cloudflare-tunnel.md) retains the unavailable origins and fresh enrollment, policy, client and socket gates; no provider write or production route change occurred.

Third milestone, `0.9.0-alpha.3`: [optional VPN, SMTP and OAuth configuration](optional-integrations.md) adds independent disabled settings, private handoffs, native Serve routing audit, verified SMTP transport and bounded OIDC/offline GitHub metadata checks. The [reference record](validation/optional-integrations.md) identifies the existing VPN Host-routing gap and successful TLS/discovery checks without credentials or account changes. Owner policy/application configuration, actual private clients, email delivery and sign-in remain pending; Phase 8 is open.

Final validation candidate: [authentication, WebSocket and external-client checks](access-validation.md) now have eleven healthy selected server-network boundaries, a real AFFiNE ping/reconnect exchange and three owner-reported mobile client workflows. The [record](validation/access-validation.md) also retains a hosted external source receiving 403 for every selected application. Its access-policy intent is unverified; no stable Phase 8 completion is asserted while that gate remains unresolved.

Exit: local operation remains independent of the public-access provider; no internal database/admin endpoint is accidentally exposed.

## Phase 9 — Clean-machine portability and recovery

First milestone, `0.10.0-alpha.1`: [tagged-source portability](portability.md) separates five actual core bootstrap/filesystem targets from one full Paperless Linux amd64 recovery path. The [evidence contract](validation/portability.md) requires an independent encrypted snapshot/key consumer, nonempty content checksums, measured freshness/recovery interval and bounded fault guards. Windows has a local core preflight; release requires the separate hosted matrix. This starts Phase 9 without asserting that Phase 8's unresolved public-source gate has passed.

Second milestone, `0.10.0-alpha.2`: [private Windows bootstrap](windows-clean-install.md) supplies a verified app-local Python runtime without system Python, plus native Windows PowerShell 5.1/PowerShell 7 integrity and retry tests. The [record](validation/windows-bootstrap.md) distinguishes local/hosted bootstrap proof from the still-pending fresh desktop OS, Docker Desktop, content restore, browser and reboot exercise. No production VM or service lifecycle is changed.

Third milestone, `0.10.0-alpha.3`: [native Linux/macOS compatibility](linux-macos-compatibility.md) adds versioned/explicit interpreter selection, isolated imports and eight actual architecture/Python cases. The [evidence contract](validation/posix-compatibility.md) requires 28 checks per case, including real POSIX permissions/locks, interruption/resume and read-only host diagnostics. Linux application recovery remains separate; macOS Docker and broader ARM64 application recovery are unverified.

Integrated candidate, `0.10.0-rc.1`: [failure recovery and support review](phase9-recovery-review.md) adds real isolated process-crash/restore-fault tests, a private read-only hardware report and SHA256-locked historical evidence. Its readiness report preserves five unverified hardware/migration gates and returns incomplete until they are resolved. This review does not close Phase 9 or waive the earlier acceptance requirements.

Test Windows/Linux/macOS and each declared CPU architecture on appropriate machines. Mark unavailable test environments unverified; do not simulate a passing runtime result with a mock.

Rebuild on a clean machine from a tagged release, an encrypted off-host backup and the independent recovery key. Include power loss/interrupted upgrade, wrong secret, missing drive, unavailable registry, and insufficient-memory scenarios.

Exit: declared recovery-point and recovery-time measurements, content checksums, compatibility matrix, and documented limitations. Unsupported optional modules must be blocked clearly without breaking supported selections.

## Phase 10 — Production release

Post-RC1 [acceptance reconciliation](production-acceptance.md) admits the locked published scanner result for its original commit, retains historical proof identity and preserves nine open gates. It separates runtime references, custom-build bases and validation/build helpers without removing findings, and prioritizes isolated custom-output security work before broader recovery acceptance. This is a development follow-up with no live-service changes or stable promotion.

Handoff candidate **1.0.0-rc.1** consolidates [maintenance/recovery](maintenance-guide.md) and [all module/platform boundaries](release-support.md). It adds checksum-locked historical evidence custody with unchanged runtime checks and fresh source/package validation. This completes the documented handoff deliverable while preserving stable security, hardware, access and independent-user acceptance gates. Phase 10 remains incomplete until those results are reviewed; no production deployment is changed by the candidate.

Preparation milestone `1.0.0-alpha.1` adds [newcomer and operations guides](first-run.md), [reproducible tracked-source release kits](production-release.md), a dependency-reference inventory, blocked acceptance assessment and extracted-source CLI trials. Starting preparation does not waive Phase 8/9 acceptance or complete Phase 10. [The validation record](validation/production-release.md) preserves current evidence and pending review gates.

Review milestone `1.0.0-alpha.2` adds [maintained secret/dependency scanning, privacy and documentation findings](security-review.md), fixes the Portainer TLS trust path and records current blocking image findings. No existing hardware/access gate is waived.

Finalize install and operations guides, troubleshooting, annotated screenshots with synthetic data, upgrade/rollback policy, release checksums, dependency review and secret scans. Test the instructions as a new user.

Selected application milestone `1.0.0-alpha.3` adds the [new-user walkthrough](new-user-walkthrough.md), an actual Glance install/browser/export/restore rehearsal and a separate operator-managed image upgrade with injected health failure and fresh-root recovery. [Its evidence record](validation/operator-walkthrough.md) preserves the initial complete Linux execution and requires final-source evidence. It does not close independent human, full-catalog, fresh-machine or database-migration acceptance.

Stateful remediation milestone `1.0.0-alpha.4` adds [official-image comparisons and four bounded application upgrades](security-remediation.md), exact-version old-image recovery, Linux restore/restart corrections and current-default install/backup/recovery checks. The [validation contract](validation/security-upgrades.md) requires final-source hosted evidence. Upstream findings, untested candidate upgrades and wider acceptance remain open; the running homelab is unchanged.

Only label a platform/module combination supported when its evidence is complete. A stable core may coexist with clearly labeled experimental modules. Production readiness means defined support, tested recovery and observable failure handling—not a guarantee of zero bugs.

## Rules shared by every phase

- Keep the existing homelab untouched unless a separate request explicitly authorizes a specific change.
- Show what changed, what was tested, and what remains unverified.
- Scan the complete staged public artifact set; `.gitignore` alone is not a security control.
- Do not release a failed phase as complete. Use a clearly marked draft/prerelease if needed.
- Publish only approved repository content, never local inventory exports or recovery secrets.
