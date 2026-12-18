# Go runtime and recovery review

December 18, 2026 · Disposable Linux amd64 runners

The [paired trial](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50232575593) checked four Go binaries in three images. The final candidates have zero scanner findings on the inventoried Go standard library and Go modules. All 18 application and recovery checks passed. Other components still have security findings.

| Image | Critical before → after | High before → after | Change |
| --- | ---: | ---: | --- |
| [Uptime Kuma 2.5.13-slim](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50232575593/job/154925895362) | 9 → 7 | 238 → 195 | Health check and bundled cloudflared |
| [Matrix Synapse 1.167.0](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50232575593/job/154925895814) | 2 → 1 | 111 → 81 | Extracted gosu package |
| Matrix PostgreSQL 15.20 | 1 → 0 | 34 → 4 | Standalone gosu |
| **Total** | **12 → 8** | **383 → 280** | **No new high or critical observations** |

Each job compared the original and candidate image IDs using the same frozen Trivy databases and checked their CycloneDX dependency graphs. The four critical occurrences cover two advisories, [GO-2024-2887](https://pkg.go.dev/vuln/GO-2024-2887) and [GO-2026-4337](https://pkg.go.dev/vuln/GO-2026-4337). Package detection alone does not establish that an affected function is reachable. The paired scans also cleared 120 medium, 11 low and one unknown-severity Go occurrence.

## Changes and recovery

**Kuma** retained the earlier OS, Node and cross-spawn fixes. The [upstream health check](https://github.com/louislam/uptime-kuma/blob/949f45d0deb5a2d16631e8b4cf1c3e0ac25a8b05/extra/healthcheck.go) moved from Go 1.20.5 to 1.27.5. The [cloudflared package](https://github.com/cloudflare/cloudflared/releases/tag/2026.12.2) moved from 2026.11.1 to 2026.12.2, replacing Go 1.27.4. The trial checked a refused connection, successful local responses, authentication and synthetic monitor state through replacement, restart and independent recovery of both backups. It tested the packaged client offline. No tunnel connection or Windows service was involved.

**Matrix** used the [gosu 1.20 sources](https://github.com/tianon/gosu/tree/29b939aa5bd4dc588af765b8248f6e39150d2565) and [Go 1.27.5](https://go.dev/dl/). The Synapse helper previously used Go 1.24.4, and the PostgreSQL helper used 1.24.6. The two candidate images use the same verified static build. Checks covered UID and GID changes, child exit status and missing commands. The original and replacement helpers both return 1 when lookup fails. Two early tests incorrectly expected 127 and stopped before acceptance.

The [first passing rebuild](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50231906566/job/154923682341) retained an old system module in PostgreSQL and introduced its low-severity scanner finding in Synapse. [GO-2026-5024](https://pkg.go.dev/vuln/GO-2026-5024) concerns a Windows function. The final build pins x/sys v0.44.0 and verifies the new module and manifest checksums. Only the final jobs count.

The trial checked unauthorized access rejection, authenticated room events, uploaded media and signing key continuity. It validated an in-place change, restart, an independent restore on the original images, a fresh candidate backup and an independent candidate restore with restart. Element stayed at 1.12.36. Federation, TURN, client encryption and production data were outside the trial.

## Release impact

The three matched scans cleared 4 critical and 100 high standard library occurrences, plus 3 high x/net occurrences. The [previous comparison](cross-spawn-security.md) used older Matrix scans with 22 fewer high findings than the new baseline. Updating only the three tested roles leaves **59 critical occurrences across 20 CVEs and 3,079 high occurrences** across 40 roles. The other 37 roles retain their earlier scan dates.

Kuma retains seven critical occurrences across SQLite, Python JWT, zlib, mongodb and tar. Synapse retains one in libxml2. Two critical occurrences in the full comparison have scanner-listed fixes, both in Kuma. The MongoDB driver and tar require separate compatibility review before any major upgrade.

[Machine-readable evidence](go-runtime-security.json) · [Reproduction and recovery](../../security/go_updates/README.md) · [Acceptance gates](../production-acceptance.md)

The comparison records license counts without granting clearance. These candidates cover Linux amd64 only. No image, installer update or stable release was published.
