# Documentation

**New here?** [Install locally](local-install.md) with the guided menu, or [plan without Docker](first-run.md). See the [latest image review](validation/trixie-security.md) for remaining limitations.

**1.0.0-rc.1 handoff:** [Maintenance and recovery](maintenance-guide.md) · [All 21 modules, platforms and known limitations](release-support.md) · [Release notes](releases/v1.0.0-rc.1.md) · [Evidence custody](validation/release-handoff.md). Stable production acceptance remains blocked; application adapters retain their bounded experimental profiles.

Use the post-RC1 [acceptance reconciliation](production-acceptance.md) and [machine-readable report](validation/production-acceptance.json) for completed scoped checks, nine remaining gates and the security/recovery work order.

The separate [Nextcloud/code-server custom-image review](validation/custom-image-security.md) records candidate build, package, upgrade and fresh-root recovery evidence. It does not change running deployments or module defaults.

Use the [personal-data application/database review](validation/personal-data-security.md) and its [image/recovery experiment guide](../security/personal_data/README.md) for the seven-stack follow-up, actual output scans and retained recovery boundaries.

Batch 3 follows Portainer, Kuma, Beszel, Matrix and Stirling-PDF through image, authentication and restore checks. [Control and utility security review](validation/control-image-security.md)

Batch 4 covers optional media application upgrades, original-version recovery and the remaining browser and build-image findings. [Media and helper security review](validation/media-image-security.md)

Review the outstanding candidate security findings, patch order and image licensing decisions before planning adoption. [Critical findings and license triage](validation/candidate-security-license-triage.md)

## Start safely

Read [the security, privacy, dependency and documentation review](security-review.md) for current scanner findings and release blockers.


Begin with [First run](first-run.md) and the [selected-application walkthrough](new-user-walkthrough.md), then use [daily operations](operations.md), [troubleshooting](troubleshooting.md) and [controlled updates/rollback](upgrade-rollback.md). [Production preparation](production-release.md) explains source kits and the remaining stable-release gates.


1. Read [architecture and boundaries](architecture.md).
2. Check [platform support](platform-support.md).
3. Follow the [planning guide](planning.md) to validate settings and inspect the host.
4. Review [safe execution](safe-execution.md) before running a module adapter.
5. Read the selected module guide and its validation record before applying a plan.

On a new Windows PC without Python, begin with [the private Windows bootstrap](windows-clean-install.md). Its [evidence record](validation/windows-bootstrap.md) separates CLI readiness from full fresh-machine application recovery.

For Linux and macOS, use [the POSIX compatibility guide](linux-macos-compatibility.md) and its [native evidence contract](validation/posix-compatibility.md).

Before closing Phase 9, review [failure recovery, hardware and the support matrix](phase9-recovery-review.md) and the [remaining acceptance gates](validation/phase9-readiness.md).

The general planner does not deploy applications. Existing deployments are not automatically adopted, upgraded or removed.

## Phase 4 modules

| Module | Operator guide | Validation |
| --- | --- | --- |
| Glance | [Starter module](glance-module.md) and [operations layout](glance-operations-layout.md) | [Layout and collector evidence](validation/glance-operations-layout.md) |
| Uptime Kuma | [Lifecycle module](kuma-module.md) and [desired-state configuration](kuma-configuration.md) | [Configuration and recovery evidence](validation/kuma-configuration.md) |
| Beszel | [Isolated module](beszel-module.md) and [Windows host adapter](beszel-windows-host.md) | [Hub/agent evidence](validation/beszel-trial.md) and [Windows evidence](validation/beszel-windows-host.md) |
| Stirling-PDF | [Module guide](stirling-pdf-module.md) | [Rotation and recovery evidence](validation/stirling-pdf.md) |
| Portainer | [Isolated-control guide](portainer-module.md) | [Permission and recovery evidence](validation/portainer.md) |

The combined decision and remaining gates are in [Phase 4 integrated validation](validation/phase4-integrated.md).

## Phase 5 modules

| Module | Operator guide | Validation |
| --- | --- | --- |
| Paperless-ngx | [Application-aware recovery module](paperless-ngx-module.md) and [encrypted vault](paperless-vault.md) | [Application recovery](validation/paperless-ngx.md) and [encrypted-vault evidence](validation/paperless-vault.md) |
| AFFiNE | [Application-aware recovery module](affine-module.md) and [encrypted vault](affine-vault.md) | [Application recovery](validation/affine.md) and [off-host recovery gate](validation/affine-off-host-recovery.md) |
| Nextcloud | [Application-aware recovery module](nextcloud-module.md) and [encrypted vault](nextcloud-vault.md) | [Local recovery evidence](validation/nextcloud.md) and [off-host recovery gate](validation/nextcloud-off-host-recovery.md) |
| Firefly III | [Application-aware recovery module](firefly-iii-module.md) and [encrypted vault](firefly-vault.md) | [Local recovery evidence](validation/firefly-iii.md) and [off-host recovery gate](validation/firefly-off-host-recovery.md) |
| Vaultwarden | [Application-aware recovery module](vaultwarden-module.md) and [encrypted vault](vaultwarden-vault.md) | [Local browser recovery](validation/vaultwarden.md) and [off-host recovery gate](validation/vaultwarden-off-host-recovery.md) |
| Karakeep | [Application-aware module](karakeep-module.md) · [encrypted vault](karakeep-vault.md) | [Local recovery](validation/karakeep.md) · [off-host recovery](validation/karakeep-off-host-recovery.md) |

Paperless, AFFiNE, Nextcloud, Firefly III, Vaultwarden and Karakeep now have application-aware and encrypted synthetic off-host recovery paths. The [Phase 5 encrypted recovery kit](phase5-recovery-kit.md) and [closure record](validation/phase5-closure.md) bind their consistency methods, nonempty fixtures, clean-runner semantic restores and restore-gated retention. The [owner-operated backup design](owner-operated-backups.md) remains disabled until private storage and key-custody choices are approved.

## Phase 6 media

The [media and acceleration foundation](phase6-media-foundation.md) defines authoritative originals, rebuildable derivatives, cache exclusions, manual heavy jobs and CPU-fallback acceleration gates. Its [validation record](validation/phase6-media-foundation.md) documents the read-only reference-host capability result. The [Immich recovery module](immich-module.md) proves exact original download, ML isolation and a quiesced PostgreSQL/protected-file backup. The [Immich encrypted vault](immich-vault.md) adds full-data-checked Restic storage and independent clean-runner recovery; see the [local evidence](validation/immich.md) and [off-host recovery record](validation/immich-off-host-recovery.md). The [selectable media-management module](media-management-module.md) adds eight explicit, digest-pinned integrations plus stopped-state synthetic recovery; see its [validation record](validation/media-management.md). The [Jellyfin module](jellyfin-module.md) adds explicit native/container selection, the [recovery trial](jellyfin-recovery.md) proves same-version restore/direct play, and the [encrypted recovery module](jellyfin-vault.md) protects application and owner-managed media separately. The [Jellyfin acceleration module](jellyfin-acceleration-module.md) adds measured Intel QSV with CPU fallback. The [Phase 6 media kit](phase6-media-kit.md) and [closure record](validation/phase6-closure.md) bind the final 0.7.0 contract and owner-adoption boundary.

## Phase 7 development, chat and native lifecycle

The [code-server development module](code-server-module.md) begins Phase 7 with a pinned multiarchitecture build, versioned extensions, copy-once editor persistence and a restricted loopback Compose renderer. Its [controlled migration](code-server-migration.md) adds encrypted reference-host recovery and cutover evidence. The [Matrix identity and recovery module](matrix-module.md) preserves the server name/signing key and proves synthetic room/message/media recovery. The separate [Matrix, Element and optional TURN integration](matrix-integration.md) validates the live HTTPS path and provides independent STUN/relay gates; its [validation record](validation/matrix-integration.md) keeps TURN uncertified while the dedicated DDNS credential is blocked. The [Coolify controller integration](coolify-controller.md) adds a safe controller handoff and Windows compatibility audit; its [validation record](validation/coolify-controller.md) keeps the 4.7.5 update blocked pending recovery, API and Reverb-migration proof. The [native Windows lifecycle module](native-lifecycle.md) verifies services, interactive startup, Scheduled Tasks, private Glances and reboot evidence; its [reference-host record](validation/native-lifecycle.md) includes successful current-boot, controlled-monitor and actual two-snapshot Windows reboot recovery for the completed 0.8.0 release.

## Operations and recovery

- [Docker update manager](docker-update-manager.md)
- [Coolify controller integration](coolify-controller.md)
- [Service requirements](services.md)
- [Backup and recovery design](recovery.md)
- [Owner-operated Phase 5 backup design](owner-operated-backups.md)
- [Phase 5 encrypted recovery kit](phase5-recovery-kit.md)
- [Public-access boundary](public-access.md)
- [Remote-access discovery](remote-access-discovery.md)
- [Remote-access exposure record](validation/remote-access-discovery.md)
- [Optional Cloudflare Tunnel module](cloudflare-tunnel.md)
- [Cloudflare Tunnel validation](validation/cloudflare-tunnel.md)
- [Optional VPN, SMTP and OAuth configuration](optional-integrations.md)
- [Optional integration validation](validation/optional-integrations.md)
- [Authentication, WebSocket and external-client validation](access-validation.md)
- [Remote-access acceptance record](validation/access-validation.md)
- [Tagged-source portability and clean recovery](portability.md)
- [Portability validation contract](validation/portability.md)
- [Security policy](../SECURITY.md)
- [Per-service runbooks](runbooks/)

## Project status

- [Roadmap and acceptance gates](roadmap.md)
- [Current inventory](inventory.md)
- [Discovery findings](discovery/findings.md)
- [Release history and version policy](releases/README.md)
- [Changelog](../CHANGELOG.md)

## Validation commands

```sh
python tools/validate_repository.py
python tools/validate_phase4.py
python tools/validate_phase5.py
python tools/validate_phase5_closure.py
python tools/validate_phase6.py
python tools/validate_phase6_closure.py
python tools/validate_phase7.py
python tools/validate_phase8.py
python tools/validate_phase9.py
python tools/check_publication.py --history
python -m unittest discover -s tests -v
```

Windows contributors should also run `./tests/Test-ReferenceCollector.ps1`. Validate the exact staged diff with `git diff --cached --check` before committing.
