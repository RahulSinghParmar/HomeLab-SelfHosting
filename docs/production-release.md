# Phase 10 production release preparation

The post-RC1 [acceptance reconciliation](production-acceptance.md) consumes locked published evidence and distinguishes one passed-for-RC1 scanner gate from nine open gates. The frozen prerequisite report below remains intact; its ten `unverified` labels are not a consolidated current decision. The reconciliation grants no stable approval and performs no service operations.

The **1.0.0-rc.1 handoff** provides the [maintenance guide](maintenance-guide.md), [complete module/platform matrix](release-support.md) and [historical-evidence custody checks](validation/release-handoff.md). It is a prerelease, not stable production approval. Current source/package checks are separate from the unchanged alpha.4 application results and dated image findings. `phase10_complete` remains false.

`1.0.0-alpha.1` starts production-release preparation. It supplies newcomer/operations guides, tracked-source packaging, a dependency-reference inventory and first-run command rehearsals. Stable `1.0.0` and full production recovery remain blocked. The [roadmap](roadmap.md) still requires actual recovery, security, licensing, screenshots and independent user evidence.

The `1.0.0-alpha.2` [security/privacy/dependency review](security-review.md) adds actual maintained scanner evidence and a Portainer TLS correction. Its image findings remain blocking. The base prerequisite assessment explicitly does not auto-ingest that separate evidence.

The `1.0.0-alpha.3` [selected-application walkthrough](new-user-walkthrough.md) adds actual installation, browser checks and Glance image upgrade/health-failure recovery. Toolkit source/settings compatibility is tested separately from application state. Its automated and reference-host evidence cannot clear independent human, fresh-machine or database-migration gates.

The `1.0.0-alpha.4` [stateful security remediation](security-remediation.md) selects tested official image refreshes for Kuma, Vaultwarden, Firefly III and Paperless. It adds explicit historical-image recovery, restore fixes and separate current/rollback reference counts. Its [validation record](validation/security-upgrades.md) requires real new-version installation/backup/recovery as well as upgrade and old-version rollback. Production services are unchanged and stable acceptance remains blocked.

## Assess the current gates

Download **`phase9-readiness.json` from `v0.10.0-rc.1`**, not a similarly named later file. Choose a private output parent outside Git:

```sh
python -I -B homelab_cli.py release assess --recovery-review /absolute/private/phase9-readiness.json --output /absolute/private/production-review.json
```

On Windows use equivalent absolute paths such as `C:\HomelabPrivate\phase9-readiness.json`. The command checks the published file's fixed SHA256 and original controller identity. It returns **exit 2**, writes `status: blocked`, and preserves ten unverified gates: the five [Phase 9 recovery tests](phase9-recovery-review.md), Phase 8 external-access acceptance, a maintained secret scanner/history review, current dependency/image/license review, annotated synthetic application screenshots, and an independent full newcomer installation/operations exercise. Hand-edited booleans or a successful CI job do not waive them.

Preparation is authorized independently of stable acceptance. The CLI contains no stable-publish command and this packager rejects stable version strings. Changing an evidence policy requires an implemented review, not a flag in a private settings file.

## Build a reproducible source kit

Use an exact reviewed clean Git checkout. Commit reviewed changes first; any untracked input or modified tracked file blocks packaging. The output directory must be new, outside every Git checkout and under an existing parent:

```sh
python -I -B homelab_cli.py release package --recovery-review /absolute/private/phase9-readiness.json --output-dir /absolute/private/release-kit-v1
```

The kit contains:

- `HomeLab-SelfHosting-1.0.0-rc.1.zip`: tracked source plus a per-file hash manifest, with sorted members, fixed timestamps/modes and stored ZIP entries for byte reproducibility across supported Python runtimes.
- `dependency-inventory.json`: digest references, pinned CI actions, browser package-lock identities and explicitly unversioned build packages.
- `release-readiness.json`: source commit and unresolved production gates.
- `SHA256SUMS`: hashes of those exact three artifacts.

The packager verifies every exported member against its Git blob identity, refuses links/submodules, case-colliding/nonportable/oversized entries and unreviewed binary artifacts, and runs the existing publication-pattern guard on every source member. Ignored/untracked application state is never collected. It does not contact Docker, pull images, install packages, change application settings or upload anything. Exit 0 means source packaging completed; it does not permit stable publication.

The static inventory is **not** an installed-image SBOM, a maintained secret scan or current vulnerability/license clearance. Digest pins identify bytes; unversioned distro package installation still prevents claiming fully reproducible custom image builds. The project [MIT license](../LICENSE) covers project source; this release does not declare third-party applications or images cleared for redistribution. Container images, browsers, toolchains, extensions and recovery tools need their own documented provenance/license/security review before the stable gate can pass. No such binaries are bundled in this source kit.

## Validate and publish a prerelease

Run the repository and phase validators, full regression suite, publication/history guard and staged-diff review. Push a coherent commit. Require its exact-source cross-platform matrix and [three-platform first-run workflow](../.github/workflows/release-readiness.yml) before an annotated tag and prerelease. The trial packages twice, verifies extracted content and executes the offline newcomer commands without a Git directory; it is not a full Docker/application/browser/reboot installation test.

Review the complete public artifact allowlist for credentials, private identifiers and binary material. Download published assets again and compare every byte/hash. Keep `v0.8.0` latest stable while later gates remain unresolved. Never move an existing tag or call this preparation complete production acceptance. See [the validation record](validation/production-release.md).
