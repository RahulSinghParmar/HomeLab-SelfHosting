# Dependency and image remediation

Remediation changes the reusable blueprint only after isolated application tests pass. Existing server containers, private data, credentials, routes and resource limits are not upgraded by this review.

The [candidate comparison workflow](../.github/workflows/security-candidates.yml) accepts only immutable digest pairs from public repositories already present in the source inventory. It scans the original and proposed image with the same frozen CVE database on a disposable Linux amd64 runner. Scanner subprocesses receive isolated configuration and no provider/application credentials. Raw reports stay on the runner; reduced package/advisory observations and errors remain visible.

A lower scanner count does not approve an upgrade. Promotion also requires actual application version checks, original nonempty content, an application-consistent pre-upgrade backup, upgraded content verification and old-version recovery into fresh storage using that backup. Database migration reversal is never inferred from changing an image tag. Historical rollback images may still contain findings and must remain separated from current runtime recommendations.

The first investigation covers the complete published `1.0.0-alpha.3` image inventory and official release channels. Uptime Kuma's full image includes Chromium and embedded MariaDB; the blueprint's supported adapter explicitly uses SQLite and HTTP monitors. The [official slim variant](https://github.com/louislam/uptime-kuma/wiki/Docker-Tags) therefore merits testing without silently reducing the adapter's declared features. Full browser/MariaDB monitoring remains a separate capability decision.

Some publishers have no newer fixed image. FlareSolverr's official `v3.5.2` tag still resolves to the previously flagged digest as of 2026-12-11. Such findings remain blocked; a moving tag, an unreviewed fork or disabled scanner rules are not a remediation. Candidates that lack an available fix or pass security scanning but fail compatibility/recovery must not be promoted.

Final evidence must identify the exact source, immutable before/after images, CVE database, scan errors, application tests and remaining findings. Stable production acceptance stays blocked while its security/recovery requirements remain unresolved. See [the security review](security-review.md) and [upgrade/rollback policy](upgrade-rollback.md).

The later [Nextcloud/code-server custom-output batch](validation/custom-image-security.md) builds the complete public custom recipes, scans the actual resulting IDs and records separate upgrade/fresh-root recovery evidence. These candidates stay outside module defaults and retain open security/licensing gates; they are not replacements for the original inventory or a scan of installed server images.

The [personal-data/database batch](validation/personal-data-security.md) adds a separate seven-profile experiment with actual runtime image scans/SBOMs, signed OS refreshes, maintained-source helper builds and same-major database/content/recovery validation. Its [policy and intake guide](../security/personal_data/README.md) refuse missing roles, diagnostic substitutes, mixed producer identities and fake unchanged-image upgrades. Accepted candidates retain their original provenance and open findings; no module or production image is automatically promoted.

The control and utility batch records separately scanned application and supporting images, authenticated synthetic use and independent restores. The results preserve remaining package and license observations with the exact workflow source. [Security batch 3 evidence and reproduction steps](validation/control-image-security.md)

The optional media batch records pinned upgrade candidates, stopped-state backup and recovery evidence, and separately scoped helper-image comparisons. FlareSolverr remains an open upstream image finding. [Security batch 4 evidence and reproduction steps](validation/media-image-security.md)

The cross-batch triage tracks all 93 critical scanner occurrences on the 40 validated candidate image records. It records package-specific applicability, same-suite fixes, publisher dependencies and release license decisions. [Critical findings and license triage](validation/candidate-security-license-triage.md)

The Immich OpenEXR and AFFiNE Perl follow-up validates the two same-suite updates with signed package inputs, fresh scans and 36 upgrade and recovery checks. [OpenEXR and Perl validation](validation/openexr-perl-security.md)

The [complete candidate comparison](validation/security-candidates.md) records safer candidates, unchanged upstream images, worse candidates and unpromoted compatibility work. The [stateful workflow](../.github/workflows/stateful-security-upgrades.yml) runs only on disposable hosted Linux. It accepts `all`, `kuma`, `vaultwarden`, `firefly` or `paperless`, uses checksum-locked historical source, and tests synthetic content rather than household data:

```sh
gh workflow run stateful-security-upgrades.yml --ref main --field module=all
```

The test never edits a historical plan, Compose file or backup manifest to disguise an image change. It writes a separate explicit upgrade fixture, permits only reviewed same-publisher digest replacements, and compares effective permissions, commands, environment, ports, mounts, network attachments and resource limits. A controlled stop establishes an outage; it does not simulate an interrupted schema migration. Recovery uses the original backup in a different root/project and verifies the old binary and actual content after restart.

Kuma and Vaultwarden recovery explicitly recognize only the exact historical image sets recorded in the policy plus their current pins. An accepted historical backup chooses its original image. Kuma's recovery archive sets container ownership without changing owner-private host backup permissions or adding runtime capabilities. Vaultwarden preserves verified recovery state across subsequent starts, rather than overwriting exclusively created browser evidence. All other historical application recovery uses its matching archived toolkit source. These are bounded version pairs, not arbitrary downgrade support.
