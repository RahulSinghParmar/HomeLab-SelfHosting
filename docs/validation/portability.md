# Phase 9 first-milestone validation contract

Prepared 2026-12-04. This record defines the evidence required for `0.10.0-alpha.1`; a file's presence or offline test success is not proof that its hosted runtime passed.

## Local preflight

The Windows amd64 reference host checked out the published `v0.8.0` commit into a separate detached worktree outside the active checkout. Its actual native/Python launchers succeeded from a directory with spaces. A child process exited at the committed synthetic content checkpoint; subsequent activation resumed with identical secret bytes and nonempty fixture content. Missing-parent and insufficient-budget guards refused their inputs. This was a local core trial, not a clean Windows Docker application restore.

No live homelab container was started, stopped, adopted, upgraded or restored by that trial. Private synthetic files and the detached public-source worktree remain outside Git for inspection. Their existence does not certify physical power-loss durability.

## Required hosted release evidence

The [manual clean-machine workflow](../../.github/workflows/phase9-clean-recovery.yml) must pass all five actual core targets, the independent tagged Paperless producer and recovery jobs, and aggregate evidence review on the exact controller commit. Each core proof records actual platform/architecture/Python information and the same deterministic fixture checksum. The application proof binds nonempty content and transport checksums, separate key supply, real wrong-key/registry refusal, import/restart and measured snapshot age/restore interval.

The release's sanitized `portability-summary.json` asset is the durable bounded result. The originating workflow also retains individual proof artifacts for its declared retention period. Confirm run/commit identity and successful status before relying on an artifact; unit fixtures and a green static matrix do not replace the runtime workflow.

## Certification boundary

Passing this milestone validates tagged core execution on its five declared targets and one full Linux amd64 Paperless recovery path. It does not validate all application/platform combinations, Windows ARM64, physical power loss, interrupted database upgrades, actual missing drives, registry-provider outages, production data recovery or operator end-to-end RPO/RTO. Phase 9 stays open and Phase 8's external-source gate remains unresolved.
