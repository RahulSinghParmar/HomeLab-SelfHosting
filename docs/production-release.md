# Production release preparation

The [1.0.0 local installer](releases/v1.0.0.md) has a separate scope. The production assessment below covers broader operations and disaster recovery. An installer release does not close those requirements.

The post-RC1 [acceptance reconciliation](production-acceptance.md) consumes locked published evidence and distinguishes one passed-for-RC1 scanner gate from nine open gates. The frozen prerequisite report below remains intact; its ten `unverified` labels are not a consolidated current decision. The reconciliation grants no stable approval and performs no service operations.

The **1.0.0-rc.1 handoff** provides the [maintenance guide](maintenance-guide.md), [complete module/platform matrix](release-support.md) and [historical-evidence custody checks](validation/release-handoff.md). It is a prerelease, not stable production approval. Current source/package checks are separate from the unchanged alpha.4 application results and dated image findings. `phase10_complete` remains false.

The initial production preparation introduced newcomer guides, tracked-source packaging, a dependency inventory and first-run rehearsals. Full production acceptance still requires the [remaining evidence](production-acceptance.md).

The `1.0.0-alpha.2` [security/privacy/dependency review](security-review.md) adds actual maintained scanner evidence and a Portainer TLS correction. Its image findings remain blocking. The base prerequisite assessment explicitly does not auto-ingest that separate evidence.

The `1.0.0-alpha.3` [selected-application walkthrough](new-user-walkthrough.md) adds actual installation, browser checks and Glance image upgrade/health-failure recovery. Toolkit source/settings compatibility is tested separately from application state. Its automated and reference-host evidence cannot clear independent human, fresh-machine or database-migration gates.

The `1.0.0-alpha.4` [stateful security remediation](security-remediation.md) selects tested official image refreshes for Kuma, Vaultwarden, Firefly III and Paperless. It adds explicit historical-image recovery, restore fixes and separate current/rollback reference counts. Its [validation record](validation/security-upgrades.md) requires real new-version installation/backup/recovery as well as upgrade and old-version rollback. Production services are unchanged and stable acceptance remains blocked.

## Assess the current gates

Download **`phase9-readiness.json` from `v0.10.0-rc.1`**, not a similarly named later file. Choose a private output parent outside Git:

```sh
python -I -B homelab_cli.py release assess --recovery-review /absolute/private/phase9-readiness.json --output /absolute/private/production-review.json
```

On Windows use equivalent absolute paths such as `C:\HomelabPrivate\phase9-readiness.json`. The command checks the published file's fixed SHA256 and original controller identity. It returns **exit 2**, writes `status: blocked`, and preserves ten unverified gates: the five [Phase 9 recovery tests](phase9-recovery-review.md), Phase 8 external-access acceptance, a maintained secret scanner/history review, current dependency/image/license review, annotated synthetic application screenshots, and an independent full newcomer installation/operations exercise. Hand-edited booleans or a successful CI job do not waive them.

The kit builder supports prereleases and the versioned local installer. For 1.0.0 it checks the installation code, launchers, catalog and module definitions against the reviewed RC2 inputs, with version labels normalized. It refuses changes to the production approval flags. There is no automatic publication command.

## Build a reproducible source kit

Use an exact reviewed clean Git checkout. Commit reviewed changes first; any untracked input or modified tracked file blocks packaging. The output directory must be new, outside every Git checkout and under an existing parent:

```sh
python -I -B homelab_cli.py release package --recovery-review /absolute/private/phase9-readiness.json --output-dir /absolute/private/release-kit-v1
```

The kit contains:

- `HomeLab-SelfHosting-1.0.0.zip` contains tracked source, a manifest and per-file hashes. Fixed ordering and timestamps allow reproducible builds.
- `dependency-inventory.json`: digest references, pinned CI actions, browser package-lock identities and explicitly unversioned build packages.
- `release-readiness.json`: source commit and unresolved production gates.
- `SHA256SUMS`: hashes of those exact three artifacts.

The packager verifies every exported member against its Git blob identity, refuses links/submodules, case-colliding/nonportable/oversized entries and unreviewed binary artifacts, and runs the existing publication-pattern guard on every source member. Ignored/untracked application state is never collected. It does not contact Docker, pull images, install packages, change application settings or upload anything. Exit 0 means source packaging completed; it does not permit stable publication.

The static inventory is **not** an installed-image SBOM, a maintained secret scan or current vulnerability/license clearance. Digest pins identify bytes; unversioned distro package installation still prevents claiming fully reproducible custom image builds. The project [MIT license](../LICENSE) covers project source; this release does not declare third-party applications or images cleared for redistribution. Container images, browsers, toolchains, extensions and recovery tools need their own documented provenance/license/security review before the stable gate can pass. No such binaries are bundled in this source kit.

## Validate the local installer

Require the full regression matrix, [identical installation ZIPs](../.github/workflows/release-readiness.yml) across the three platforms and the [two-app smoke test](../.github/workflows/local-install.yml) at the exact release commit. Record the commit in the manifest and create an annotated tag only after the checks pass.

Review the public files, verify downloaded assets byte for byte and keep each tag immutable. The [original production validation record](validation/production-release.md) remains historical.
