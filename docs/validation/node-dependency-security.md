# AFFiNE and Uptime Kuma dependency review

**18 December 2026 · Linux amd64 · Production review open.** Two isolated trials passed 27 application checks. The matched package comparisons reduced critical occurrences from 20 to 13 and high occurrences from 359 to 322. These are test images. The module defaults and live deployments remain unchanged.

[Verified results](node-dependency-security.json) · [Reproduce the checks](../../security/node_updates/README.md) · [Release status](../production-acceptance.md)

Each cell below lists **critical / high** occurrences. Follow an application link to its hosted job.

| Job | Original | OS-patched parent | Final candidate | Checks |
| --- | ---: | ---: | ---: | ---: |
| [AFFiNE 0.27.4](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50137619064/job/154601301848) | 9 / 116 | 6 / 112 | 2 / 80 | 18 |
| [Uptime Kuma 2.5.13-slim](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50137619064/job/154601300938) | 14 / 264 | 14 / 247 | 11 / 242 | 9 |

## Why one build was rejected

The [first complete AFFiNE recovery trial](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50133106200/job/154585434554) passed all 18 functional checks. Replacing npm’s bundled tar 7.5.11 with 7.5.24 reduced critical occurrences from six to three, but high occurrences rose from 112 to 113. Three high findings cleared and four grew by one occurrence each. These were [CVE-2026-140241](https://github.com/advisories/GHSA-72fp-85cc-g945), CVE-2026-140248, CVE-2026-140251 and CVE-2026-140252. The trial failed the severity check and remained excluded. Its original ZIP had SHA-256 `8a7cf7f0846d8cd1f130eb6c911b94465e251e41378f35ed7739e6dba7e9a077`.

The replacement trial verifies the server and migration entry points, which run Node directly. It removes only the pinned standalone npm tree and npm and npx command links from the final filesystem. In-container npm and npx commands are unavailable. Earlier image layers retain upstream bytes and applicable license obligations. The application’s own tar copy remains under review.

## What changed

The [reviewed package lock](../../security/node_updates/lock.json) selects four same-major releases. The [notice receipt](artifact-licenses.md#application-dependency-archives) covers the five current notices and the rejected tarball’s notice. Each public tarball must match its registry signature, integrity, member hashes and approved paths. The build runs offline without npm lifecycle scripts. The installer leaves the nested dependency trees in place and verifies the updated metadata and runtime imports.

| Application | Package | Parent | Trial | Runtime check |
| --- | --- | --- | --- | --- |
| AFFiNE | [piscina](https://github.com/advisories/GHSA-67c8-pqhq-4rmx) | 5.2.0 | 5.4.0 | Worker task and shutdown |
| AFFiNE | [proxy-addr](https://github.com/advisories/GHSA-jqcg-44mw-7w3h) | 2.0.7 | 2.0.8 | Trusted and untrusted proxy paths |
| AFFiNE, bundled npm | [tar](https://github.com/advisories/GHSA-23hp-3jrh-7fpw) | 7.5.11 | Removed with the standalone npm tree | Check both tool links and the package inventory |
| Uptime Kuma | [jsonata](https://github.com/advisories/GHSA-2943-5xfg-gq5f) | 2.2.0 | 2.3.3 | Evaluate through Kuma’s own sandbox |
| Uptime Kuma | [protobufjs](https://github.com/advisories/GHSA-xq3m-2v4x-88gg) | 7.2.6 | 7.6.6 | Encode and decode a typed message |

The AFFiNE application also contains its own copy of `tar` at 7.5.22. The trial retains it and checks an archive round trip. The verifier checks the exact package paths in the scanned software inventories.

## How to read the findings

Each job scans three actual Linux amd64 image IDs against frozen Trivy 0.77.0 databases. The original image provides the upgrade and rollback fixture. The parent is the same application with the earlier OS patch. Only the parent-to-candidate comparison isolates the npm changes. The recheck rejects new critical or high findings even if the totals decrease. Repeated package findings remain separate observations.

The [first run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50128496749) failed on a restrictive fixture mount in Kuma and a browser failure on the original AFFiNE image. The permission change makes only two public smoke-test files and their directory readable to the restricted runtime. The private recovery directories retain their original access controls.

The [successful Kuma run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50137619064/job/154601300938) passed nine checks. These included authenticated monitoring, persisted data after restart, a consistent backup and recovery of the original and updated installations in independent storage. The three critical findings on jsonata and protobufjs cleared, along with five high findings on protobufjs. Kuma’s older MongoDB driver and tar major versions still require separate compatibility tests.

The [second AFFiNE attempt](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50129820296) also stopped on the baseline. A [diagnostic run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50131380940/job/154579385282) verified the typed document before timing out during synchronization. The test now checks [the server’s workspace list](https://github.com/toeverything/AFFiNE/blob/v0.27.4/packages/common/graphql/src/graphql/get-workspaces.gql) before creating a document. This avoids relying on a local workspace identity across [cloud conversion](https://github.com/toeverything/AFFiNE/blob/v0.27.4/packages/frontend/core/src/desktop/dialogs/enable-cloud/index.tsx). The failed jobs supplied no accepted recovery evidence.

The [successful AFFiNE run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50137619064/job/154601301848) verified the synthetic title and body in Chromium in an independent session, including after upgrade and restart. Both trials restored the original version from a consistent backup into fresh storage. Each also installed the candidate independently, backed it up, recovered it and verified restart persistence.

## What remains

AFFiNE retains critical findings on zlib1g and the application’s cross-spawn copy. Removing standalone npm also removed its second cross-spawn occurrence. Kuma retains critical findings on SQLite, Python JWT, zlib1g, cross-spawn, the MongoDB driver, tar and the Go standard library. Retain the [earlier applicability notes](candidate-security-license-triage.md) alongside the complete scanner counts.

Replacing only the two application roles in the [December 16 comparison](../../security/reconcile/README.md) gives **81 critical occurrences across 27 CVE IDs** and **3,278 high occurrences** for 40 image roles. The scanner lists a fixed version for 24 critical occurrences. Thirty-eight rows retain their previous scan dates. Feed changes between dates can move this total in a different direction from a matched pair. The optional FlareSolverr result and [ARM64 publisher scans](arm-publisher-security.md) stay separate.

Each successful job produced one proof and three software inventories. The downloaded archives matched GitHub’s SHA-256 metadata and the four members in each archive were checked again offline. The comparison retains the scan identities, recovery checks, unresolved high and critical findings, and license counts. The trial images were never pushed. Future deployment would require reproducing and matching the reviewed builds, validating their intended use and reviewing the [remaining licenses](artifact-licenses.md).
