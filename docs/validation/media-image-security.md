# Optional media and helper image security

Phase 10 batch 4 compared 13 pinned publisher image pairs on GitHub-hosted Linux amd64. Six trial profiles passed 41 checks. The optional media applications used generated credentials, synthetic files and isolated Docker networks. The Windows host's read-only snapshots matched all 59 container IDs, image IDs and lifecycle records. Scans record critical and high package occurrences with a frozen advisory database per run. An occurrence can appear in multiple packages, images or shards. [Registry comparison](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/49041215852)

## Application upgrades and recovery

| Application | Tested version | Critical / high |
| --- | --- | --- |
| Bazarr | 1.6.2, publisher rebuild | 4 / 51 → 1 / 13 |
| Lidarr | 3.1.6.5079, publisher rebuild | 16 / 271 → 10 / 165 |
| Prowlarr | 2.7.0.5723 → 3.1.0.5799 | 10 / 184 → 0 / 55 |
| qBittorrent | 5.3.0 → 5.3.1 | 0 / 16 → 0 / 0 |
| Radarr | 6.4.4.10685 → 7.0.3.10918 | 10 / 203 → 0 / 86 |
| Seerr | 3.5.1 → 3.5.2 | 14 / 206 → 2 / 71 |
| Sonarr | 4.0.20.3014, publisher rebuild | 0 / 75 → 0 / 37 |

All seven candidates preserved representative state through an upgrade and restart across four cohorts and 32 checks. Each cohort restored its stopped pre-upgrade backup into a fresh original-version project. A separately initialized candidate produced a second backup and passed fresh-root candidate recovery and restart. SQLite checks ran on stopped databases. The shared-volume fixture verified exact bytes and an internal hardlink across independent restores. The old-version restore uses a pre-upgrade copy and should be rehearsed before adopting a new image. [Video tools](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/49042112646) · [Music and indexer tools](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/49042110291) · [qBittorrent](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/49042540508) · [Seerr](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/49042542939)

The Servarr fixtures check a protected API and a persistent application profile. Bazarr preserves the configured page size. qBittorrent checks access control, persistent preferences, disabled peer discovery and an empty task list. Seerr preserves its application title after initializing its own database. Its stopped Linux fixture removes only two verified current-log aliases before hashing the snapshot. The regular log files and database remain in the copy. External accounts, providers, trackers and real media workflows require separate owner-environment evidence. [Seerr logger](https://github.com/seerr-team/seerr/blob/v3.5.2/server/logger.ts)

## Unchanged publisher images and build helpers

| Image | Registry critical / high | Disposition |
| --- | --- | --- |
| FlareSolverr 3.5.2 | 43 / 3,473, identical digest | Explicit opt-in. The latest stable upstream tag resolved to the existing pin. |
| Jellyfin 12.4 | 1 / 142, identical digest | Same-version container archive restore and CPU direct play passed. |
| Playwright Noble 1.64.0 → 1.66.0 | 0 / 42 → 0 / 24 | Non-root Chromium session and attachment download passed. |
| Beszel Windows Go build stage | 0 / 20 → 0 / 0 | Candidate build input only. |
| Beszel Windows .NET 8 build stage | 3 / 92 → 0 / 29 | Candidate build input only. |
| Portainer nested Docker Engine 29.9.0 → 29.10.2 | 4 / 64 → 0 / 10 | Exact candidate previously validated with isolated Portainer in Batch 3. |

FlareSolverr still has the largest unresolved advisory count in this review. The historical RC1 scan used a different advisory snapshot. A future candidate needs a maintained publisher image, a fresh scan and a separate adoption decision. It remains optional in the media module. [FlareSolverr publisher release](https://github.com/FlareSolverr/FlareSolverr/releases/tag/v3.5.2)

Jellyfin authenticated and played a synthetic MP4 byte for byte, restored a built-in archive on the exact original image, and repeated playback after restart. The archive restored the user identity and library while the original media stayed on a separate read-only mount. The account API rejected a signed-out request. An earlier signed-out media response was inconclusive, so stream authorization remains outside this proof. GPU transcoding, native Windows and remote client playback also require their own evidence. [Jellyfin recovery job](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/49043289699)

The rebuilt Playwright helpers showed the same critical and high counts as their corresponding published bases. Chromium 156 and 160 each signed in as an unprivileged user, downloaded an identical private synthetic attachment and confirmed that a separate browser session was denied. Existing application-specific browser suites need separate validation with the new helper before its adoption. [Browser helper job](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/49043284110) · [Playwright container version matching](https://playwright.dev/docs/docker)

A lower count for a Beszel build stage does not provide evidence about the resulting Windows executable, its service identity or native hardware counters. The compatible Windows build and runtime still need direct validation. The nested engine evidence applies to the exact image inside the disposable Portainer test and is separate from Docker Desktop or any host engine. [Nested engine evidence](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48906247254/job/150409805089)

## Reproduce

Use the [disposable workflow](../../.github/workflows/media-image-security.yml) to repeat the full matrix or request a single profile such as `media-index`. It requires a GitHub-hosted runner and an empty local Docker engine.

```sh
gh workflow run media-image-security.yml --ref main --field profile=all
```

Download the selected successful job's artifact, verify its GitHub ZIP digest, and preserve its original producer commit. The independent verifier rebinds actual image IDs, scans, frozen advisory database hashes, SBOMs and restore evidence.

```sh
python -I -B security/media_images/verify.py --profile media-index --producer-sha ORIGINAL_PRODUCER_SHA --reports /absolute/private/batch4-media-index --output /absolute/private/media-index-review.json
```

The [machine-readable results](media-image-security.json) retain the exact provenance and remaining findings from the actual-image trials. The registry-only rows retain counts and hashes of the complete published scan artifacts. GitHub retains the raw artifacts for 30 days. See the [production acceptance review](../production-acceptance.md) for wider security, licensing, client and platform gates.

A source scan with the candidate lockfile in its standard location observed all three tracked browser lockfiles. It reported zero source dependency occurrences and zero unreviewed secret findings. The image and SBOM checks cover dependencies baked into the helpers separately. [Source scan](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/49043200378)
