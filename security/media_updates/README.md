# Media dependency trials

The [workflow](../../.github/workflows/media-update-security.yml) is manual and read-only. Select `lidarr`, `bazarr`, `immich` or `all`. Each job requires its own empty GitHub-hosted Linux amd64 engine. The controller refuses Windows, self-hosted runners, remote contexts and existing containers. It does not change installer defaults, upload images, publish releases or use a production account.

1. Inspect [the pins](pins.json), the previous [media policy](../media_images/policy.json) and the [personal data trial](../personal_data/). Resolve immutable publisher digests and review the runtime and license changes before updating pins.
2. Run `gh workflow run media-update-security.yml --ref main -f profile=all`. Wait for the relevant **job** to succeed. A failed job can upload diagnostics and partial inventories. Keep them outside the accepted evidence.
3. Verify the workflow path, branch, event, producer commit and job conclusion through GitHub. For each successful job, use the Actions artifact API to save the original `media-update-PROFILE` ZIP privately. Record the artifact SHA-256 from GitHub. A ZIP created by repacking files will have a different digest.
4. From a trusted checkout with Python 3.12 or later, supply each ZIP path, full producer commit, HTTPS job URL and 64-character archive SHA-256 in that order. The offline reader opens files in memory, checks digests and identities and compares findings by package, ID and severity. The operator supplies the authenticated job metadata. A hash alone does not authenticate a job.

```sh
python -I -B security/media_updates/report.py --lidarr LIDARR_ZIP LIDARR_SHA LIDARR_JOB LIDARR_DIGEST --bazarr BAZARR_ZIP BAZARR_SHA BAZARR_JOB BAZARR_DIGEST --immich IMMICH_ZIP IMMICH_SHA IMMICH_JOB IMMICH_DIGEST
```

## Interpreting the comparison

Each runner freezes Trivy's databases for its own comparisons. A repeated finding in five manifests counts five times. Compare the original with the candidate within one job. The publisher column isolates the effect of a local build layer. The Immich server is a separate role because its version must match the ML service. Radarr stays fixed throughout the Bazarr trial.

The [prior comparison](../../docs/validation/node-dependency-security.json) supplies the other 36 roles. Their scan dates remain unchanged. New high or critical occurrences are retained even when aggregate counts fall. Any new findings require separate review. A clean targeted comparison cannot authorize a production upgrade or redistribution.

All credentials and content are synthetic. Media fixtures leave downloads, automatic searches and provider access disabled. The Immich trial uses CPU inference and a generated image. No GPU, model weights, owner libraries or live backups are needed. GitHub retains trial artifacts for 30 days. Archive them privately for longer-term verification.
