# Isolated cross-spawn verification

The [manual workflow](../../.github/workflows/spawn-security.yml) compares application images on separate GitHub-hosted Linux amd64 runners. It has read-only repository access. No runtime configuration, customer files, image pushes, production updates or release jobs are involved.

## Reproduce the trial

1. Review the [signed dependency pin](lock.json) and the exact [installer](patch.cjs). The npm registry signature uses the existing [reviewed public key](../node_updates/lock.json). Verify the archive integrity, license and extracted file hashes before accepting another pin.
2. Run `gh workflow run spawn-security.yml --ref main -f profile=all`. A single run can select `affine`, `kuma` or `seerr` instead. The guard requires an empty hosted engine. Never run the trial against a workstation engine.
3. Check the commit, branch, workflow path and successful job conclusion in GitHub. Save the original `spawn-update-PROFILE` archive privately using the Actions artifacts API. Record its reported SHA-256. The workflow retains proofs and inventories for 30 days. Partial archives from failed jobs are diagnostic only.
4. From a trusted checkout, use Python 3.12 or later to check all three archives offline. Supply an original ZIP, full producer commit, public job URL and 64-character ZIP SHA-256 for each job. The metadata comes from the operator's authenticated GitHub session. Keep ZIP files intact.

```sh
python -I -B security/spawn_updates/report.py --affine AFFINE_ZIP AFFINE_SHA AFFINE_JOB AFFINE_DIGEST --kuma KUMA_ZIP KUMA_SHA KUMA_JOB KUMA_DIGEST --seerr SEERR_ZIP SEERR_SHA SEERR_JOB SEERR_DIGEST
```

The reader checks the original bytes and processes JSON in memory. It never executes archived files. It verifies each dependency path, the exact build inputs, two distinct image IDs per job, matched scanner data, runtime checks and fresh restores. New high or critical findings block acceptance even if the severity totals fall. A later advisory change can invalidate an expected baseline and requires fresh review.

## What changes in a candidate

- AFFiNE and Kuma rebuild the earlier [application candidates](../node_updates/README.md) first. New image IDs are expected on a rebuild. The review checks the prior recipe, signed inputs, retained dependency fixes and unchanged supporting services.
- AFFiNE updates its Yarn installation state. Kuma updates the project and installed npm lockfiles and the copy inside npm. Both keep the application version unchanged.
- Seerr updates the pnpm slot, its consumers, the lockfiles and npm's internal copy. The [additional Next.js check](seerr.cjs) requires all three original file hashes and an identical license before redirecting its versionless compiled directory to the signed pnpm package. A changed Next.js layout fails the build.
- BuildKit applies the final layer without network access or package lifecycle hooks. A separate capability-free, read-only container tests argument preservation and exit status under the inherited user. The scanner uses the actual output ID. No image is distributed.

The media title, monitor state and document content are synthetic. The evidence covers application recovery in disposable Linux storage. Windows batch execution, third-party media accounts, real user data, ARM64 and legal clearance are outside this trial.
