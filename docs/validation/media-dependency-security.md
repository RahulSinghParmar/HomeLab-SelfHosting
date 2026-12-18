# Media security and recovery review

December 18, 2026 · Linux amd64 · Isolated candidates only

The [comparison](media-dependency-security.json) covers three applications and four image roles. Each job compares its original and candidate images with the same frozen scanner databases. Counts are package occurrences. Five manifests reporting the same advisory count five times.

## Decisions

| Role | Tested change | Critical | High | Decision |
| --- | --- | ---: | ---: | --- |
| Lidarr | 3.1.6.5079 ls52 to ls53 plus .NET 8.0.34 | 10 → 0 | 173 → 35 | Hold for a supported runtime |
| Bazarr | 1.6.2 ls376 with Certifi 2026.10.23 | 1 → 0 | 23 → 23 | Keep for review |
| Immich ML | 3.4.2 to 3.4.3 with AnyIO 4.14.2 and pip 26.3.1 | 2 → 0 | 77 → 73 | Keep paired with server |
| Immich server | 3.4.2 to 3.4.3 with the same OpenEXR fix | 1 → 1 | 274 → 274 | Retain libxml2 finding |

All 34 application checks passed. Across the three targeted images, the matched scans went from **13 critical and 273 high** to **zero critical and 131 high**. The fourth role, the paired Immich server, retains one critical occurrence of CVE-2026-6653 and 274 high. The final comparisons introduced no new high or critical occurrences by package and advisory ID.

Updating these four roles in the [earlier comparison](node-dependency-security.md) yields **68 critical occurrences across 23 CVE IDs and 3,164 high occurrences** in 40 roles. The scanner lists a fixed version for 11 critical occurrences. Thirty-six roles keep their earlier evidence dates. The change in this mixed-date total includes scanner feed changes. It does not measure the effect of the patches alone.

## Lidarr

The [ls53 publisher build](https://github.com/linuxserver/docker-lidarr/releases/tag/3.1.6.5079-ls53) still reported .NET 8.0.27, 10 critical occurrences and 171 high. The [successful trial](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50221241463/job/154889076131) checked the official [8.0.34 release](https://github.com/dotnet/core/blob/main/release-notes/8.0/8.0.34/8.0.34.md) archive and replaced 321 runtime binaries. It updated nine matching manifests, checked the resulting files and modes, and verified the running application's version through its authenticated API.

CVE-2026-70188 and CVE-2026-88092 each cleared from five ASP.NET Core records. The original quality profile survived upgrade, restart and recovery. [Microsoft support for .NET 8](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core) ended on November 10, 2026. Require a supported application build and repeat the checks before deployment.

## Bazarr

The [1.6.3 trial](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50221729025/job/154890634572) passed recovery but failed security review. It cleared the [Certifi advisory](https://github.com/certifi/python-certifi/security/advisories/GHSA-6q48-6c7w-9gw2) and introduced [CVE-2026-85394 in python-jose 3.5.0](https://github.com/advisories/GHSA-3qf3-8w2g-rqmx) and [CVE-2024-23342 in ecdsa 0.19.2](https://github.com/advisories/GHSA-wj6h-64fc-37mp). The totals of one critical and 19 high would have hidden both additions. Package detections alone do not establish application reachability.

The [narrower trial](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50222971858/job/154894680949) kept Bazarr at 1.6.2 and replaced just its bundled Certifi distribution with the locked 2026.10.23 wheel, including its license. Both backups passed SQLite checks on three files. The authenticated API returned the expected page size after recovery. The SSL context loaded the updated CA bundle with certificate and hostname verification enabled. The Radarr companion stayed on the same image with no indexers or downloads.

## Immich

The [first 3.4.3 comparison](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50220895349/job/154887909285) passed 18 recovery checks. Updating [AnyIO](https://github.com/agronholm/anyio/security/advisories/GHSA-82r6-8w77-94w6) alone left one critical Certifi finding. The ML environment already used 2026.10.19, while [pip 26.2.1](https://github.com/pypa/pip/blob/26.2.1/src/pip/_vendor/vendor.txt) bundled 2026.6.17. [pip 26.3.1](https://github.com/pypa/pip/blob/26.3.1/src/pip/_vendor/vendor.txt) includes 2026.10.23.

The [final matched 3.4.3 trial](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50223412907/job/154896110183) tested both installations of Certifi and confirmed AnyIO 4.14.2, a healthy ML endpoint and CPU inference using an in-memory ONNX graph. It verified PostgreSQL 14 and the vector extensions, retained the [OpenEXR fix](openexr-perl-security.md), ran a Sharp image round trip and verified a synthetic upload by downloading its original bytes. The original remained available while ML was stopped. The test restored the original system and a fresh candidate from their respective backups and verified both after restart.

## How to read the evidence

The [replay instructions](../../security/media_updates/README.md) describe the SHA-256 checks, image and inventory bindings, control of repeated findings and recovery requirements. The original and updated applications were each restored into fresh storage. The trial jobs used generated data only. They did not test changes to a live library, external providers, GPU inference, trained model accuracy, physical power loss or interrupted migrations.

The two rejected builds above do not contribute to the cumulative comparison. Setup failures and incomplete tests are excluded too. These included duplicate runtime archive markers, missing library-manager selection, registry fetch failures and a zero-padded Certifi version string. The final checks distinguish the runtime value `2026.06.17` from its normalized inventory value `2026.6.17`.

License counts and component inventories support further review. Redistribution and stable publication remain blocked. No image was pushed, no installer default changed, and this review made no changes to running services.
