# Immich OpenEXR and AFFiNE Perl validation

This follow-up uses the Immich 3.4.2 and AFFiNE 0.27.4 candidates from the personal-data security batch. The comparison uses the same application releases and supporting image IDs on both sides. Each new app image adds one layer containing an exact Debian security package update. The builds use the 15 December 2026 Debian security snapshot with Debian's archive signatures and TLS checks. [Prior validation](personal-data-security.md) · [Candidate triage](candidate-security-license-triage.md)

| Candidate | Debian suite | Package | Baseline → patched |
| --- | --- | --- | --- |
| Immich server | Trixie | `libopenexr-3-1-30` | `3.1.13-2` → `3.2.12-1~deb13u2` |
| AFFiNE | Bookworm | `perl-base` | `5.36.0-7+deb12u3` → `5.36.0-7+deb12u4` |

Debian preserved the OpenEXR library ABI for Trixie. The Perl update covers the two prioritized Perl advisories and the separately recorded 32-bit Perl finding. [Debian OpenEXR advisory](https://lists.debian.org/debian-security-announce/2026/msg00538.html) · [Debian Perl tracker](https://security-tracker.debian.org/tracker/source-package/perl)

## Verified results

Immich passed all 18 upgrade and recovery checks. Its fresh app image scan moved from **3 critical and 282 high** to **1 critical and 268 high** package occurrences. CVE-2026-42216 and CVE-2026-42217 disappeared from the OpenEXR package results. The remaining critical occurrence is the already-triaged `libxml2` finding. [Immich hosted evidence](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/49800457981/job/153430962701)

AFFiNE passed all 18 checks, with Chromium rendering the expected document title and body after each restore. Its app image scan moved from **9 critical and 116 high** to **6 critical and 112 high** package occurrences. The three targeted Perl findings disappeared. The six remaining critical occurrences retain their earlier applicability and remediation notes for `zlib1g`, `cross-spawn`, `piscina`, `proxy-addr` and `tar`. [AFFiNE hosted evidence](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/49800457981/job/153430962332) · [Earlier applicability review](candidate-security-license-triage.md)

The evidence records the exact build and scan identities, artifact digests, package observations and **36 passed checks**. Read-only before and after snapshots matched all 59 live container lifecycle records. The candidate image and licensing gates remain open. [Machine-readable evidence](openexr-perl-security.json)

## How the trial verifies the patch

The runner fetches the fixed archive metadata and package bytes over HTTPS and verifies their pinned checksums. Inside each offline image build, APT verifies the original Debian signature and package hashes from the local snapshot. The trial compares the complete installed Debian package inventory before and after the build. It checks the package version inside the running apps and in the SBOMs from freshly scanned image IDs. The baseline and patched image scans use the same frozen vulnerability databases within each job. [Debian archive verification](https://manpages.debian.org/trixie/apt/apt-secure.8.en.html)

The Immich fixture checks dynamic linking for Debian’s OpenEXR library, runs a benign Sharp image round trip, and retrieves the original uploaded PNG byte for byte. The recovery evidence includes PostgreSQL 14 and the `vector` and `vchord` extensions. The AFFiNE fixture runs system Perl, checks PostgreSQL 16 and pgvector, and verifies that the same workspace document title and body render in Chromium after recovery.

Both trials take a consistent pre-upgrade backup, check the original content after upgrade and restart, and restore to fresh storage with the original image. A separate installation using the patched image produces its own backup and verifies content after an independent restore and restart.

## Reproduce

Run the two [hosted validation profiles](../../.github/workflows/personal-data-security.yml) from a reviewed repository revision.

```sh
gh workflow run personal-data-security.yml --ref main --field profile=all --field package_only=true
```

Verify the GitHub artifact ZIP digest, then pass the extracted proof and both SBOMs to the [independent verifier](../../security/personal_data/verify.py). Use the producer commit from that job.

```sh
python -I -B security/personal_data/verify.py --profile immich --producer-sha PRODUCER_SHA --reports /absolute/private/extracted-proof --output /absolute/private/immich-package-review.json
```
