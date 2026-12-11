# Maintenance and recovery guide

**Release candidate: 1.0.0-rc.1. Stable production acceptance is blocked.** Use the [module/platform matrix](release-support.md) before installing or updating a service. This source release changes no running server. The toolkit supports reviewed planning and bounded adapters; it is not an unattended installer for the whole catalog.

## Keep one private operations record

For each application, record its owner/controller, toolkit release and source checksum, project name, Compose files or native service/task, exact image digests, database major, storage identities, port, access policy, backup/snapshot identity and last successful content restore. Record where keys can be recovered, without copying their values into the record. Store this outside Git, separately from the public source kit. Keep a second recoverable copy of the record and recovery key away from the server.

| Deployment owner | How to operate it |
| --- | --- |
| Toolkit-created isolated project | Use its saved, source-bound plan and the matching module commands. Read the module's `--help` and recovery guide. Raw Compose changes can leave its state journal inconsistent. |
| Existing owner-managed Compose project | Use its real project directory, complete Compose file set and original environment. Do not substitute a template for the live configuration. |
| Coolify-managed application/proxy/sentinel | Use Coolify's controller and supported update path. The toolkit adapter audits and hands off; it does not take ownership. |
| Native Windows service or scheduled task | Use the recorded service/task owner and lifecycle runbook. Preserve service identity, startup settings, data paths and hidden background launch configuration. |

## Routine checks

For an owner-managed Compose project, run these from its actual project directory. Add its normal `-f` and `--project-name` options when applicable:

```sh
docker compose config --quiet
docker compose ps
docker compose logs --tail 100
docker stats --no-stream
```

Inspect logs locally: they can contain credentials, document names and private routes. Container health is one signal. Also test the feature you use: sign-in, a disposable upload/download, note sync, search, WebDAV or playback. Compare storage free space and idle memory with your own baseline. An AFFiNE migration container that exits successfully with code 0 is a normal one-shot job; a nonzero exit needs investigation.

| When | Action | Evidence to keep privately |
| --- | --- | --- |
| Daily or after a change | Health, application workflow, free space, backup age | Time, selected project, pass/fail and minimal redacted error |
| Weekly | Check the encrypted repository's actual data; review backup failures and restore age | Repository/snapshot identity, full-data check result |
| Monthly and before a significant upgrade | Restore representative nonempty content into a separate project/root; open or download it | Source/target versions, content/hash result, elapsed recovery time |
| Before retention or storage replacement | Verify an independent copy, usable recovery key and application restore | Physical storage identity and recovery verification |

These are owner-operated recommendations. Publishing this guide creates no scheduled tasks, alerts or background jobs. [Backup scheduling](owner-operated-backups.md) remains disabled until the owner approves the storage, budget, retention and key-custody plan.

## Start, stop and restart

For owner-managed Compose projects, `docker compose start`, `stop` and `restart` operate existing containers. `docker compose up -d` reconciles configuration and can recreate containers; `docker compose down` removes containers/networks while retaining ordinary named volumes unless destructive options are supplied. Bind-mounted data still needs its own protection. Use toolkit module commands for journal-managed projects.

Do not use `down -v`, whole-host pruning or blanket permission changes as troubleshooting. Confirm which project and storage roots a command affects before running it. A missing drive must not silently become a new empty data directory.

## Controlled updates

1. Read the selected application's release notes and [supported profile](release-support.md). Choose an exact version/digest, compatible database major and maintenance window. A registry's newest tag is a discovery result, not an update approval.
2. Export the owner configuration and make an application-consistent backup. Check the encrypted repository and restore into a separate root using the old matching version. Keep the previous toolkit source, plans and image identities.
3. Validate configuration, capacity, available images and recovery storage. Keep external traffic, email, webhooks and scheduled work disabled in rehearsals.
4. Rehearse the candidate with synthetic or an authorized private copy. Test sign-in, actual content, restart persistence and a fresh-root recovery from the pre-update backup.
5. Update only the selected production project through its owner. Verify local and intended public/client paths before accepting writes. Record the result and the rollback decision deadline.

The [central update manager](docker-update-manager.md) starts with a read-only audit:

```sh
python -I -B homelab_cli.py docker-updates audit --help
python -I -B homelab_cli.py docker-updates audit --policy /absolute/private/update-policy.json --project selected-project --online --output /absolute/private/new-audit.json
```

Create the private policy through that guide first. The audit does not deploy. Application-consistent backup gates, explicit selection and controller handoff still apply. Avoid blanket `docker compose pull` across the server. A database rollback restores the old consistent data into a fresh root; starting an old binary on a migrated database is not rollback. Writes accepted after the backup need a separate reconciliation decision and may otherwise be lost. See [upgrade and rollback](upgrade-rollback.md).

For custom images, preserve the build context, base/platform digests, tool archive checksums and extension manifest alongside the image ID. Use the [Nextcloud/code-server custom-output procedure](validation/custom-image-security.md) to rebuild, scan and verify actual content/recovery in isolation; its candidates do not automatically replace module defaults. The developer candidate uses explicit extension updates, with both legacy `false` and canonical `"off"` recognized as disabled.

For personal-data stacks, use the separate [application/database candidate procedure](validation/personal-data-security.md). Keep PostgreSQL/MariaDB families and vector extensions explicit, preserve the original consistent backup and matching toolkit, and verify original-version recovery in fresh storage before any future adoption. A signed OS/helper refresh is not a database major migration, off-host recovery proof or permission to update a live stack.

## Backup contents and restore path

The [support matrix](release-support.md#application-recovery-map) links each module's procedure. A source ZIP, Compose export, Docker volume copy or successful encryption command alone does not prove application recovery.

1. Capture the application-consistent set, including authoritative files, database, configuration and required identity keys. Stop/quiesce writers exactly as the module requires.
2. Encrypt and copy it to owner-managed independent storage. A different drive letter or another folder on the server does not establish off-host recovery. Keep a separately recoverable key; do not publish it or pass its value on a command line.
3. Run the module vault's full-data `check`, decrypt to a new private directory, then restore into an independent project/root with the matching toolkit and application version.
4. Verify actual nonempty content and restart persistence. Use browser rendering/decryption, exact download hashes, search, transaction/receipt checks or direct play as required by the module. Retain the result with snapshot and source identity.
5. Preview retention only after the gates pass. The proposed policy is **7 daily, 4 weekly and 3 monthly** snapshots. Deletion/pruning is a separate explicit operation; keep the recovery-verified snapshot. Consult the selected vault's `retention-preview --help` and module guide rather than applying a generic destructive command.

For example, [Paperless vault](paperless-vault.md) documents `paperless-vault check`, `restore`, `recover-off-host` and `retention-preview`. Each command requires its own private plan and custody inputs. Other vaults have their own contracts. Test access to the recovery key from the recovery device, not just the running server's credentials.

## Incident and hardware replacement

Preserve the failing root and minimal private logs. If a mount, storage identity, schema or backup integrity check fails, stop writes through the owning controller. Do not initialize a replacement empty directory over the expected data path, edit a backup manifest or repeatedly retry a partial restore in place.

On the recovery machine, verify the source ZIP and tool checksums, platform eligibility, physical storage identities, private permissions and spare capacity. Recover the encrypted repository and independent key. Restore into a new root/project, validate actual content, then deliberately change the access route. Keep the old root quarantined until recovery is accepted. Recreate native tasks/services from the recorded owner configuration only after their data paths are verified. [Clean Windows recovery](windows-clean-install.md), [Linux/macOS boundaries](linux-macos-compatibility.md) and [hardware/failure gates](phase9-recovery-review.md) explain what remains unverified.

## Resource and access tuning

Measure idle and active usage before changing limits. Docker/WSL memory ceilings are not permanent reservations; host-wide capacity and per-container limits are separate controls. Leave headroom for Windows, databases and burst activity. Keep Immich machine learning separately bounded. Do not start bulk thumbnail regeneration, OCR, indexing or cleanup as part of a routine health check.

CPU operation is the default. [GPU checks](jellyfin-acceleration-module.md) are conditional on the actual host, driver, codec and application; a visible GPU does not establish supported acceleration inside Docker Desktop. Preserve a measured CPU fallback. Unavailable telemetry must be shown as unavailable, not zero.

Keep admin/control endpoints private unless an explicit exposure policy is reviewed. Docker-engine access grants broad control. Preserve application authentication behind tunnels, use the documented WebSocket/client checks and review [remote access](public-access.md). Recoverability, authentication and owner approval remain necessary even on a trusted LAN.

## Reporting and release custody

Use [troubleshooting](troubleshooting.md) for a reduced support record: toolkit version/source, platform, selected module, exact image versions, safe stage/error class and whether a separate-root restore passed. Share no raw environment, tokens, databases, document contents or recovery keys. Preserve immutable source kits/checksums alongside the private operations record. Follow [release notes](releases/README.md) for changes; never replace an existing tag to correct a release.
