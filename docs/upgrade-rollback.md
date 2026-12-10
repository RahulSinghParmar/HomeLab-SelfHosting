# Controlled updates and rollback

Toolkit source updates and application/database updates have separate recovery boundaries. A new source ZIP never upgrades a live application by itself. Keep the previous reviewed source and private plans; validate new settings against the new catalog before using an adapter.

For applications, use the [central Docker update manager](docker-update-manager.md) only where its per-service recovery and ownership gates pass. It audits first and applies one exact target after a reviewed backup policy and full plan-ID confirmation. Unknown services, database updates and controller-managed resources are not automatically eligible. Use the [Coolify controller procedure](coolify-controller.md) for Coolify.

## Before an application change

1. Record the current image digest, Compose/build source, application version, database version and authoritative storage.
2. Read the target application's supported upgrade path and migration notes. Avoid an implicit `latest` or a database major-version leap.
3. Capture an application-consistent backup with required identities/secrets and verify an independent same-version content restore.
4. Rehearse the intended upgrade and rollback with disposable synthetic data. Define the maintenance window and the point after which writes must stop.
5. Apply only the reviewed service/version, then verify health plus the actual user workflow locally and through the intended remote client.

## On failure

Stop the affected write path through its controller, preserve logs and the failed target, and identify whether a migration ran. Restore the pre-change consistent backup into a fresh reviewed root using its matching application/database versions. Verify exact content and user access before a separately reviewed cutover. Retain the failed target and original backup until recovery is accepted.

Do not assume that changing the image tag back reverses database migrations. Do not merge old/new authoritative directories, overwrite a partial restore or remove named volumes to reset an incident. The current [Phase 9 review](phase9-recovery-review.md) explicitly leaves interrupted database upgrade/rollback unverified. This policy documents the procedure; it is not evidence that every application's upgrade path has passed.

## Rehearsed selected scope

The [Glance walkthrough](new-user-walkthrough.md) separates source/settings compatibility, a real image-version upgrade, an injected HTTP 503 health failure and a fresh-root recovery from the pre-upgrade backup. The [evidence record](validation/operator-walkthrough.md) states which host and checks actually passed. It does not reverse a database migration or certify another application.

The [four stateful security rehearsals](validation/security-upgrades.md) add specific application/version pairs. Kuma and Vaultwarden's current controllers accept only the exact documented historical image sets for rollback and choose those images from a verified backup; other historical pairs use the matching archived toolkit. Existing saved plans remain bound to their reviewed source/pins. Keep the old source kit and private inputs, create a new plan for a changed pin, and never edit a saved plan or backup manifest to bypass drift checks. No live cutover is performed by publishing this source release.
