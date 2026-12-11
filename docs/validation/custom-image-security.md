# Nextcloud and code-server custom-image security

Observed 2026-12-11. This batch builds and scans **actual custom outputs**, then exercises synthetic application upgrades and recovery on disposable GitHub-hosted **Linux amd64**. The candidates remain separate from application module defaults. No production deployment, private workspace, credential, database, route, scheduled task or resource limit is changed.

## Versions and package hardening

| Candidate | Reconstructed baseline | Hardened candidate |
| --- | --- | --- |
| Nextcloud SMB | Nextcloud 34.0.5 Apache plus `smbclient` and development headers | Nextcloud 34.0.7 Apache, signed Debian snapshot upgrades and runtime `smbclient` without adding SMB development headers |
| code-server | code-server 4.145.0 and Node 24.19.0 with the five locked public module context files | code-server 4.150.0, checksum-verified Node 24.24.0 / Go 1.27.5 / GitHub CLI 2.107.0, signed Debian snapshot upgrades, controlled extension updates, and no generated access configuration or unused privileged UID helper in the final image filesystem |

The [policy](../../security/custom_images/policy.json) pins publisher base/index digests, architecture manifests, Node archives and baseline context hashes. Candidate OS inputs use the reviewed `20261211T000000Z` official Debian and Debian-security snapshots. Package signatures and TLS verification remain enabled; only historical snapshot expiry checking is relaxed. Additional repository files, another snapshot date and unsupported Debian suites are refused.

The Nextcloud build explicitly requires Apache at least `2.4.72-1~deb13u1`. [Debian's advisory record](https://security-tracker.debian.org/tracker/CVE-2026-137827) identifies that patched distribution version. The earlier December 10 snapshot still contained Apache 2.4.71, so its results were superseded by a rebuilt and retested candidate. A reported fixed version was verified against the official snapshot index before selecting it; package validation was not disabled.

The reusable Nextcloud module currently uses an official image. Its separate SMB candidate reconstructs a previously reviewed custom recipe; this does not claim the module already deploys a custom image. Both baselines rebuild public recipes with contemporary package availability. They are **not byte-identical copies of previously deployed images**, and the live image bytes remain unscanned. No deployed image was exported or uploaded.

The developer candidate replaces the distribution Go/GitHub CLI packages with checksum-pinned archives from the [official Go download record](https://go.dev/dl/) and [official GitHub CLI release](https://github.com/cli/cli/releases/tag/v2.107.0). Its fixed UID 1000 entrypoint does not use the publisher's `fixuid`; that setuid helper and passwordless sudo configuration are removed. Arbitrary UID remapping through the publisher entrypoint is not supported by this profile.

## Actual-output results

Both independently verified profile jobs passed all **36 required application checks**. Their producer commits remain separate:

| Actual custom output | Before critical / high | Candidate critical / high | Packages before → after | Application checks |
| --- | ---: | ---: | ---: | ---: |
| Nextcloud SMB | 19 / 747 | **5 / 211** | 460 → 445 | **16 passed** |
| code-server developer environment | 18 / 423 | **9 / 245** | 1,180 → 1,322 | **20 passed** |

Nextcloud's [successful profile job](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48786909064/job/149989535210) ran on `87eccd5d764d5ee3de547a3a81a936d25f55c0a2`. That overall two-profile run failed because its earlier code-server sibling failed; only the green Nextcloud job is accepted from it. The corrected [code-server run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48793591686) passed on `694b83f184c4d45f3d9e10e7872502fc09a27c41`. Later code-server-only changes did not alter the tested Nextcloud recipe, package snapshot or required behavior. The independent verifier recomputed both complete context bindings against the reviewed recipes; no old report was relabeled.

The [current implementation source scan](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48793723458) on `694b83f184c4d45f3d9e10e7872502fc09a27c41` checked 128 commits plus source/release-kit surfaces, with zero unreviewed secret findings. Its two browser dependency locks reported zero vulnerabilities. Seventeen reviewed/redacted observations remain visible in the [exact reduced source proof](custom-image-source-security.json). This does not scan every compiler dependency or a future documentation commit.

Read-only local lifecycle snapshots matched for all **59 containers**, including image/identity, running/paused state, start time and restart count. No container was added, removed, restarted or replaced. Existing `homelab/`, `modules/` and `tools/` application/runtime inputs remain unchanged by this batch. The new code is confined to the separate security experiment, its tests and workflow; documentation and line-ending attributes are updated separately.

Counts represent package/advisory occurrences, not distinct exploitable vulnerabilities. No finding is suppressed or reclassified by this batch. Each profile freezes the CVE and Java database files for its own before/after pair; separate jobs are not assumed to share a database. CycloneDX inventories and license observations describe the actual outputs. Inventory generation is not legal clearance.

The [retained summary](custom-image-security.json) records original producer identity, actual image IDs, complete context hashes, database hashes, package totals, license observations, all candidate high/critical rows, required checks and artifact member/ZIP digests. It does not replace the full original reports or extend their coverage. Complete reduced reports and two SBOM envelopes per profile are available in the workflow artifacts for 14 days; download and privately retain them before expiry if their historical bytes are needed. Re-running later can produce different baseline packages, extension dependencies and vulnerability counts.

## What the application checks prove

Nextcloud's **16 required checks** cover nonempty WebDAV upload/download, real cron execution, an actual SMB3 synthetic file transfer, a quiesced PostgreSQL/authoritative-files backup, the observed 34.0.5 → 34.0.7 upgrade, unchanged effective runtime permissions/mounts/networks/limits, content after restart, a controlled candidate outage, original-version restore into a new project/storage root, and candidate fresh-install/backup/independent restore/restart. Supporting PostgreSQL 18 and Redis 8.2 image pins remain fixed throughout this experiment. A reference container must remain unchanged and owned test resources must be cleaned.

Code-server's **20 required checks** cover absence of baked access configuration and the unused privileged UID helper in the candidate filesystem, observed IDE/Node/Go/GitHub CLI versions, all 18 declared extensions, server-side C and Go compilation with expected output, saved source/settings/configuration/local/secure state, authenticated browser rendering of the source, logout protection, stopped-state backup of all four persistence scopes, upgrade with unchanged effective runtime restrictions, restart, fresh-root old-version recovery and separate candidate fresh-install/backup/restore/restart. The browser uses a real localhost origin without a browser security override; application authentication remains enabled.

Opening the earlier editor fixture allowed its extension set to drift despite the pinned build manifest. The candidate defaults now disable both automatic extension checking and updating; extension changes require a reviewed build/update rather than silently bypassing the manifest. The baseline fixture explicitly applies the same two owner settings before browser use, preserving the original five baseline build files. Candidate fresh-install checks use its actual new defaults. Existing owner settings are not overwritten or automatically migrated by these changes.

The setting check recognizes both legacy `false` and the current `"off"` value. [VS Code's configuration migration](https://github.com/microsoft/vscode/blob/main/src/vs/workbench/contrib/extensions/browser/extensions.contribution.ts) converts the former to the latter. An earlier test incorrectly rejected that valid migration; enabled, missing and unrelated values still fail. Candidate defaults use the canonical `"off"` value.

Fresh-root restores use the original pre-upgrade backup and original application image; they do not run an old binary against migrated state. Separate candidate restores use their own consistent candidate backup. Projects/storage are distinct but run on the same disposable hosted machine. These are not independent off-host encrypted-vault rehearsals. Plaintext synthetic backups remain runner-private and are never uploaded.

## Remaining limitations and promotion gate

Nextcloud's five remaining critical occurrences concern `liblmdb0` (three advisory rows), `libxml2` and `linux-libc-dev`. Code-server's nine concern the three mbedTLS libraries (two rows each), `libxml2`, `linux-libc-dev` and `openssh-client`. The scanner reports no fixed distribution version for these critical rows in the reviewed snapshot. That is not a claim that no upstream fix exists or that every row is reachable in this deployment. All high/critical candidate rows remain in the retained summary; medium, low and unknown totals remain visible too.

The compatible Apache, IDE, Node, Go and GitHub CLI changes and unused-helper removal improve the observed counts. Remaining distribution/package findings, transitive extension content, third-party license obligations, other images and non-amd64 application recovery still require review. No unreviewed fork, arbitrary ABI replacement, removed compiler feature or scanner suppression was used to clear the count.

These are bounded candidate results. ARM64 execution, clean Windows/macOS application recovery, production database compatibility, arbitrary SMB/Active Directory configurations, native PHP SMB extension support, interrupted schema migration, physical power/storage faults and external authentication/WebSocket policies are not certified here. A deliberate stopped container is not a migration fault. Code-server's transitive extension content is not completely checksum locked. No compiler or declared extension is removed merely to lower scanner totals.

The Go/GitHub CLI changes retain synthetic compiler/CLI behavior; they do not certify an owner's private projects or every language toolchain. Run those projects' own checks during a future isolated adoption review.

The global [production acceptance gate](../production-acceptance.md) remains blocked, and the immutable RC1 reports/assets remain unchanged. The original 54-reference image snapshot and this actual-output experiment are different inventories; do not subtract these counts from old totals or use the new tests to certify unchanged module defaults. Candidate promotion still requires an implemented module/plan/backup intake review and a separately controlled migration. No image push or automatic production promotion occurs in this workflow.

For any future owner-authorized adoption: retain the old exact image and matching toolkit, create and verify a consistent backup, restore actual representative content with the candidate and the deployment's database/storage profile, inspect the explicit Compose change, and validate health/content/authentication after cutover. Recover the old version into fresh storage from its original backup if validation fails. Do not reverse a database migration by editing only an image tag. See [maintenance and recovery](../maintenance-guide.md) and [controlled upgrades](../upgrade-rollback.md).

## Reproduce and review

From a reviewed checkout, dispatch only the disposable hosted [custom-image workflow](../../.github/workflows/custom-image-security.yml):

```sh
gh workflow run custom-image-security.yml --ref main --field module=all
```

The builder refuses Windows, self-hosted runners, nonempty engines and remote Docker overrides. Only the enumerated public context files enter its builds. No local server Docker command is needed to dispatch the workflow. A baseline diagnostic probe, failure report or partial scan cannot satisfy the independent verifier.

Download each completed successful **profile job's** `custom-image-nextcloud` or `custom-image-code-server` artifact into a separate private directory, verify the GitHub artifact ZIP digest, and use that profile's exact original producer commit. A successful module job is separate from its overall workflow conclusion; a failed sibling is never reported as a successful full run. From the clean reviewed source, verify each profile separately:

```sh
python -I -B security/custom_images/verify.py --module nextcloud --producer-sha EXACT_PRODUCER_COMMIT --reports /absolute/private/custom-image-nextcloud --output /absolute/private/new-nextcloud-review.json
python -I -B security/custom_images/verify.py --module code-server --producer-sha EXACT_PRODUCER_COMMIT --reports /absolute/private/custom-image-code-server --output /absolute/private/new-code-server-review.json
```

The verifier binds the full required check set, versions, source contexts, actual output IDs, scans and SBOM envelopes. It records its own reviewer source separately from the producer and refuses missing/duplicate checks, altered context/image bindings, mixed sources, diagnostic substitutes and expanded approval claims. Its successful result is `validated-candidate-with-open-security-gates`, never stable approval.
