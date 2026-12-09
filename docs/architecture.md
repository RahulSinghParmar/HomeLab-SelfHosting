# Architecture

## Two deliverables, kept separate

**Public blueprint:** reusable automation, reviewed templates, documentation, tests, and release metadata.

**Private installation:** selected services, actual paths, secrets, application data, encrypted backups, and machine-specific state. This stays outside the repository and is not uploaded by support or inventory commands.

```text
User: interactive wizard or reviewed plan file
                    |
         shared deployment coordinator
          /         |              \
 service catalog  platform adapter  operation journal
       |          /      |      \          |
 app modules   Windows Linux   macOS   health / recovery
       |
 separate Compose projects + explicit native integrations
       |
 private config / database storage / media / backup destinations
```

Use a Python 3.12+ coordinator with a small dependency footprint, PowerShell and POSIX-shell entry points, JSON plans, and Compose v2-compatible application modules. Exact tested tool versions will be recorded per release. Bootstrap scripts will check prerequisites and explain installation; they will not silently install system software or force reboots.

## Module contract

Each module will provide:

- A stable ID, upstream source, licensing notes, supported platforms and CPU architectures.
- Dependency declarations and owned resources; no global database shared across unrelated applications by default.
- Reviewed Compose/build templates and pinned image versions/digests per supported architecture.
- Configuration schema, required secret references, storage mappings, resource budget, and port requirements.
- Configure, validate, start, health, stop, backup, restore, update, and removal behavior.
- A human-readable runbook and synthetic content tests.

Internal dependencies such as PostgreSQL, Redis, or a migration job belong to their application's lifecycle. Cross-module integrations such as dashboard links are optional and must not force installation of unrelated apps.

The `0.6.0-alpha.5` AFFiNE adapter applies that boundary to a fresh four-service project: Redis, PostgreSQL, a successful one-shot migration and the long-running application. It binds the UI to loopback, isolates dependencies on an internal network, validates a rendered synthetic note with an ephemeral digest-pinned Chromium runtime, and carries PostgreSQL/config/storage plus required private inputs as one encrypted portable recovery unit. It remains separate from the general planner and from the existing personal deployment.

The `0.6.0-alpha.7` Nextcloud adapter applies the same ownership boundary to a fresh app/cron/PostgreSQL/Redis project. It proves a WebDAV file and real cron cycle, quiesces writes with maintenance mode plus stopped app/cron services, and treats the PostgreSQL archive, application database role, config, data, custom apps and themes as one recovery unit. Core HTML and Redis state are recreated from exact pinned images. A separate Restic layer encrypts only a verified staging backup, checks all repository data and supports path-independent clean-runner recovery without adopting the personal deployment.

The `0.6.0-alpha.9` Firefly III adapter owns a separate app/MariaDB/cron project. It binds only the app to loopback, keeps MariaDB and cron on an internal network, verifies a synthetic transaction plus attachment and treats the logical database dump, upload/export trees and required secrets as one recovery unit. Backup stops application writers, validates dump and live database commands independently, and restore uses one short-lived root helper with only `CAP_CHOWN` before returning the app to its non-root user. A separate Restic layer accepts only a verified staging set, checks every encrypted pack and supports path-independent clean-runner recovery without adopting or reading the personal finance deployment.

The `0.6.0-alpha.11` Vaultwarden adapter owns one separate app project and one ephemeral digest-pinned browser helper. It publishes only a loopback diagnostic port, creates/decrypts a generated secure note and exact attachment through the rendered Web Vault, then binds a built-in consistent SQLite snapshot to RSA keys, attachments, sends, private recovery inputs and browser evidence. Linux execution uses the numeric owner of the private host bind and an owner-matched private tmpfs while retaining dropped capabilities. A separate Restic layer accepts only that verified staging set, reads every encrypted repository pack and supports path-independent clean-runner recovery with a separately transported key. Restore initializes a new project and repeats rendered decryption/download after restart without inspecting or adopting the personal vault.

The `0.6.0-alpha.12` Karakeep adapter owns a separate app/Chrome/Meilisearch project and an ephemeral digest-pinned browser helper. It publishes only a loopback app port, creates a rendered searchable text bookmark and exact asset, and treats the quiesced SQLite database, asset tree and required secrets as authoritative. Queue state and the search index are excluded; a fresh restore starts empty derived state, triggers an authenticated reindex, then repeats rendered title, full-text search and byte-exact asset checks after restart. The built-in logical export is retained as supplementary evidence rather than represented as a full binary recovery source.

The `0.6.0-alpha.13` Karakeep vault wraps only a verified application backup in a checksum-pinned Restic repository. Operational and recovery keys use distinct private paths, inherited Restic variables are removed, raw error output is hidden, every repository data pack is checked, and a portable manifest binds the repository, snapshot, backup, bookmark, asset and logical-export fingerprints. Recovery on a separate clean runner rebuilds derived search state and repeats browser checks before retention can prune anything.

The `0.6.0-rc.1` integrated gate does not merge application lifecycles or data stores. It makes the six recovery workflows reusable and calls them concurrently from one manual review workflow, mapping one explicitly named secret per module. A machine-readable matrix enforces the shared Restic identity, vault API shape, retention policy, evidence paths and workflow controls. Each application still prepares and recovers its own encrypted artifact on separate runners.

The `0.6.0-rc.2` owner layer remains a disabled policy and deterministic plan, not a backup daemon. It validates two declared off-host filesystem repositories, two separately custodied offline key devices, conservative capacity, staggered scheduling requirements and adoption blockers without initializing storage or registering tasks.

Version `0.6.0` closes the Phase 5 public recovery-toolkit contract without combining application lifecycles. A separate closure matrix binds each application-consistency method and nonempty fixture to its clean-runner semantic proof. Production data, destinations, schedules and keys remain outside the repository and outside automatic adoption.

Coolify-managed proxy, sentinel, and generated applications must remain under their actual lifecycle owner. A single top-level command can coordinate them without relabeling or fighting the upstream control plane.

Version `0.8.0-alpha.3` implements that boundary as a read-only existing-instance adapter. It validates root/proxy Compose state, seven sanitized component identities, loopback dashboard health and control-plane backup presence. It has no apply or automatic-update operation, never adopts the generated proxy or Sentinel, and does not represent Coolify instance backup as protection for managed application databases or volumes.

Version `0.8.0-alpha.4` adds a separate code-server production-migration contract. Its public plan cannot execute a change; evidence is accepted only after a stopped-state encrypted backup, full repository-data check, independent restored runtime/compile/restart proof, Compose rollback copy, loopback cutover, local/public health and production restart. The reference execution preserves the four application state scopes rather than replacing a healthy workspace with the synthetic candidate state.

Version `0.8.0-alpha.5` adds a separate Matrix/Element integration contract. It binds the live HTTPS endpoints to the immutable Matrix identity, distinguishes Cloudflare Tunnel HTTP routing from direct TURN UDP/TCP, and requires external STUN, authenticated relay and real-call evidence when TURN is selected. A failed dedicated DDNS credential is represented as a blocker, never as an inferred relay success.

Version `0.8.0-alpha.6` adds an operator-controlled Docker update layer. Registry audits remain read-only; every mutable plan selects one audited Compose service, exact target image, reviewed backup scope and health policy. Coolify-generated, unknown and backup-unprepared services remain outside generic update ownership.

Version `0.8.0-alpha.7` makes that Coolify exclusion actionable: the central tool names the owning controller and runs a separate, read-only compatibility plan. It validates Windows/WSL/task/shim/resource-limit assumptions and the official stable target, but retains update ownership in the Coolify dashboard. The plan cannot become update-ready while upstream host support, encrypted instance recovery, active-deployment visibility or a crossed Reverb migration remain unresolved.

Version `0.8.0-alpha.8` retains that contract and normalizes the policy's Windows-style custom-Compose locator before joining it to a platform-local root. The correction was found by Linux/macOS CI and changes no live controller behavior.

Version `0.8.0-rc.1` adds a separate Windows native-lifecycle contract. It audits existing services, interactive startup, Scheduled Tasks, Docker Desktop, private Glances and dashboard samples without owning application data or performing a reboot. Hash-bound checkpoints distinguish observed current-boot recovery from the stronger owner-controlled two-snapshot reboot proof.

Version `0.8.0` closes that gate with an actual later Windows boot. It requires unchanged task/configuration fingerprints and full recovery of services, user startup, tasks, Glances and samples; the proof was produced after the owner restarted Windows, never by an automatic reboot command.

Version `0.9.0-alpha.2` extends read-only exposure discovery with a disabled optional Cloudflare handoff. Existing native services keep ownership; private route plans and a new profile-gated secret-file Compose definition are separate outputs. Selected configuration/origin checks do not enroll connectors, change provider state or certify external clients.

Version `0.9.0-alpha.3` adds a separate [optional integration contract](optional-integrations.md) for native Tailscale Serve, outbound SMTP and application OIDC/GitHub OAuth handoffs. It validates private references without credential reads, checks Host-aware origins, requires verified SMTP TLS and bounds issuer discovery. Application/provider writes and actual authentication/delivery remain separate owner steps; transport or metadata success does not close external acceptance.

The [access-validation contract](access-validation.md) separates credential-free anonymous boundary checks, actual public WebSocket transport, server-network observations, digest-checked independent workflow evidence and attributed owner client reports. Successful HTTP responses, empty filtered results and authenticated sessions have different semantics. Unknown source policy or a failed hosted workflow keeps the automatic acceptance gate open.

Version `0.10.0-alpha.1` adds [tagged-source portability](portability.md). The current coordinator and immutable released application source occupy separate checkouts. Actual core execution, independent encrypted application recovery and declared fault guards produce distinct proof types; partial supported selections remain usable. No planning result enables production execution or treats core ARM64 execution as application recovery certification.

Version `0.10.0-alpha.2` adds an explicit [private Windows CLI runtime](windows-clean-install.md). A native PowerShell bootstrap verifies the pinned upstream ZIP and extracted bytes before isolated Python execution, keeps storage outside Git and never installs Docker/WSL or changes system PATH. The original system-Python launchers remain available. Bootstrap success is separate from full fresh-Windows application and reboot recovery.

Version `0.10.0-alpha.3` adds [native POSIX compatibility](linux-macos-compatibility.md) on the exact controller commit. Eight architecture/interpreter cases exercise isolated shell startup, private filesystem primitives, process-interruption resume and read-only host checks. Their strict `verify-posix` proof contract stays separate from the immutable v0.8.0 application-recovery contract.

Version `0.10.0-rc.1` adds [failure recovery and readiness review](phase9-recovery-review.md). Actual synthetic process faults use immutable application source in a separate checkout; SHA256-locked historical reports retain their original scope. Hardware observations do not enable deployment, and missing machine/migration evidence keeps the phase assessment incomplete.

## Planned user workflow

In 0.3.0, `python -m homelab configure`, `validate`, `doctor` and `plan` are implemented. See the [planning guide](planning.md). They save explicit settings/reports and query the host read-only; they do not implement the deployment coordinator, ownership journal or recovery system shown above. The complete workflow remains a design target:

Version 0.4.0 adds the separate `sandbox plan/apply/status/retire` interface for a synthetic **file-based** module. It implements local ownership, private permissions, reusable secrets, process locking and ordered journal transitions without Docker or application execution. See [safe execution](safe-execution.md) for the explicit boundary and interruption cases that require manual review.

Version 0.5.0-alpha.1 adds a separate experimental `glance` adapter for a fixed starter configuration, a cached digest-pinned image and a new local project. This first Docker adapter is not wired to the general wizard/apply workflow. See [Glance module](glance-module.md) for ownership checks, recovery limits and Windows-only live evidence.

Version 0.5.0-alpha.2 adds a separate `kuma` adapter: two synthetic HTTP checks, one explicitly selected status-page monitor, private generated credentials and a dedicated named data volume. Backups require stopped owned services and preserve the complete application data plus credentials, checksums and semantic evidence. Recovery creates a new project/volume and verifies content; it never overlays an existing deployment. These local snapshots are sensitive and unencrypted, not an off-host disaster-recovery system. See [Kuma module](kuma-module.md).

Version 0.5.0-rc.1 integrates the five independently gated Phase 4 adapters without collapsing their lifecycles. `glance`, `kuma`, `beszel`, `stirling` and opt-in `portainer` each keep separate plans, ownership labels, storage, confirmation tokens and recovery evidence. This is a release candidate for the bounded adapters, not permission for the general planner to deploy applications or adopt existing services. See the [integrated validation record](validation/phase4-integrated.md).

Version 0.6.0-alpha.1 adds a separate `paperless` adapter. It proves one nonempty document through upload, search, metadata edit, application quiesce, exporter plus PostgreSQL/filesystem capture, independent importer recovery and restart. Sensitive snapshots remain local plaintext staging until the separately gated encrypted restic layer and independent key recovery pass. See the [Paperless module](paperless-ngx-module.md).

Version 0.6.0-alpha.2 adds the separate `paperless-vault` adapter around that verified staging contract. It validates a checksum-locked restic 0.19.1 Windows amd64 binary, separates key references from repository/state, stores and checks encrypted data, requires a successful decrypted content verification before protection, and gates retention on that restore. Its same-machine trial does not claim off-host or clean-machine disaster recovery. See the [Paperless encrypted vault](paperless-vault.md).

Version 0.6.0-alpha.3 adds a portable manifest that binds repository, snapshot and application-backup identities without carrying source paths or secrets. A manually dispatched two-job workflow stores the encrypted synthetic repository as an immutable hosted artifact while injecting its test key independently from repository secrets. A fresh Linux amd64 runner repeats the full repository check, decrypts the exact snapshot, imports it into a new Paperless project and verifies restart persistence. This is mechanism evidence, not adoption of the household deployment or durable production backup storage.

```text
bootstrap.ps1 or bootstrap.sh
  -> doctor: OS, architecture, runtime, resources, storage, port conflicts
  -> configure: select apps, paths, budgets, access mode, recovery strategy
  -> plan: show exact proposed operations and required privileges
  -> apply: confirm reviewed plan, deploy dependencies, validate each app
  -> status: display health, URLs, storage and backup status
```

Future commands include `apply`, `status`, `backup`, `restore`, and `update`. The implemented noninteractive settings path uses the same validation as the wizard. Only fresh-install intent is accepted; a Phase 2 plan has no executable operations.

### Required operating modes

| Mode | Meaning | Safety boundary |
| --- | --- | --- |
| Fresh install | New empty services and new credentials | Refuse occupied paths/projects/ports |
| Restore | Recover existing identity and content | Match backup manifest, versions, keys, and ownership |
| Replica | Independent copy for testing or another owner | New external identity; outbound jobs and notifications disabled |
| Adopt | Bring an existing deployment under management | Explicit approval after evidence-backed diff and backup |

Adoption is a separate later capability. The first installer must not identify a matching container name and assume it owns it.

## Deterministic and resumable execution

- Resolve selection and dependencies before changes; validate the entire plan first.
- Detect local versus remote Docker contexts and refuse ambiguous host-path mapping.
- Record plan hash, module versions, image digests, created resources, and completed steps in a private journal.
- Use an installation lock; prevent concurrent apply, backup, and upgrade jobs for the same app.
- Reuse generated credentials on retry; never rotate credentials implicitly.
- Re-running an unchanged plan should make no unnecessary changes.
- Resume only after checking real state; a journal entry is not proof of successful deployment.
- On failure, stop dependent operations, preserve diagnostics without secrets, and offer a scoped recovery action.
- Removal preserves data by default. Data deletion must name exact resources and require separate confirmation.

## Storage choices

| Category | Default design | User choice |
| --- | --- | --- |
| Templates and generated config | Private installation directory | Separate from this Git checkout |
| Database data | Application-specific named volumes on Linux-backed Docker storage | Expert bind mounts only where tested and upstream-compatible |
| Media and documents | Dedicated mapped data paths | SSD/HDD and per-app overrides |
| Backups | Separate destination, then encrypted off-host copy | Local disk, removable drive, or configured remote repository |
| Secrets | Protected local files and separate encrypted recovery bundle | Explicit secret provider later |

A named volume does not independently choose a Windows drive. Its physical location follows Docker Desktop's Linux disk storage. Changing that disk location is a separate Docker operation, not an installer promise. On Linux, path permissions and user/group IDs must be validated. On Desktop, check file sharing, VM storage, and host filesystem semantics.

Docker recommends Linux-backed storage for performant WSL workloads; blindly putting database files on arbitrary Windows bind mounts is not an equivalent choice. [Docker WSL best practices](https://docs.docker.com/desktop/features/wsl/best-practices/).

## Resource and network policy

Global Docker/VM memory limits and per-container limits are different controls. Offer measured presets and a combined budget with host headroom; do not assume every computer matches the reference machine. ML, OCR, browser workers, and large compilation jobs require explicit concurrency choices. GPU support is opt-in and must pass hardware, driver, runtime, and application checks.

Publish local application endpoints on loopback by default. LAN access is a distinct explicit choice with firewall guidance. Backend databases and caches remain internal. Do not attach every application to one flat network. Tunnel access uses a narrowly scoped network or documented host connection.

Compose dependency ordering alone does not establish readiness; modules need meaningful health checks and application-level tests. [Compose service specification](https://docs.docker.com/reference/compose-file/services/).

## Secrets and configuration

Generate fresh cryptographic secrets on new installations. Store only references in plans; never values in command lines, logs, CI, or public examples. Prefer mounted secret files where the application supports them. Compose secret mounts are not an encrypted backup vault. [Docker Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/).

Export nonsecret settings separately from a portable encrypted secret bundle. Windows-account-bound protection alone cannot be the disaster-recovery strategy for a failed Windows machine.

## Repository layout

```text
catalog/             sanitized module inventory
examples/            design plans, never real credentials
homelab/             implemented Python settings, doctor and planner
homelab_cli.py       entry point usable from another working directory
bootstrap.ps1/.sh    prerequisite-only platform launchers
docs/                architecture, runbooks, phases, release evidence
tools/               implemented repository validation
tests/               implemented regression tests
.github/workflows/   static validation, not deployment
```

The `modules/glance` directory contains the experimental starter and image lock; `modules/uptime-kuma` contains its image lock and original bounded API client. Later modules, execution adapters and disposable integration fixtures are added only when implemented. Empty folders and placeholder installers are not capabilities.
