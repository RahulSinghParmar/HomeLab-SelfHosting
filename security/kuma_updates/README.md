# Uptime Kuma dependency trials

The [manual workflow](../../.github/workflows/kuma-security.yml) compares two Linux amd64 runtime images on an empty GitHub-hosted runner. It reuses the pinned [Go baseline](../go_updates/README.md). No user account, database, application volume or Docker endpoint from an existing installation is an input.

## Reproduce

1. Review [the lock](lock.json), [offline installer](install.cjs) and [archive adapter](tar-compat.cjs). Check the public npm signatures, integrity values, license files and the MongoDB test image digest. The eight npm archives are extracted without installation hooks. The single historical DefinitelyTyped archive requires its exact named root, public key fingerprint and individual file hashes.
2. Use `gh workflow run kuma-security.yml --ref main` after reviewing the source. The trial rejects workstation execution, existing containers and remote engine overrides. It has read-only repository access, uses temporary Docker volumes and never pushes an image.
3. Require a successful job. Using GitHub Actions, verify the workflow, full source commit, branch, job URL and associated artifact. Save the original `kuma-update-kuma` ZIP privately before its 30-day expiry. Compare its byte size and SHA-256 with the authenticated artifact metadata.
4. Run the offline review from a trusted checkout with Python 3.12 or later. Supply the bare 64-character archive SHA-256. The verifier reads only the expected JSON files in memory.

```sh
python -I -B security/kuma_updates/report.py --kuma ORIGINAL_ZIP PRODUCER_COMMIT JOB_URL ZIP_SHA256
```

The reader checks the previous ledger, scan and inventory bindings, installed versions, immutable recipe inputs, runtime identities, monitor history, restore evidence and scope flags. A new high or critical package occurrence fails the comparison even when totals improve. A changed scanner database may require a new baseline review.

## Compatibility boundaries

- The application starts with `node server/server.js`. The candidate omits standalone npm and npx, including npm's bundled tar. This is a runtime image. Use a separate builder for package installation or source development. Do not use this image if you need npm-based maintenance inside the container.
- The archive bridge is limited to the six reviewed callers in the pinned image. A changed caller hash stops the build. It covers Node writable streams, sync extraction, promise extraction and callback creation on tar 8. Native compilation and npm installs are outside the trial.
- The standard recovery controller tests two HTTP monitors, invalid login, a private monitor and the single intended public status entry. It checks unchanged service restrictions, an in-place upgrade, restart and separate restores on both versions.
- A **separate** internal Docker network tests a scheduled MongoDB count through Kuma with a read-only account. A temporary MongoDB 8.0.40 instance holds synthetic input. No MongoDB port is published. Its test data is disposable. The two extra snapshots protect the stopped Kuma data volume including the monitor definition and history. The normal installer and backup policy retain their existing HTTP scope.
- A recovered monitor must retain its first heartbeat and produce a new successful heartbeat. The trial also verifies a rejected database login. Database credentials, application credentials, logs and backup bytes stay on the ephemeral runner. The public proof contains only reduced observations and backup hashes.

For a rehearsal rollback, keep the original image available, isolate the failed candidate and recover the pre-change backup into independent storage. Verify identity, visibility and a new successful check before resuming use. The workflow never deploys an image to an existing server.
