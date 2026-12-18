# Critical image review

December 18, 2026 · Linux amd64 · [Evidence](critical-image-refresh.json) · [Verification instructions](../../security/refresh/README.md)

**Decision — keep the production and redistribution gates open.** The refresh found two additional advisories across five package occurrences. All 57 previous critical occurrences were still present. No package, advisory or repeated observation was suppressed. No release, installer change or service update is part of this review.

| Measurement | Previous mixed dates | One database, same inventories |
| --- | ---: | ---: |
| Image roles | 40 | 40 |
| Critical package occurrences | 57 | 62 |
| Distinct critical CVEs | 18 | 20 |
| Critical occurrences with a reported fix | 0 | 5 |
| High package occurrences | 3,026 | 3,389 |

The [inventory job](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50238660182/job/154945674252) used Trivy 0.77.0 and one December 18 database on 40 verified CycloneDX inventories from 25 original jobs. Fifteen roles had critical findings. This measures changes in reported findings on a fixed population. The earlier measurements came from direct scans on different dates. An inventory scan cannot discover files missing from its input. The package count matched the original scan on 39 roles. Matrix Synapse returned 241 packages versus 239 originally, with unchanged severity totals. Keep that difference visible until the next direct rebuild.

The three fresh application trials passed **56 checks**. Across their seven candidate image roles the direct scans matched every refreshed package count and every reported advisory occurrence, including installed and fixed versions. They used the same Trivy vulnerability database digest. Four rebuilt outputs had different image IDs, so matching scan results do not establish byte-identical builds. The evidence retains both sets of IDs.

## First two applications

### Karakeep 0.36.0

The [isolated rebuild and recovery](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50238041808/job/154943649734) passed all 18 checks. The app had **18 critical and 578 high** occurrences. The separate browser had **one critical and 105 high**, and search had **zero critical and nine high**.

- Nine Bookworm FFmpeg binaries share [one filter advisory](https://security-tracker.debian.org/tracker/CVE-2026-135736). The affected path involves runtime changes to the deband filter. An installed library alone does not demonstrate that Karakeep accepts those commands. Debian offers a Trixie fix. The signed Bookworm index still offers 7:5.1.9-0+deb12u1. Avoid mixing distribution suites. Evaluate a maintained upstream base or a supported backport with representative captures and media fixtures.
- Five occurrences map to [Mbed TLS](https://security-tracker.debian.org/tracker/source-package/mbedtls). The inventory lists only libmbedcrypto7. The matching Debian library exports AES functions and lacks the two sampled handshake and X.509 symbols. Four TLS or X.509 reports need a component applicability check. Keep the [key export advisory](https://security-tracker.debian.org/tracker/CVE-2026-34875) under review separately. Export checks cannot exclude bundled or static code.
- The other four cover [AV1 encoding](https://security-tracker.debian.org/tracker/CVE-2023-6879), [D-Bus XML introspection](https://security-tracker.debian.org/tracker/CVE-2026-58016), [libxml2](https://security-tracker.debian.org/tracker/CVE-2026-6653) and [MiniZip](https://security-tracker.debian.org/tracker/CVE-2023-45853). Test the actual media, parsing and import paths before narrowing scope. The browser's additional finding also affects libxml2.

### code-server 4.150.0

The [editor and recovery trial](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50238045505/job/154943661111) passed all 20 checks, including authenticated editor access, compilation, restart and independent restores. The image had **10 critical and 291 high** occurrences.

- Two [TLS handshake](https://security-tracker.debian.org/tracker/CVE-2026-115490) and [client authentication](https://security-tracker.debian.org/tracker/CVE-2026-116375) advisories each map to three binary packages. The signed Trixie packages at 3.6.6-0.1~deb13u1 include the TLS and X.509 libraries. Retain the full six occurrences. A developer workspace can also invoke these libraries through installed tools.
- [OpenSSH](https://security-tracker.debian.org/tracker/CVE-2026-60002) affects the client. Outbound Git over SSH deserves review even with inbound SSH disabled. The signed Trixie candidate remains 1:10.0p1-7+deb13u4. The remaining findings are libxml2 and the two Linux header matches below.

## Five fixable occurrences

1. **Paperless** — [Django's advisory](https://www.djangoproject.com/weblog/2026/dec/02/security-releases/) covers specific ORM query patterns. The Paperless 3.6.0 inventory includes Django 5.2.19. The [3.6.2 upstream lock](https://github.com/paperless-ngx/paperless-ngx/blob/5741aca1e04327868606113588a61a10f35b3caa/uv.lock#L818-L820) selects 5.2.20. Reachability through a Paperless request remains unproven.
2. **Four Linux header matches** — code-server, both Nextcloud roles and Firefly's app carry linux-libc-dev 6.12.121-1. Debian marks [the Xen issue](https://security-tracker.debian.org/tracker/CVE-2026-145924) fixed in 6.12.122-1. The signed replacement contains 1,518 headers and zero kernel modules. The [ksmbd advisory](https://security-tracker.debian.org/tracker/CVE-2026-143060) remains open on that version. Test a coordinated Trixie snapshot refresh. Assess the running kernel separately on each target host. A headers update cannot patch the running kernel.

### Why a direct Paperless image swap is premature

The [project's Paperless trial](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50238949149/job/154946623624) passed 18 application, backup, restart and independent recovery checks with synthetic content. Those checks cover the pinned 3.6.0 candidate. The 3.6.2 publisher image received a registry scan only.

The [publisher comparison](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50240569941/job/154951925294) checked the untouched upstream Linux amd64 images separately. The two Django findings disappeared in 3.6.2 with no new high or critical package and advisory pairs. The publisher's image still contains four FFmpeg library matches with a Trixie security fix. The project's 3.6.0 candidate already includes an OS refresh. Keep that layer in a 3.6.2 trial and verify upgrade, document import, OCR, search, export, restored bytes and rollback before adoption.

| Paperless application image | Critical | High | Included in the 40 roles |
| --- | ---: | ---: | --- |
| Publisher 3.6.0 | 8 | 313 | No |
| Publisher 3.6.2 | 7 | 312 | No |
| Project 3.6.0 with OS refresh | 4 | 127 | Yes |

## Remaining distribution decisions

The [signed package job](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50239528792/job/154948516431) checked 24 package and suite combinations and inspected seven package archives without installation. It checked the [Debian archive keys](https://ftp-master.debian.org/keys.html), release indexes, package hashes, selected exported symbols and header counts. The [Debian tracker](https://security-tracker.debian.org/tracker/) supplies advisory status separately. Source package status may cover several binaries. A lower vendor urgency or an absent symbol never removes a finding from this comparison.

| Critical occurrences | Scope and next review |
| ---: | --- |
| 13 | libxml2 across 13 roles. Review untrusted XML and entity processing, including indirect parsers. Both suites still list the issue. |
| 9 | FFmpeg in Karakeep, grouped under one CVE above. |
| 13 | Mbed TLS across Karakeep, code-server and Paperless. Paperless also has only the crypto library in its inventory. Verify actual consumers before a library change. |
| 8 | Four matches each for the Linux Xen and ksmbd issues. Review the image headers and the host kernel separately. |
| 6 | [LMDB](https://security-tracker.debian.org/tracker/source-package/lmdb) in two Nextcloud roles. Review imports and restore provenance for untrusted database files. |
| 4 | MiniZip reported on zlib1g in AFFiNE, Karakeep, Immich database and Kuma. Debian says the affected contrib code is not built there. The sampled Bookworm package lacks the affected export. AFFiNE has an older revision. Check separate copies before any exclusion. |
| 3 | [SQLite](https://security-tracker.debian.org/tracker/CVE-2025-7458) in Kuma and the Immich database. Examine who can supply SQL and how recovery tools handle untrusted input. |
| 2 | [PyJWT](https://security-tracker.debian.org/tracker/source-package/pyjwt) in Kuma. Identify callers and check remote key retrieval and key validation before substituting a package. |
| 4 | One each for OpenSSH, Django, AV1 and GLib, discussed above. |

The two Nextcloud roles are separate measured outputs. Counts describe package findings across reviewed candidates. They cannot establish exploitability, the number of affected devices or the security of an existing installation.
