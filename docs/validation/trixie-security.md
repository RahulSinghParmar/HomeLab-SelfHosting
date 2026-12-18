# Paperless and Trixie security validation

December 18, 2026 · Linux amd64 · [Measured results](trixie-security.json) · [Reproduction guide](../../security/trixie_updates/README.md)

**Candidate decision** — the five application images cleared their targeted advisories. Production approval remains open. No installer reference, published image, user data or existing deployment changed. The [five hosted jobs](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50242200373) used disposable projects, synthetic content and independently restored storage.

## Direct scans and recovery

| Image role | Critical occurrences | High occurrences | Passed checks |
| --- | ---: | ---: | ---: |
| [Paperless 3.6.0 to 3.6.2](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50242200373/job/154957213563) | 4 → 3 | 127 → 124 | 18 |
| [code-server 4.150.0](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50242200373/job/154957213743) | 10 → 9 | 291 → 253 | 20 |
| [Nextcloud 34.0.7 with module helpers](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50242200373/job/154957213537) | 6 → 5 | 255 → 217 | 16 |
| [Nextcloud 34.0.7 with database and cache](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50242200373/job/154957213458) | 6 → 5 | 255 → 217 | 18 |
| [Firefly III 6.7.17](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50242200373/job/154957213301) | 3 → 2 | 150 → 112 | 18 |
| **Five paired roles** | **29 → 24** | **1,078 → 923** | **90** |

The [previous inventory review](critical-image-refresh.md) measured 40 roles. Replacing only the five tested rows gives **57 critical occurrences across 18 CVE IDs and 3,234 high occurrences**. The other 35 retain their inventory results. Both Nextcloud rows count because their application and recovery configurations differ. They do not imply two live installations.

Trivy 0.77.0 scanned the actual built images and recorded CycloneDX inventories. Each pair used a fresh download followed by frozen vulnerability databases for both scans. All five jobs used the same Trivy vulnerability database as the 40-role review. Each rebuilt baseline matched the earlier severity counts and critical package list. The comparison preserves duplicate package findings and checks for added high or critical occurrences by package, advisory and severity. No suppressions were applied. The updated images introduced no new high or critical pairs. Across the five tested roles, critical occurrences fell by 5 and high occurrences by 155.

## Paperless

The test used [Paperless 3.6.2](https://github.com/paperless-ngx/paperless-ngx/releases/tag/v3.6.2) at its reviewed publisher digest and retained the OS refresh on top of it. Django moved from 5.2.19 to [5.2.20](https://www.djangoproject.com/weblog/2026/dec/02/security-releases/). The paired scans cleared CVE-2026-132092 and CVE-2026-124827. `login.defs` and `passwd` also cleared CVE-2026-150246. Eight Debian packages were updated relative to the new publisher base. Four FFmpeg libraries were verified at 7:7.1.6-0+deb13u1. The untouched publisher 3.6.2 image had seven critical occurrences in the previous review. The hardened application candidate has three, affecting libmbedcrypto16 and libxml2.

A text PDF with an edited title and tag and an image-only PNG went through the document consumer. The test checked the stored bytes and metadata, a term present only in the scanned image, Django range and membership lookups, and the migration plan. All eight observations returned the expected content and one OCR match with zero outstanding migrations. PostgreSQL stayed at 18.7.

The original project was backed up before the in-place upgrade. It restarted successfully on 3.6.2. The trial then stopped the candidate and restored the original export into separate 3.6.0 storage. A fresh 3.6.2 installation also produced an independent backup and passed restore and restart. The exporter and importer handled document restoration. The backup included a checked PostgreSQL archive and filesystem copies. Browser search, standalone database-dump recovery and deliberately interrupted migrations were outside this trial.

## Debian headers

The four other trials kept their application versions and updated only linux-libc-dev from 6.12.121-1 to 6.12.122-1. Each header build used a [dated security archive](https://snapshot.debian.org/archive/debian-security/20261217T180000Z/) with pinned hashes and APT signature verification. The package transaction ran offline. Each output added a single layer, preserved runtime settings and changed only the expected Debian package. The running image and package version were checked again during rollback and recovery.

- code-server completed authenticated editor rendering, logout protection, compilation of C and Go programs and restoration of workspace files, settings and tool state.
- Nextcloud exercised WebDAV content, a synthetic SMB transfer and a background job. The second deployment repeated the upgrade and recovery with the reviewed database and cache. The application and cron used the same patched output.
- Firefly III stayed on MariaDB 10.11.20. The API returned the synthetic transaction, account names, amount, category and tags. The downloaded receipt remained byte-identical and attached to the correct transaction journal.

[Debian lists the Xen fix](https://security-tracker.debian.org/tracker/CVE-2026-145924) in this package version. The separate [ksmbd issue](https://security-tracker.debian.org/tracker/CVE-2026-143060) remains open. Updating headers does not update a host kernel. The trials did not assess host kernel exposure.

## Release boundary

No remaining critical occurrence in this comparison has a scanner-listed fixed version. This does not establish safety. The image security and license gate stays open alongside the other [production acceptance requirements](../production-acceptance.md). These trials establish compatibility for specific isolated candidates only. Keep original backups and image pins available until a separate deployment decision.
