# Native Linux and macOS compatibility evidence

Prepared 2026-12-06 for `0.10.0-alpha.3`.

## Required native matrix

The [POSIX workflow](../../.github/workflows/phase9-posix-compatibility.yml) must pass native Linux amd64, Linux ARM64, macOS Intel and macOS Apple Silicon with both CPython 3.12 and 3.14, followed by its strict eight-case evidence review. Each case supplies actual supported and rejected Python versions, kernel architecture/version, source hashes, 28 true checks, fixture checksum and reduced host facts. A GitHub job label or unit fixture alone cannot satisfy this runtime gate.

The shell now finds supported versioned interpreters and accepts one explicit executable without evaluating a command string. It uses isolated imports and preserves relative settings, working directory and exit status. Storage checks exercise actual modes/owner IDs, no-overwrite behavior, symlinks, hardlinks, permission refusal, nonblocking process locks and journal-boundary interruption/resume. Read-only host checks retain unavailable Docker and unknown memory facts rather than assuming readiness.

The native macOS tests exposed a real listener-parser defect: lsof's unbound UDP wildcard records invalidated the entire inventory, hiding active TCP/UDP listeners. The parser now skips only that known inactive UDP shape and still rejects unknown records. A separate test-fixture correction resolves macOS's controlled temporary-directory alias before selecting its private output path.

The durable `posix-compatibility-summary.json` release asset must match the exact controller commit and successful nine-job workflow. Its eight individual proofs can be downloaded for their declared fourteen-day retention. Confirm GitHub artifact digests and source hashes before relying on the result. The release's `SHA256SUMS` covers its reduced evidence assets.

## Separate Linux application evidence

The existing [tagged-source clean-machine workflow](../../.github/workflows/phase9-clean-recovery.yml) remains unchanged: source application code is immutable `v0.8.0`, the Paperless producer and consumer are separate Linux amd64 hosts, the encrypted repository travels independently of its dedicated recovery key, and real original-content checks plus restart are required. Rehearsing it on the current controller supplements native CLI testing without changing its historical source policy or certifying ARM64/macOS application recovery.

## Open acceptance

No local Windows production container is started, stopped or adopted by this milestone. Physical power loss, arbitrary mid-write durability, interrupted application/database upgrades, fresh Windows desktop recovery, Linux ARM64 application recovery and macOS Docker application recovery remain unverified. Case sensitivity does not certify external/network filesystem suitability. Phase 9 and production recovery certification stay false in both evidence contracts. The older Phase 8 public-source access-policy gate also remains open.
