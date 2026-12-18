# HomeLab-SelfHosting

Build a local-first homelab with understandable service selection, private configuration, controlled operations and tested recovery boundaries.

**Current release candidate: 1.0.0-rc.1. Latest stable milestone: 0.8.0.** The [maintenance handoff](docs/maintenance-guide.md) and [21-module/platform support matrix](docs/release-support.md) are ready for review. Stable production acceptance remains blocked by security/dependency and wider recovery/access/user gates. This is a versioned blueprint with separately bounded experimental module adapters. The general planner does not install the complete catalog or take over an existing server.

## Start here

1. Follow [First run](docs/first-run.md) to verify the source ZIP, choose your platform and save private settings.
2. Review [supported profiles, experimental features and limitations](docs/release-support.md).
3. Open [the application documentation hub](docs/README.md) and choose one module's guide and validation record.
4. Use new isolated storage and synthetic content before considering a production migration.

For ongoing operation, use the [maintenance and recovery guide](docs/maintenance-guide.md). [Release notes](docs/releases/v1.0.0-rc.1.md) distinguish new package checks from historical application evidence; no running deployment is updated by publishing this kit.

The post-RC1 [acceptance reconciliation and prioritized closure plan](docs/production-acceptance.md) recognizes the completed RC1 source-scanner gate and preserves nine open gates. It does not modify the published release, waive requirements or operate live services.

Follow the [Nextcloud/code-server custom-image security review](docs/validation/custom-image-security.md) for separately tested hardening candidates, actual-output findings and recovery limits.

The [personal-data application/database review](docs/validation/personal-data-security.md) records the separate seven-stack security experiment, same-major database boundaries and independent recovery evidence. Candidates do not automatically change installed services or module defaults.

The control, monitoring, chat and utility profiles cover the pinned image candidates, authentication checks and isolated restore procedures. [Security batch 3 results](docs/validation/control-image-security.md)

The optional media review covers seven tested image upgrades, independent restores and the separate treatment of browser and build helpers. [Security batch 4 results](docs/validation/media-image-security.md)

For the current release review, see [packaged licenses](docs/validation/artifact-licenses.md), [cache and search components](docs/validation/companion-notices.md), [ARM64 publisher scans](docs/validation/arm-publisher-security.md) and [how to reproduce the image counts](security/reconcile/README.md). Third-party images and extension archives stay outside the source kit.

The [AFFiNE and Uptime Kuma review](docs/validation/node-dependency-security.md) records 27 successful application checks and a rejected build. The two candidates remain isolated while outstanding image, licensing and recovery requirements are addressed.

The [media security review](docs/validation/media-dependency-security.md) covers Lidarr, Bazarr and Immich ML. The three targeted candidates passed 34 checks and cleared 13 critical occurrences. The paired Immich server still has a critical finding, and Lidarr needs a supported runtime. Installer defaults remain unchanged.

The [cross-spawn review](docs/validation/cross-spawn-security.md) verifies five dependency updates in AFFiNE, Uptime Kuma and Seerr. The isolated candidates passed 35 checks, including original and updated recovery. The release remains blocked by outstanding acceptance requirements.

The [Go runtime review](docs/validation/go-runtime-security.md) covers four helpers in Uptime Kuma, Matrix Synapse and PostgreSQL. All 18 isolated checks passed. The updated Linux amd64 images cleared the reported Go findings. Installer defaults remain unchanged.

The [Kuma dependency review](docs/validation/kuma-dependency-security.md) covers the MongoDB driver and npm tar. The isolated runtime passed nine lifecycle checks and seven scheduled MongoDB observations. It excludes standalone npm and npx. Five critical OS package findings remain.

The [December 18 image refresh](docs/validation/critical-image-refresh.md) checked 40 candidate inventories against one vulnerability database. Five of the 62 critical package occurrences had a reported fix.

The [Paperless and Debian Trixie trials](docs/validation/trixie-security.md) cleared those five occurrences. Paperless, code-server, two Nextcloud configurations and Firefly III passed 90 isolated upgrade and recovery checks. The updated comparison still contains 57 critical occurrences across 18 advisories. Installer defaults remain unchanged and production approval stays open.

With Python 3.12 or later, run these read-only commands from the reviewed extracted source directory:

```sh
python -I -B homelab_cli.py --version
python -I -B homelab_cli.py catalog --json
```

No Python packages or administrator terminal are needed for offline planning. Windows users without Python can use [the private runtime bootstrap](docs/windows-clean-install.md). Linux/macOS users can use [the isolated POSIX launcher](docs/linux-macos-compatibility.md). Neither path installs Docker or changes system policy.

## Choose what to host

| Area | Modules and guides |
| --- | --- |
| Visibility | [Glance](docs/glance-module.md), [Uptime Kuma](docs/kuma-module.md), [Beszel](docs/beszel-module.md), [host collectors](docs/glance-operations-layout.md) |
| Documents and personal data | [Paperless-ngx](docs/paperless-ngx-module.md), [AFFiNE](docs/affine-module.md), [Nextcloud](docs/nextcloud-module.md), [Firefly III](docs/firefly-iii-module.md), [Vaultwarden](docs/vaultwarden-module.md), [Karakeep](docs/karakeep-module.md) |
| Media | [Immich](docs/immich-module.md), [Jellyfin](docs/jellyfin-module.md), [selected media management](docs/media-management-module.md), [acceleration](docs/jellyfin-acceleration-module.md) |
| Development and chat | [code-server](docs/code-server-module.md), [Matrix/Element](docs/matrix-integration.md), [Coolify controller](docs/coolify-controller.md) |
| Utilities and access | [Stirling-PDF](docs/stirling-pdf-module.md), [optional Portainer](docs/portainer-module.md), [Cloudflare handoff](docs/cloudflare-tunnel.md), [VPN/SMTP/OAuth settings](docs/optional-integrations.md) |

Support depends on the module, platform and declared evidence. An image pin or successful core CLI test does not certify application recovery, GPU support or production adoption. Optional controller integrations retain their own explicit permissions and gates.

## Operate and recover

- [Daily operations](docs/operations.md)
- [Troubleshooting](docs/troubleshooting.md)
- [New-user application walkthrough](docs/new-user-walkthrough.md)
- [Controlled updates and rollback](docs/upgrade-rollback.md)
- [Central Docker update manager](docs/docker-update-manager.md)
- [Application-aware recovery](docs/recovery.md) and [owner-operated backup design](docs/owner-operated-backups.md)
- [Public access](docs/public-access.md) and [security policy](SECURITY.md)

Choose installation/data/database/backup storage through private settings and reviewed module plans. One entry point preserves separate application databases, Compose projects, resource limits and recovery boundaries. It does not mean one giant shared container. Credentials, documents, workspaces and recovery keys stay outside Git.

## Release status and contribution

[Security, privacy and dependency review](docs/security-review.md) records maintained scans, the Portainer TLS correction and current blockers. [Production release preparation](docs/production-release.md) describes reproducible source kits, checksums, static dependency inventory and the blocked stable-release assessment. Source ZIPs contain no container images, installed applications or private server data. The first-run rehearsal is an offline CLI exercise, separate from full application installation and hardware recovery.

See [the roadmap](docs/roadmap.md), [phase commands](docs/phase-prompts.md), [release history](docs/releases/README.md), [changelog](CHANGELOG.md) and [contribution guide](CONTRIBUTING.md). Report security issues through [the security policy](SECURITY.md).

Project source uses the [MIT license](LICENSE). Third-party applications retain their own terms; final dependency/license review remains an explicit release gate.
