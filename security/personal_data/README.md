# Personal-data image security candidates

This experiment builds, scans and exercises public candidate images on disposable GitHub-hosted **Linux amd64**. It does not deploy to the owner's server, edit module defaults, upload private configuration or promote images to a registry. Findings remain visible and stable approval remains false.

The [policy](policy.json) fixes seven same-publisher application stacks and their original image manifests. Database families remain PostgreSQL 14 for Immich, 18 for Nextcloud/Paperless, 16 for AFFiNE and MariaDB 10.11 for Firefly. Karakeep retains its authoritative SQLite/assets and rebuilds only its derived search index. Vaultwarden's unchanged upstream image is a revalidation, not an upgrade.

## Run and inspect

From a clean reviewed checkout, dispatch the [hosted workflow](../../.github/workflows/personal-data-security.yml):

```sh
gh workflow run personal-data-security.yml --ref main --field profile=all
# Or select immich, nextcloud, paperless, affine, karakeep, firefly or vaultwarden.
```

The runtime refuses Windows, self-hosted runners, remote engines and engines with existing containers. Only public curated contexts enter builds. Images, source archives and tools use immutable references/checksums. Each full profile scans the actual runtime IDs with its own frozen CVE/Java databases, emits before/after CycloneDX inventories and requires all 18 content/upgrade/recovery checks. A failed profile retains a failure report, not acceptance. Synthetic browser error screenshots are diagnostic evidence only.

`baseline_probe=true` and `functional_probe=true` are mutually exclusive diagnostic modes. They omit output security scans and **cannot** satisfy acceptance, even if their functional checks pass. Full-mode defaults keep both false.

Download the successful profile job's `personal-data-PROFILE` artifact into a separate private directory before its 30-day expiry. Verify the GitHub artifact ZIP SHA256 and preserve the original producer commit and member hashes. Do not mix reports from different runs. Then use the independent consumer:

```sh
python -I -B security/personal_data/verify.py --profile immich --producer-sha EXACT_ORIGINAL_PRODUCER_COMMIT --reports /absolute/private/personal-data-immich --output /absolute/private/new-immich-review.json
```

The consumer requires the exact full check set, actual app/database observations across five installations, source contexts/build arguments, runtime image identities, frozen databases, scans and matching SBOM envelopes. It rejects diagnostic substitutes, missing recovery, altered scope and fake upgrades. The verifier source and producer source are recorded separately. Re-review after recipe/input changes; never relabel old artifacts as newly produced evidence.

An observed local image ID is not a published pull reference. Candidate image bytes are not distributed by this experiment. Future adoption requires rebuilding the reviewed inputs, scanning the resulting IDs again and implementing the selected module's plan/backup intake before a controlled migration. Rebuild timestamps and contemporary vulnerability data can change outputs; historical counts are not a promise about a later build.

## Recipes and recovery boundaries

Signed frozen Debian security packages refresh only reviewed origins. PostgreSQL reported versions/major families and installed vector-library hashes must survive unchanged. The required `gosu` privilege-drop helper is rebuilt from checksum-bound maintained source with a fixed Go SDK; its module graph and license remain. No required helper is deleted to lower counts. Nextcloud uses the separate reviewed SMB recipe from [batch 1](../custom_images/README.md). Firefly's leaf recipe preserves PHP/nginx binary hashes while excluding only its verified extra nginx origin from the frozen Debian transaction. Publisher runtime users and explicit Compose restrictions remain.

Every full trial seeds actual synthetic content, makes a consistent pre-upgrade backup, upgrades the original state, verifies content/restart and performs a controlled outage. It restores the untouched original backup using the original image into a fresh project/storage root. A separate candidate installation creates its own content and backup and restores it independently. An unrelated reference container must stay unchanged; all owned containers, volumes and networks are removed afterward. No global pruning occurs.

These tests do not cover encrypted off-host vault recovery, interrupted schema migration, physical faults, non-amd64 execution, production scale, private documents, client compatibility or licensing clearance. The old binary is never started against migrated state. See the [retained results and limitations](../../docs/validation/personal-data-security.md) and [maintenance/recovery guide](../../docs/maintenance-guide.md) before considering a separately authorized adoption.
