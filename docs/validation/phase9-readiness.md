# Phase 9 recovery and support readiness

Prepared 2026-12-09 for `0.10.0-rc.1`.

The public baseline is locked to the SHA256 values of the published `v0.10.0-alpha.2` Windows bootstrap summary and three `v0.10.0-alpha.3` compatibility evidence files. These historical results retain their original source commits, runtime versions, native targets and synthetic-data scope.

The [failure workflow](../../.github/workflows/phase9-failure-recovery.yml) must pass 22 actual Linux amd64 crash/restore checks using separately checked-out immutable `v0.10.0-alpha.3` application source. It includes real database/application process kills, staged transaction rollback, content persistence, corrupted and mismatched backup refusal, occupied-target preservation, interrupted-restore refusal and a fresh-root semantic restore/restart. Field validation checks coverage and scope; it cannot authenticate a handwritten report. Release acceptance also requires the successful exact-commit hosted trial and matching artifact digests. A mock, health-only check or backup file alone is not accepted as runtime evidence.

The review job downloads public baseline evidence and the reduced fault proof only. It requires an accurate incomplete assessment with all five unverified gates preserved. Green workflow status is not full Phase 9 acceptance. Current native POSIX and standard cross-platform regressions must also pass on the exact release controller before publishing this candidate.

The local hardware command is read-only and its private output is not a public release artifact. It observes core runtime prerequisites but does not validate storage identity, GPU workloads, resource pressure or whole-machine recovery. Existing production services and resource allocations are unchanged.

The [support matrix and owner handoff](../phase9-recovery-review.md) distinguish validated core/reference roles from unavailable fresh-machine, ARM64/macOS application, interrupted-upgrade and physical-storage evidence. All reports retain `phase9_complete: false`, `ready_for_phase10: false` and `production_recovery_certified: false`. This is a release candidate for remaining validation, not a completed stable phase.
