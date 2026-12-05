# Windows private bootstrap validation

Prepared 2026-12-05 for `0.10.0-alpha.2`.

## Local runtime evidence

The official CPython 3.14.10 amd64 embeddable ZIP matched the reviewed SHA256, exact 12,619,664-byte archive, 37 files and 24,450,611 expanded bytes. The actual HTTPS download, private NTFS runtime preparation and embedded CLI `doctor --json` succeeded on the existing Windows amd64 reference server. The read-only doctor reached its existing Linux Docker engine and Compose CLI without changing configuration or application lifecycle.

The native test passed under Windows PowerShell 5.1.26100.10068 and PowerShell 7.6.9 with Python command discovery removed from PATH. It verifies native execution from a runtime path with spaces, relative settings/argument forwarding, core portability planning, propagated failure status, private permissions, same-byte reuse, missing-entry refusal/resume, changed-file preservation/refusal, unknown-file rejection, junction refusal, missing-parent/foreign/Git-root refusal, invalid archive refusal before state creation, original content and persistent PATH preservation. Synthetic files and reduced receipts remain outside Git.

This is a real runtime/bootstrap test on an existing Windows installation. It is not a new Windows OS install, full application restore or reboot test. No current homelab service was stopped, upgraded or migrated.

Hosted validation exposed an elevated-account default-owner difference. The bootstrap now assigns explicit ownership to newly created files, and the native trial also checks refusal/preservation of deliberately broadened permissions. Existing files are never adopted through permission repair.

## Hosted acceptance

The two `Private Windows runtime` jobs in [Validate blueprint](../../.github/workflows/validate.yml) must pass on the release's exact commit: one Windows PowerShell job and one PowerShell 7 job. They download the reviewed archive without setup-python, hide system Python during tests and retain only reduced bootstrap proof for fourteen days. Confirm successful run/commit identity before relying on these artifacts. Windows Server runner evidence cannot certify Docker Desktop on Windows 11.

## Open acceptance

An actual owner-selected fresh Windows PC or disposable desktop VM must still pass the [installation and content-recovery checklist](../windows-clean-install.md). No target was selected when this checkpoint was prepared. Local Hyper-V management requires additional Windows authorization, so no VM was created on the running server. Separate actual OS provisioning, Docker/WSL installation, original-content restore, browser validation and reboot evidence remain pending. Phase 9 and production recovery certification remain open; the existing alpha.1 five-platform core/Linux Paperless summary retains its original source and scope.
