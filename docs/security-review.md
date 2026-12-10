# Security, privacy, dependencies and documentation review

`1.0.0-alpha.2` adds an actual maintained-scanner review and a Portainer credential-transport correction. A completed review can contain blocking findings. This milestone does not approve stable `1.0.0`, certify the live homelab or bypass the [production acceptance gates](production-release.md).

## What is examined

The [manual review workflow](../.github/workflows/security-review.yml) runs on disposable hosted Linux with read-only repository permissions, no injected application/recovery credentials and no persisted checkout credentials. Scanner subprocesses receive an isolated home/configuration and no Actions/provider credentials. Existing private application data and production Docker resources are not read or modified.

Gitleaks `8.30.1` scans all reachable Git history, the exported tracked source and the generated source-release kit, including ZIP members. Trivy `0.77.0` reviews source package locks and every public digest reference found by the release inventory on **Linux amd64**. Six bounded shards use remote registries, not a Docker daemon, with vulnerability and package-license scanners. No severity filter, ignore-unfixed option or project vulnerability suppression is applied. Source/runtime build packages and non-amd64 images retain separate review requirements.

The [scanner manifest](../modules/releases/security-tools.json) pins archive bytes and the publisher's checksum-list bytes. Both must match before execution. These checks identify reviewed downloads; they are not independent signature verification or proof that a publisher can never be compromised. Trivy's [March 2026 incident advisory](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23) is part of the tool review. The pipeline uses the later immutable binary release, not a moving vendor scanner action or `latest` container.

Upstream references: [Gitleaks rules and redaction](https://github.com/gitleaks/gitleaks/tree/v8.30.1), [Trivy image options](https://trivy.dev/docs/latest/references/configuration/cli/trivy_image/), [Trivy license scope](https://trivy.dev/docs/latest/scanner/license/). The upstream tool repositories identify Gitleaks as MIT and Trivy as Apache-2.0; downloaded tools and third-party images are not bundled in the source kit. Package/license identification is not a legal compatibility decision.

## Raw findings remain visible

Raw scanner JSON and logs stay on the disposable runner. Only reduced identifiers, package versions, counts, database timestamps and checksums are published. Secret values, matches, source snippets, raw fingerprints, credentials, public addresses discovered from private systems and unfiltered exception bodies are excluded.

Gitleaks initially flagged a Paperless documentation row containing the words “API tokens” and generated per-file SHA256 entries. These are reviewed false positives, not scanner exclusions. The [triage ledger](../modules/releases/scanner-triage.json) binds the exact documentation path/commit/line to both blob and line hashes. A generated-checksum decision requires the exact generated manifest path, line and recomputed source-file digest. All observations remain in the reduced report with raw, reviewed and unreviewed counts. Changed text, other files, new rules or arbitrary 64-character values remain unreviewed and blocking. There is no broad test-directory, rule or entropy exemption.

Vulnerability totals are **package/advisory occurrences across image references**, not distinct exploitable issues in a running server. Shared base packages and repeated advisories can occur in several images. The report also counts distinct critical advisory IDs and critical occurrences with a reported fixed version. A successful remote scan is an observation, not an application upgrade approval. An error or unavailable registry is recorded explicitly and never converted to zero findings.

The inventory labels references used by current module/build files separately from references found only in release recovery/candidate policies. The final report shows both groups' counts. All groups remain scanned and included in the total; retaining an old rollback image does not make that image safe. These source roles do not assert which images are installed on a private server.

## Findings and safe remediation

The next [remediation investigation](security-remediation.md) compares official candidate images and requires isolated application upgrade/recovery evidence before a runtime pin is promoted.

The [initial diagnostic run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48487654539), on source `43b5d1c20b644957ad35d521320b0bb16cddff44`, scanned 45/45 image references without operational scan errors. It reported 589 critical and 13,782 high package/advisory occurrences. Uptime Kuma, FlareSolverr, Firefly III, Paperless, Karakeep and the Immich PostgreSQL image were among the first review priorities. These are dated diagnostics of the blueprint's pinned public images, not a scan of the current private server. Use the final release's JSON report for its exact observed counts and timestamps.

The dependency gate remains blocked. Review each relevant advisory, upstream fixed release, application/database migration path and effective exposure. Rebuild custom images before scanning their installed toolchains/extensions. Rehearse application-aware backup, exact content restore and upgrades before changing a tested pin. The [controlled update manager](docker-update-manager.md) and [rollback policy](upgrade-rollback.md) preserve those requirements. This review never runs `compose pull`, updates production or treats a tag change as a database rollback.

## Portainer transport correction

The isolated Portainer adapter previously used `CERT_NONE` for its self-signed HTTPS endpoint. It now retrieves **only the public leaf certificate** through the validated owned Docker container, requires TLS certificate validation and checks that exact leaf fingerprint before sending HTTP headers or an admin password/token. No system trust store is changed and no private key is copied.

The generated certificate may not name `127.0.0.1`; identity is the exact owned-container leaf rather than DNS hostname matching. A different leaf, unavailable certificate, changed ownership or verification failure refuses without an insecure fallback. The dedicated hosted trial exercises correct-pin authentication and nested-engine create/inspect/delete, and deliberately rejects a wrong pin. Unit tests assert that mismatched identity transmits no HTTP credentials. This covers the isolated default self-signed adapter, not arbitrary public/custom-certificate deployments.

The real Linux trial also exposed a startup permission failure: file-backed Compose secrets kept their host UID and private mode, while the root application had all capabilities dropped. The Linux-only plan now explicitly retains `DAC_OVERRIDE` for those read-only private binds and rejects any other added capability. Host permissions are not relaxed. Windows/macOS plans are unchanged. This exception is visible in the plan and requires a new Linux plan; it never adopts or modifies an existing production deployment. See the [module permission boundary](portainer-module.md).

## Privacy and documentation

Reusable Matrix policy and TURN examples use `example.com` placeholders; copying an example must never rename an existing Matrix identity. Dated historical validation records retain their original scope and attribution. The maintainer's intentionally public project-contact email is separate from deployment secrets. Private settings, reports, backups, personal accounts and storage contents remain outside the source kit.

The [first-run guide](first-run.md), [operations](operations.md), [troubleshooting](troubleshooting.md), [rollback guide](upgrade-rollback.md), documentation links and versioned ZIP names are reviewed with repository validators and extracted-source CLI rehearsals. These do not replace real application screenshots, independent installation, recovery/reboot or external-client acceptance.

## Verify the reduced evidence

Download the seven `security-proof.json` files into separate subdirectories and the scoped `portainer-tls.json` proof. Verify their release checksums and successful exact-source hosted workflow before using them:

```sh
python -I -B homelab_cli.py release verify-security --reports /absolute/private/security-proofs --controller-sha EXACT_COMMIT --output /absolute/private/security-review.json
```

Each scanner proof has a bounded 10 MB input allowance; ordinary settings retain their 2 MB ceiling. Duplicate keys and non-finite numbers remain invalid. The full reduced report is saved to the selected output, while the terminal shows a compact blocked/coverage/count summary.

The command refuses mixed source/tools, missing shards/TLS evidence, duplicate images, incorrect finding totals, unbound triage or raw secret material. A valid review still returns exit 2 with `status: blocked` while critical/high findings, legal/custom-build review or wider acceptance is unresolved. The baseline `release assess` command remains conservative and explicitly does not ingest this separate security evidence automatically. See [the validation record](validation/security-review.md).
