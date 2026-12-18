# Uptime Kuma driver and archive review

December 18, 2026 · Linux amd64 · Uptime Kuma 2.5.13-slim

The [hosted run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50236370224/job/154938264495) compared a rebuild of the [Go candidate](go-runtime-security.md) with a single offline application layer. Both image IDs used the same frozen Trivy databases. The [verified report](kuma-dependency-security.json) records package paths, lock hashes, licenses, monitor observations and recovery checks.

| Component | Before | Isolated candidate |
| --- | --- | --- |
| MongoDB Node.js driver | 4.17.2 | 7.10.1 |
| Application tar | 6.2.1 | 8.1.9 |
| Standalone npm 10.9.9 and npx | Bundled tar 7.5.22 | Omitted from runtime |
| Node.js | 22.23.5 | 22.23.5 |

The direct dependency changes address [CVE-2026-126837](https://github.com/advisories/GHSA-qmhq-mh7j-xr7c) and [CVE-2026-59873](https://github.com/advisories/GHSA-23hp-3jrh-7fpw). The [MongoDB upgrade guide](https://www.mongodb.com/docs/drivers/node/current/reference/upgrade/) describes the compatibility changes across driver majors. A dedicated fixture checked the installed driver against MongoDB 8.0.40. A plain private connection exercises authentication and monitoring. It does not establish DNS SRV, TLS, legacy database, replica set or managed cloud compatibility.

## Archive compatibility

The [tar 8 API](https://github.com/isaacs/node-tar) uses web streams. A direct swap would break callers that pipe into a Node writable. A small adapter serves six hash-checked callers, including Kuma's distribution downloader. Tests compared bytes after gzip creation through a callback and extraction through synchronous, promise and stream interfaces. The test ran read-only, without a network or Linux capabilities. The standalone npm client expects the older archive API. This candidate runs the normal Node server entry point and excludes npm and npx. Keep development and npm maintenance in a separate builder.

## Monitoring and recovery

The usual nine lifecycle checks covered authentication, two HTTP monitors, status page selection, service restrictions, the in-place update, restart and independent recovery on both versions. Only the intended fixture appeared on the synthetic status page.

A separate internal network held a real MongoDB server and a scheduled Kuma monitor. A read-only account queried a synthetic record count through Kuma's MongoDB monitor. A wrong database password had to fail. The seven observations covered the original install, upgrade, restart, original backup restore, fresh candidate, candidate backup restore and restart of that restore. Each continuation required the original monitor ID, its first heartbeat, and a new successful heartbeat. Independent storage and stopped snapshots kept the old rollback point intact.

These extra recovery checks cover Kuma's monitor configuration and history. The synthetic MongoDB server was a test target. Its records were disposable. The installer and normal HTTP-only backup contract are unchanged.

## Findings and remaining work

| Scanner occurrences | Original | Updated |
| --- | ---: | ---: |
| Critical | 7 | 5 |
| High | 195 | 142 |
| Medium | 359 | 340 |
| Low | 227 | 226 |
| Unknown | 22 | 22 |

The two targeted npm packages accounted for 2 critical, 43 high and 4 medium occurrences. Their updated runtime paths are clear. The full change removed 53 high occurrences across the image. No new high or critical occurrence appeared. Installed package count fell from 979 to 844.

Across the 40 reviewed image roles, the comparison now contains **57 critical occurrences across 18 CVE IDs and 3,026 high occurrences**. No remaining critical row has a scanner-listed fixed version in this comparison. The other 39 rows retain historical scan dates. Refresh those images before making a release decision.

The separate [Debian GNU tar tracker](https://security-tracker.debian.org/tracker/source-package/tar) lists the installed Bookworm version and five open issues. The candidate preserves GNU tar for system operations and the isolated stopped-volume rehearsal. All three medium and two low occurrences remain visible in the report. Keep backup inputs trusted and recheck the distribution for a compatible fix.

The five remaining critical Kuma occurrences affect Debian SQLite packages, Python JWT and zlib. The scans used no suppressions. Production and redistribution approval remain open.

[How to repeat and verify](../../security/kuma_updates/README.md) · [Release acceptance](../production-acceptance.md)
