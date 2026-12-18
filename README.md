# HomeLab-SelfHosting

Choose the apps you want to run on your own computer. The guided installer checks your local Docker engine, saves a private plan for each app and starts only the projects you confirm.

[Install locally](docs/local-install.md) · [Browse 21 modules](docs/README.md) · [Platform support](docs/release-support.md) · [Backup and recovery](docs/maintenance-guide.md)

## Start in one command

Download the [v1.0.0 installation ZIP](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/releases/download/v1.0.0/HomeLab-SelfHosting-1.0.0.zip), [verify the checksum](docs/first-run.md) and extract it. You need Python 3.12+ and a local Linux amd64 Docker engine with Compose v2. On Windows, start Docker Desktop and double-click **Start-HomeLab.cmd**. From a terminal, run the following command in the project folder.

```sh
python -I -B homelab_cli.py start
```

1. Pick apps by number or name. Try **Glance** first, or select **glance,kuma** for a dashboard and uptime monitoring.
2. Choose unused local ports and a new private folder outside Git.
3. Review the image digests and saved plan. Paste the full plan ID to launch each app. Press Enter to skip one.
4. Open the printed local URL. Keep each plan for status, restart and recovery.

**11 local profiles** cover Glance, Uptime Kuma, Beszel, Stirling-PDF, Paperless-ngx, AFFiNE, Nextcloud, Firefly III, Vaultwarden, Karakeep and Immich. The [installation guide](docs/local-install.md) includes port choices, planning without downloads and resuming skipped apps.

**[v1.0.0 release notes](docs/releases/v1.0.0.md)** — This release covers the local installer. Application profiles remain experimental. Use sample data and loopback access. [Production acceptance](docs/production-acceptance.md) remains open.

### Planning without Docker

Use [First run](docs/first-run.md) to prepare settings on Windows, Linux or macOS. Run `python -I -B homelab_cli.py catalog` for all 21 entries and their setup routes. The general planner writes no containers. Native services, public routes and Docker administration have dedicated guides.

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

Project files and bind mounts use the chosen folder. Docker manages named volumes separately. Keep credentials, documents, workspaces and recovery keys outside Git.

## Release status and contribution

[Current candidate image results](docs/validation/trixie-security.md) · [Security, privacy and dependency review](docs/security-review.md) records maintained scans, the Portainer TLS correction and current blockers. [Production release preparation](docs/production-release.md) describes reproducible source kits, checksums, static dependency inventory and the blocked stable-release assessment. Source ZIPs contain no container images, installed applications or private server data. The first-run rehearsal is an offline CLI exercise, separate from full application installation and hardware recovery.

See [the roadmap](docs/roadmap.md), [phase commands](docs/phase-prompts.md), [release history](docs/releases/README.md), [changelog](CHANGELOG.md) and [contribution guide](CONTRIBUTING.md). Report security issues through [the security policy](SECURITY.md).

Project source uses the [MIT license](LICENSE). Third-party applications retain their own terms; final dependency/license review remains an explicit release gate.
