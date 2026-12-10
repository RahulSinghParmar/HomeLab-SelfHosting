# Dependency and image remediation

Remediation changes the reusable blueprint only after isolated application tests pass. Existing server containers, private data, credentials, routes and resource limits are not upgraded by this review.

The [candidate comparison workflow](../.github/workflows/security-candidates.yml) accepts only immutable digest pairs from public repositories already present in the source inventory. It scans the original and proposed image with the same frozen CVE database on a disposable Linux amd64 runner. Scanner subprocesses receive isolated configuration and no provider/application credentials. Raw reports stay on the runner; reduced package/advisory observations and errors remain visible.

A lower scanner count does not approve an upgrade. Promotion also requires actual application version checks, original nonempty content, an application-consistent pre-upgrade backup, upgraded content verification and old-version recovery into fresh storage using that backup. Database migration reversal is never inferred from changing an image tag. Historical rollback images may still contain findings and must remain separated from current runtime recommendations.

The first investigation covers the complete published `1.0.0-alpha.3` image inventory and official release channels. Uptime Kuma's full image includes Chromium and embedded MariaDB; the blueprint's supported adapter explicitly uses SQLite and HTTP monitors. The [official slim variant](https://github.com/louislam/uptime-kuma/wiki/Docker-Tags) therefore merits testing without silently reducing the adapter's declared features. Full browser/MariaDB monitoring remains a separate capability decision.

Some publishers have no newer fixed image. FlareSolverr's official `v3.5.2` tag still resolves to the previously flagged digest as of 2026-12-11. Such findings remain blocked; a moving tag, an unreviewed fork or disabled scanner rules are not a remediation. Candidates that lack an available fix or pass security scanning but fail compatibility/recovery must not be promoted.

Final evidence must identify the exact source, immutable before/after images, CVE database, scan errors, application tests and remaining findings. Stable production acceptance stays blocked while its security/recovery requirements remain unresolved. See [the security review](security-review.md) and [upgrade/rollback policy](upgrade-rollback.md).
