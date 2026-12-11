# Daily operations

Use the consolidated [maintenance and recovery guide](maintenance-guide.md) for the release handoff, controller-specific commands, suggested cadence and incident procedure. Check the [module/platform matrix](release-support.md) before changing an existing installation.

Keep one private operations record per application: installation and Compose location, image versions/digests, data/database locations, secret custody, backup location, restore instructions and supported access path. The [documentation hub](README.md) links the application-specific procedures. Private records and support bundles stay outside Git.

## Observe before changing

From the application's actual reviewed Compose directory:

```sh
docker compose config --quiet
docker compose ps
docker compose logs --tail 100
docker stats --no-stream
```

Logs may contain private names, routes or tokens. Inspect locally and redact a minimal excerpt before sharing. A healthy container is not proof that sign-in, sync, uploads, search or playback work; check the feature you rely on.

For toolkit-owned isolated adapters, use their documented `status` command and plan file. Do not assume a generic Compose command updates their ownership journal. Native Windows services, Glances/tasks and Coolify have separate controllers and [lifecycle procedures](native-lifecycle.md).

## Back up and restore

Follow the application's consistent capture procedure and [recovery design](recovery.md). Include the database, authoritative files, configuration, required identities/keys and exact source/image versions. Keep the encrypted off-host repository and independently recoverable key separate. A directory of backup files is not a successful recovery.

Restore synthetic content into a new project/root, verify exact content in the application and retain the result. [Owner-operated backup scheduling](owner-operated-backups.md) stays disabled until storage, retention and custody are reviewed. Do not delete originals, named volumes or old backups to reclaim space before a verified recovery.

## Change one service at a time

Use [controlled updates and rollback](upgrade-rollback.md). Record the maintenance time, backup identity, source/target versions and validation results. Coolify-managed resources must remain under Coolify's controller. Avoid whole-host unattended pulls, database major jumps and automatic adoption of unfamiliar state.

For an incident, preserve evidence and use [troubleshooting](troubleshooting.md). Source-code release packaging does not back up or restore your applications.
