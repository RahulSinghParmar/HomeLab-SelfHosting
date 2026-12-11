# Personal-data application and database image security

This post-RC1 batch evaluates seven public application stacks on disposable GitHub-hosted **Linux amd64**. It keeps module defaults, live services, owner data, credentials, routes, scheduled tasks and resource allocations unchanged. Candidates are not pushed to a registry or automatically adopted. Stable production approval remains false.

## Candidate selection and hardening

The [policy](../../security/personal_data/policy.json) fixes publisher image/index digests, application versions and the original module manifest hashes. Registry metadata and official releases were refreshed before selecting candidates. A moving tag is never used as the runtime identity. The initial official-base comparisons identify work; acceptance requires scans of the actual final images and complete functional/recovery evidence.

| Stack | Reviewed application pair | Database boundary |
| --- | --- | --- |
| Immich | 3.3.5 → 3.4.2; server and separately limited machine learning | PostgreSQL 14, retained `vector` and `vchord` |
| Nextcloud | 34.0.5 official → 34.0.7 rebuilt SMB candidate | PostgreSQL 18 Alpine |
| Paperless-ngx | 3.5.1 → 3.6.0 with signed OS refresh | PostgreSQL 18 Debian |
| AFFiNE | 0.27.4 → same application release with signed OS refresh | pgvector/PostgreSQL 16 |
| Karakeep | 0.34.1 → 0.36.0; browser/search supporting images refreshed | SQLite and assets retained; derived Meilisearch index rebuilt |
| Firefly III | 6.7.15 → 6.7.17 with signed OS refresh | MariaDB 10.11 |
| Vaultwarden | 1.37.5 Alpine → exact same image | SQLite; unchanged-image revalidation |

Debian updates use the signed `20261211T000000Z` Debian/Debian-security snapshots with TLS and package signature validation. Only historical snapshot expiry checking is relaxed. Foreign origins are refused. Database overlays disable only the verified PGDG source, preserve the PostgreSQL version and vector-library bytes, and exercise the installed extensions. This avoids treating a PostgreSQL major migration as an OS patch. Firefly's separate leaf recipe recognizes only its publisher's nginx origin and requires unchanged PHP/nginx binary hashes during the Debian refresh.

The required database `gosu` privilege-drop helper is retained. The latest upstream 1.20 binary still embedded Go 1.24.6 when inspected, so downloading that binary was not accepted as a Go security fix. Instead, the candidate rebuilds maintained 1.20 source at the exact policy commit, verifies its archive checksum and original module graph, and compiles with digest-pinned Go 1.27.5. The runtime license is retained. No arbitrary fork, required-helper deletion or dependency graph override clears a scanner result.

Nextcloud's application uses the [batch 1 SMB recipe](custom-image-security.md), including the patched Apache requirement. This batch's baseline is the official module image, whereas batch 1 reconstructed a custom SMB baseline; their before counts describe different images. Each resulting image is scanned by its actual runtime ID, including custom application and database overlays. Cache, search, cron, browser and machine-learning roles are included in their stack's declared coverage.

## Accepted actual-output results

The [retained machine-readable derivative](personal-data-security.json) currently accepts four full profile jobs, **72 checks**. AFFiNE, Karakeep and Firefly remain pending full evidence intake; a successful diagnostic is not included in these figures.

| Accepted stack | Before critical / high | Candidate critical / high | Checks |
| --- | ---: | ---: | ---: |
| Immich, four image roles | 42 / 659 | **8 / 467** | 18 |
| Nextcloud, three image roles | 18 / 774 | **5 / 214** | 18 |
| Paperless, three image roles | 18 / 605 | **4 / 195** | 18 |
| Vaultwarden, unchanged image | 0 / 9 | **0 / 9** | 18 |

These are stack sums of package/advisory occurrences, including supporting images. They are not unique vulnerabilities. Exact per-role/all-severity totals, package inventories and unresolved candidate high/critical rows remain in the derivative. No finding is suppressed or subtracted from the old RC1 inventory.

Nextcloud ([full run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48835134570)), Paperless ([full run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48835140285)) and Vaultwarden ([full run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48835452292)) retain producer `e9ade3adf1d5a75506e8d83f0d9a68083a394af5`. Immich's [full run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48836785027) retains producer `c0189bc464329751450f6a87d80521ec2f518e34`. Later profile-specific test/recipe fixes do not change those tested image contexts. Their original artifacts were downloaded, GitHub ZIP/member hashes verified and the independent consumer rerun against the reviewed context files; no old producer was relabeled.

## Functional and recovery evidence

Each accepted full profile requires the same **18 checks**: nonempty baseline content and actual versions; a consistent pre-upgrade backup; an explicit candidate image handoff with unchanged effective restrictions and authoritative storage; actual candidate versions and original content after upgrade/restart; a controlled outage; the unchanged original backup; original-image recovery into fresh storage and restart; a separate candidate fresh installation, backup, independent restore and restart; an unchanged unrelated reference; and complete cleanup of owned containers, volumes and networks.

The trials use original module controllers with separate candidate image providers. They do not edit historical plans, Compose files or backup manifests to disguise an upgrade. Original-version recovery starts the original binary with a fresh restore of its original consistent backup. The old binary is never run against migrated state. Separate projects/storage roots run on the same disposable machine. Synthetic backups are runner-private and never uploaded.

Content checks use the applications' real APIs and browser paths: Immich original downloads with machine learning stopped, Nextcloud WebDAV, Paperless document content/metadata, AFFiNE browser-rendered synchronized documents, Karakeep exact bookmark/asset bytes and full-text reindexing, Firefly financial fixtures and Vaultwarden rendered vault/attachment content. No production photo, OCR, thumbnail, indexing or ML workload is started.

Karakeep preserves the original authoritative SQLite/assets and keeps its old derived search directory separate. The candidate receives a fresh derived index and invokes the real authenticated reindex API. Its newer password-visibility control required exact accessible password targeting in the isolated browser helper, and the sign-in button's capitalization is handled explicitly. Authentication is not bypassed. The [upstream 0.35 release](https://github.com/karakeep-app/karakeep/releases/tag/v0.35.0) documents the extensive UI redesign preceding 0.36.

Actual application/database observations cover the source, upgraded source, old-version recovery, candidate fresh installation and candidate recovery. PostgreSQL metadata uses a single JSON query compatible with the older PostgreSQL 14 client; its earlier multi-statement result handling was a test-adapter failure, not proof of a database failure. Firefly's version check uses the configured restricted database account, without assuming that the random root secret is exposed.

## Evidence custody and limits

Full reports retain every severity without scanner suppression. Each profile freezes its own CVE and Java databases for before/after comparison; separate jobs need not share database bytes. Counts describe package/advisory occurrences, not distinct exploits or reachability conclusions. CycloneDX inventories and license observations are not legal clearance. Compiler/build-stage inventories, transitive JavaScript dependencies and unresolved publisher/distribution findings remain separate work.

Successful full artifacts include the original proof and two SBOM envelopes per image role. GitHub retains these for **30 days**; preserve their exact bytes and GitHub ZIP digest privately before expiry. A retained derivative records original producer commit/run/job, image/context/build arguments, frozen database hashes, report/SBOM/member hashes, all severity totals, license observations and candidate high/critical rows. Later documentation does not relabel the producer. Diagnostic modes and partial/failure reports cannot satisfy the independent consumer.

This experiment does not certify live image bytes, production scale, private projects/documents, native clients, Windows/macOS/ARM application recovery, encrypted off-host restore, interrupted schema migration or physical faults. A controlled stop is not a migration-fault test. Candidates remain separate from module defaults and the immutable RC1 assets. The [production acceptance gate](../production-acceptance.md) and security/licensing blockers remain open.

For a future separately authorized adoption, preserve the original exact image and matching toolkit, create and verify a consistent backup, rehearse representative content with the deployment's real storage/database profile, review explicit Compose changes and validate health/content/authentication after cutover. On failure, restore the original backup with the original version into fresh storage. Follow [maintenance/recovery](../maintenance-guide.md) and [controlled upgrades](../upgrade-rollback.md); changing only an image tag is not migration reversal.

Reproduction and independent artifact intake commands are in the [experiment guide](../../security/personal_data/README.md).
