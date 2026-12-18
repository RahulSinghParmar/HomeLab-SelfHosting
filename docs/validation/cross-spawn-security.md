# Cross-spawn dependency and recovery review

December 18, 2026 · Linux amd64 · Isolated candidates

Five installed copies of `cross-spawn` moved from 7.0.6 to 7.1.2. Each original copy had one critical and two high scanner occurrences. The replacement removed all 15 occurrences with no new high or critical observations in the matched scans. The [machine-readable comparison](cross-spawn-security.json) includes output identities, scan database hashes, license counts, package locations and recovery evidence.

| Application | Installed copies | Critical | High | Recovery checks |
| --- | ---: | ---: | ---: | ---: |
| [AFFiNE](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50226247942/job/154905364619) | 1 | 2 → 1 | 80 → 78 | 18 |
| [Uptime Kuma](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50226247942/job/154905364847) | 2 | 11 → 9 | 242 → 238 | 9 |
| [Seerr](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50227174467/job/154908351560) | 2 | 2 → 0 | 77 → 73 | 8 |

## Why 7.1.2

The upstream advisories for [CVE-2026-137199](https://github.com/advisories/GHSA-ghv9-86vm-4v8m), [CVE-2026-137198](https://github.com/advisories/GHSA-m6qr-m48x-3xhh) and [CVE-2026-137197](https://github.com/advisories/GHSA-w3gc-668g-rf8f) concern Windows command handling. These applications execute inside Linux containers. A Windows machine running Docker Desktop does not by itself establish reachability of the Windows code. The trial keeps the scanner's severity and fixes the dependency without exercising an attack.

[Upstream releases](https://github.com/moxystudio/node-cross-spawn/releases) describe the follow-up fix after 7.1.0 and the compatibility correction in 7.1.2. The trial retains the existing major version, verifies the npm signature, SHA-512 integrity and nine archive files including the MIT notice. Each candidate preserved the original user, startup command and runtime settings. The process checks passed literal arguments without a shell and verified an asynchronous exit code.

## Recovery evidence

- **AFFiNE** preserved the earlier Perl and JavaScript fixes. The web test used a generated document and checked its title and body in Chromium, with a separate browser session. Both the migration and application services used the expected image. The PostgreSQL and Redis images stayed fixed.
- **Uptime Kuma** checked authenticated access, two synthetic monitors and their heartbeats. Only one monitor was selected for public status. The trial checked both the application dependency and the separate copy in npm.
- **Seerr** verified application settings through the API and checked the stopped SQLite database. The trial exercised its pnpm and npm copies. The isolated fixture did not connect to real media accounts or download providers.

Each application started with nonempty synthetic state, took a consistent backup, upgraded and restarted. The original application was restored independently into fresh storage. A separate fresh candidate was backed up, restored and restarted. This proves application-level recovery on the tested platform. The interrupted-migration and physical recovery gates require separate tests.

### Seerr’s compiled dependency

The [first Seerr job](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50226247942/job/154905364906) cleared the two inventoried copies. A separate inspection found a versionless bundle in `next/dist/compiled/cross-spawn`. Its three files matched the [Next.js 16.4.2 package](https://www.npmjs.com/package/next/v/16.4.2) verified against Seerr's lockfile. The [upstream source manifest](https://github.com/vercel/next.js/blob/v16.4.2/packages/next/package.json) contains a build dependency. The bundled manifest does not establish a precise installed version, so the report adds no scanner occurrence for it.

The final Seerr job verified the three file hashes and identical license text before linking that directory to the signed package. Both CommonJS and ES module imports resolved to the same implementation. The application reported 7.1.2 through this path after upgrade, restart, fresh install and independent restore. Only the final job contributes to the 35 checks.

## Release impact

The three matched scans went from 15 critical and 399 high occurrences to 10 critical and 389 high. No new high or critical observations appeared. Each pair used frozen scanner data. The [previous 40-role comparison](media-dependency-security.md) used an older Seerr scan with 71 high occurrences. The new Seerr baseline had 77, so the cumulative decrease is smaller than the matched decrease.

Replacing just these three roles gives **63 critical occurrences across 22 CVE IDs and 3,160 high occurrences** in the 40-role comparison. Thirty-seven rows keep their earlier dates. The scanner reports fixed versions for six remaining critical occurrences. Four are in Kuma’s MongoDB driver, tar package and Go runtime. Two are in Go components of the Matrix server and database images. Review compatibility and actual component use before attempting major-version changes.

The [replay instructions](../../security/spawn_updates/README.md) explain how to verify the three archived jobs. No candidate image was published. Installer defaults, running containers and the stable release remain unchanged. The tests do not certify native Windows process handling, other architectures, legal clearance or general production readiness.
