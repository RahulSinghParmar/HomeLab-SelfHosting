# Production acceptance reconciliation

This is a post-RC1 review of **published `v1.0.0-rc.1`**, source `4285cca4aebf59fc358ecd50d8835b8835d94996`. It recognizes completed evidence without changing historical reports, existing tags or production services. Stable approval and Phase 10 completion remain **false**. No Docker command, image pull/build, application probe, provider change or hardware operation is performed by the reconciler.

The [machine-readable reconciliation](validation/production-acceptance.json) is generated from eight SHA256-locked public release assets. The [intake policy](acceptance-policy.json) fixes their identities, every original gate, priorities and closure requirements. The verifier reads the frozen source and nested evidence as bytes; it never extracts or executes old code. Its policy itself is hash-bound in the implementation. Tampering, incomplete surfaces, mixed controllers and expanded approval claims are refused.

## What is complete and what remains open

The base `release-readiness.json` is an immutable prerequisite snapshot. It does not consume the separate scanner report, so its ten `unverified` labels are not a current consolidated decision. Keep that original file intact. Use this derivative review for **one passed-for-RC1 gate and nine open gates**: one blocked, two partial and six unverified.

| Acceptance gate | Reconciled status | Priority and required next evidence |
| --- | --- | --- |
| Maintained source/history/release secret review | **Passed for RC1 only** | 115 commits and all three surfaces checked; zero unreviewed findings. Seventeen reviewed observations remain visible. Both browser dependency locks were checked with zero source-dependency findings. Changed source requires its own scanner evidence. |
| Image/dependency/build/license review | **Blocked** | **P0:** remaining image package findings, actual custom outputs, non-amd64 images and third-party license review. Source-lock success does not clear these. |
| External access policy/client acceptance | **Partial** | **P0:** retain owner-reported mobile successes and the failed hosted-source 403/WebSocket result. Verify intended audience/policy and obtain policy-consistent evidence. Do not bypass or relax a protection just to obtain 200 responses. |
| Fresh Windows desktop restore/reboot | **Unverified** | **P1:** clean Windows application installation, nonempty content restore and actual reboot/startup validation. Existing-host reference evidence and hosted Windows CLI/ACL tests are narrower. |
| Interrupted database migration rollback | **Unverified** | **P1:** interrupt an actual disposable schema migration, then restore original content/version into fresh storage. An outage or old binary on migrated data does not prove this. |
| Physical power loss/replaced-drive identity | **Unverified** | **P1:** owner-approved spare hardware/storage, independent key access and original-content verification. Do not power off or replace drives on the running server for this review. |
| Independent new-user full installation/operations | **Unverified** | **P1:** a separate person follows the guide, installs selected services, uses content, backs up and restores it without author assistance. Automated first-run is not human acceptance. |
| macOS Docker application recovery | **Unverified** | **P2:** actual selected app/image execution and encrypted content restore on the claimed macOS hardware. Native CLI tests are not application tests. |
| Linux ARM64 application recovery | **Unverified** | **P2:** actual ARM64 application images, content and recovery. Native core tests or amd64 emulation do not establish this. |
| Annotated synthetic application evidence | **Partial** | **P2:** complete the selected-scope annotated bundle. A published historical Glance screenshot guide exists; this review does not reverify those image bytes or certify every app. |

Priority orders the work; every open gate still blocks the broad stable claim. There is no waiver flag or stable-publish permission in this reconciliation. The assessed release and verifier commit are distinct: a result about RC1 does not certify new working-tree code or the live server.

Related completed results retain their original scope: RC1 has 14 successful hosted jobs and three identical source-ZIP first-run targets with 11 checks each. The four Linux amd64 stateful application profiles have 52 actual historical checks on `c8260be3b540e925820efaf3ba56303dbdd7d722`. Their content/upgrade/fresh-root recovery results remain useful; no application test was rerun or relabeled by this review. They do not establish a fresh desktop installation, interrupted migration, physical hardware recovery or independent-human operation.

## Security queue

The image figures remain the **original published snapshot**, not a fresh vulnerability scan or an inventory of installed containers. They count package/advisory occurrences, not unique exploits. All 54 references and original findings are retained: 45 module/build references have **272 critical / 9,232 high**, while nine historical recovery/candidate-only references have **355 critical / 6,378 high**. Historical rollback references are not running defaults.

The 45 module/build references break down as follows. None of these counts is subtracted from the blocking review:

| Declared source role | References | Critical | High |
| --- | ---: | ---: | ---: |
| Application or supporting runtime | 39 | 245 | 8,090 |
| Nextcloud/code-server custom-build bases | 2 | 20 | 928 |
| Beszel adapter build stages | 2 | 3 | 112 |
| Isolated nested validation engine | 1 | 4 | 60 |
| Browser validation image | 1 | 0 | 42 |

Actual custom outputs were **unscanned in that original snapshot**, not zero. The later [Nextcloud/code-server custom-image batch](validation/custom-image-security.md) supplies separate rebuilt-output and recovery evidence while retaining open findings, unchanged defaults and unscanned live image bytes. Installed compilers, package managers and custom dependencies can differ from their base image. A scanner's reported fixed package version also does not prove a compatible publisher image exists. Registry candidates and fixes must be refreshed rather than inferred from the dated snapshot.

The separate [personal-data/database batch](validation/personal-data-security.md) now accepts seven Linux amd64 candidate profiles with **126 checks**, actual runtime scans/SBOMs and fresh-root original/candidate recovery. It retains original producer identities, same-major database boundaries, unresolved application/distribution findings and unchanged module/live defaults. These are new bounded results, not a revision of the original 54-reference totals or closure of the nine broad gates. Available application-dependency fixes and license review remain P0 work alongside the next coverage batch.

Batch 3 accepts five Linux amd64 profiles with **45 authentication, upgrade and recovery checks** for Portainer, Kuma, Beszel, Matrix and Stirling-PDF. Outstanding findings, trial-only restore adjustments and separate native-client and platform boundaries remain in the evidence. The nine broad gates continue to apply. [Control and utility image review](validation/control-image-security.md)

Batch 4 verifies seven optional media candidates across four Linux amd64 upgrade and restore cohorts. It records the separate status of Jellyfin, the browser helper, the nested validation engine and the Beszel Windows build stages. FlareSolverr remains unresolved and the broader acceptance gates still apply. [Media and helper image review](validation/media-image-security.md)

The cross-batch review reconciles 93 critical scanner occurrences and the SBOM license metadata for 40 candidate image records. The follow-up for Immich OpenEXR and AFFiNE Perl passed 36 isolated upgrade and restore checks. Fresh scans confirmed that the targeted package findings cleared. Exact image licenses and the broader security, access and recovery gates remain open. [Critical findings and license triage](validation/candidate-security-license-triage.md) · [Package update validation](validation/openexr-perl-security.md)

The [packaged license review](validation/artifact-licenses.md) traces five publisher layers and an extension archive to their original bytes. It identifies a proprietary Stirling-PDF component and an unresolved AFFiNE edition. The [companion review](validation/companion-notices.md) adds 20 layer entries from two Redis versions and Meilisearch. The [offline comparison](../security/reconcile/README.md) accounts for the two December 16 application replacements across the existing 40 image roles. The original release inventory and the candidate comparison have different scopes.

The [Linux ARM64 publisher inventory](validation/arm-publisher-security.md) checks the exact AFFiNE and Uptime Kuma child manifests and records 23 critical and 380 high package findings. ARM64 custom outputs and native application recovery still require separate evidence.

The [December 18 dependency trials](validation/node-dependency-security.md) passed 27 checks on rebuilt Linux amd64 applications. AFFiNE and Uptime Kuma together went from 20 critical and 359 high occurrences on their OS-patched parents to 13 critical and 322 high. This brought the earlier comparison to 81 critical and 3,278 high occurrences.

The [media follow-up](validation/media-dependency-security.md) passed 34 checks. Lidarr, Bazarr and Immich ML cleared 13 critical occurrences. The paired Immich server retained one critical libxml2 finding. Replacing just these four roles gives **68 critical occurrences across 23 CVE IDs and 3,164 high occurrences** for 40 roles. The other 36 roles retain their prior scan dates. The unsupported .NET runtime, outstanding findings, licensing and platform coverage still block stable publication.

The [cross-spawn follow-up](validation/cross-spawn-security.md) verified five installations and passed 35 application checks. The three matched scans cleared five critical and ten high occurrences. This brought the 40-role comparison to 63 critical occurrences across 22 CVE IDs and 3,160 high occurrences.

The [Go runtime follow-up](validation/go-runtime-security.md) cleared four critical and 103 high occurrences across three matched image pairs. Uptime Kuma and Matrix passed 18 isolated application and recovery checks. The 40-role comparison at that point contained 59 critical occurrences across 20 CVE IDs and 3,079 high occurrences.

The [Kuma driver and archive review](validation/kuma-dependency-security.md) cleared the two remaining critical occurrences with scanner-listed fixes and 53 high occurrences. Nine lifecycle checks and seven scheduled MongoDB observations passed. That mixed-date comparison contained 57 critical occurrences across 18 CVE IDs and 3,026 high occurrences.

The [December 18 refresh](validation/critical-image-refresh.md) checked the same 40 inventories against one Trivy database and found **62 critical occurrences across 20 CVE IDs and 3,389 high occurrences**. All five additional critical occurrences have reported fixes. Four involve Linux headers and one involves Django in the Paperless candidate. Keep the original image and inventory counts separate from the publisher comparison. Signed Debian availability, component checks and successful synthetic restores do not authorize deployment or close the security and license gate.

The [follow-up trials](validation/trixie-security.md) verified all five fixes in isolated Linux amd64 images. Fresh scans of five rebuilt baselines and five candidates used the same vulnerability database as the refresh. Replacing only those five roles leaves **57 critical occurrences across 18 CVE IDs and 3,234 high occurrences**. None of the remaining critical entries lists a fixed version in this scan. The 90 successful application checks covered restarts, rollback from original backups and independent candidate restores. The header update leaves the ksmbd finding open. Host kernel exposure, interrupted migrations and deployment on other platforms require separate evidence.

Proceed in these batches, on disposable infrastructure:

1. **S1 — Custom outputs:** build the pinned Nextcloud and code-server definitions away from production; record output digests, installed-package/SBOM evidence and license inventory; scan those actual outputs. Select compatible changes from that evidence. Acceptance requires actual content, backup and recovery behavior, not a base-image scan alone.
2. **S2 — Personal data and databases:** prioritize Immich database/server, Nextcloud, Paperless, AFFiNE/pgvector, Karakeep and Firefly. Examples from the snapshot include Immich PostgreSQL at 23 critical/222 high, Karakeep at 23/729 and Paperless at 16/503. Check same-major database fixes first; a major upgrade requires its own migration/recovery proof. Preserve originals, signing/encryption keys and the pre-upgrade consistent backup. Do not run production thumbnail, OCR, indexing or ML jobs during investigation.
3. **S3 — Control, monitoring, chat and utilities:** review code execution/control boundaries alongside Kuma, Matrix, Stirling-PDF, Portainer and Beszel findings. Keep host-engine control opt-in and preserve authenticated/TLS behavior. A patched helper image does not upgrade an application or clear its feature tests.
4. **S4 — Optional media and helpers:** FlareSolverr has the largest module/build reference count in this snapshot, 43 critical/3,303 high. It is an optional integration, not evidence that the live server has it enabled or exposed. Verify publisher fixes and needed features; retain unresolved findings rather than silently substituting a fork or disabling an owner's working service. Review build-stage/browser/nested-engine findings in their separate roles.

Each selected replacement needs immutable provenance, compatible feature tests, an application-consistent pre-upgrade backup, candidate restart/content checks and fresh-root original-version recovery. Existing production plans, image pins, data and routes remain unchanged until a separate controlled migration is authorized. See [remediation](security-remediation.md) and [maintenance/recovery](maintenance-guide.md).

## Recovery and access queue

Prepare a separate Windows test installation and synthetic content for the P1 installation/recovery work. Combine the independent-user walkthrough with that environment when an independent participant is available, but preserve the two distinct acceptance records. Use disposable databases for migration faults. Physical storage/power tests require spare hardware, verified repository/key custody and a separately approved procedure; simulations remain labeled simulations.

For P0 access acceptance, first review the existing [external result](validation/access-validation.md) and intended policy. Owner-reported mobile tests are retained; browser/app versions and several native-client exercises remain missing. A hosted datacenter denial can be intentional, but that needs an explicit reviewed policy/client acceptance decision. This task makes no Cloudflare, VPN, OAuth, SMTP or application changes and sends no email.

macOS and ARM64 application tests require suitable execution targets. Keep these features experimental until actual content/recovery evidence is available. Missing hardware or a human participant is an availability dependency, not a reason to pass a gate.

## Reproduce and maintain the reconciliation

Download only the eight public RC1 assets listed in [the intake policy](acceptance-policy.json) into a real directory. Run from a clean reviewed checkout; choose a new private report path outside Git:

```sh
python -I -B tools/production_acceptance_trial.py validate
python -I -B tools/production_acceptance_trial.py review --evidence-dir /absolute/private/rc1-evidence --controller-sha EXACT_CURRENT_GIT_COMMIT --check-snapshot --output /absolute/private/new-acceptance.json
```

The `controller_commit` in the output identifies the **verifier**, while `assessed_release_commit` identifies RC1. The committed snapshot intentionally has no self-referential current Git SHA; its verifier-file and policy hashes bind the generating implementation. The hosted [acceptance workflow](../.github/workflows/production-acceptance.yml) downloads only public fixed-release assets, runs refusal tests, recomputes the report and requires exact snapshot equality. No registry, Docker engine or application credential is used.

When new evidence becomes available, review its original source, bytes, platform, execution scope and required content. Add an implemented intake update and matching tests; never edit the historical report or substitute booleans. Existing RC1 assets/tags remain immutable. This development follow-up is not a new stable release and does not alter the current [support boundaries](release-support.md).

## Recommended next review

```text
Continue Phase 10 — Investigate Karakeep's FFmpeg and Mbed TLS findings and validate supported fixes or mitigations in isolation. Keep running services unchanged and v1.0.0 unpublished.
```
