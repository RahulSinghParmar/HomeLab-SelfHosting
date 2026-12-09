# Failure recovery, hardware compatibility and support review

The integrated Phase 9 review combines immutable published compatibility evidence with a separate actual process-crash and restore-fault trial. It reports supported roles and missing acceptance evidence. A successful workflow does not waive missing hardware tests or certify complete production recovery.

## Declared support matrix

| Target | Validated role | Unverified role |
| --- | --- | --- |
| Windows amd64 | Reference-host and hosted core/ACL checks; private Python bootstrap | Fresh Windows desktop application restore, browser validation and reboot |
| Linux amd64 | Native core/host probes; independently keyed Paperless clean-host recovery; isolated process-crash/restore-guard trial | Whole catalog, real hardware/storage failure and interrupted database upgrades |
| Linux ARM64 | Native core, POSIX storage/locking and local Docker readiness | ARM64 application images and encrypted application recovery |
| macOS Intel | Native core, POSIX storage/locking and host/listener probes | Local Docker application installation/restart/recovery |
| macOS Apple Silicon | Native core, POSIX storage/locking and host/listener probes | Local Docker application installation/restart/recovery |

The actual native hosts are Ubuntu 24.04 and macOS 15 with CPython 3.12/3.14. Windows Server CI is not Windows desktop recovery. A local engine or multi-platform image manifest alone cannot certify an application. GPU enablement, emulation, network/external filesystems and different OS releases retain their separate evidence requirements. CPU fallback remains the default.

## Read-only hardware snapshot

```powershell
python -m homelab portability hardware --output 'C:\HomeLab Private\hardware.json'
```

```sh
sh ./bootstrap.sh portability hardware --output /absolute/private/hardware.json
```

Create the private output parent first. The report captures current architecture, CPU/RAM, Python and local Docker/Compose prerequisites through the existing read-only doctor. Remote Docker overrides remain blocked. It never installs drivers, enables GPU devices, changes memory/CPU limits, repairs permissions, starts workloads or modifies the selected Docker context. Storage identity and GPU workload validation stay false. Hardware readiness is an observation, not application-deployment permission. Keep personal inventory reports outside Git and public release assets.

## Actual isolated failure trial

The [manual failure workflow](../.github/workflows/phase9-failure-recovery.yml) checks out immutable application source `v0.10.0-alpha.3` (`b71a9554b6591e2265f579d393693fbe207492e4`) separately from the controller. It uses only disposable GitHub-hosted Linux amd64 and digest-pinned images. No production dataset, recovery secret, Docker socket mount, GPU device or privileged application is supplied.

The 22 named checks cover:

1. Healthy nonempty synthetic content and a consistent pre-fault backup.
2. Actual corrupted dump rejection, preserved damaged bytes, mismatched image-manifest refusal, missing backup refusal and no adoption of an occupied target.
3. PostgreSQL durability settings, a real staged uncommitted transaction, database `SIGKILL`/exit-137 evidence, actual crash-recovery logs, preserved committed rows and discarded uncommitted rows.
4. Application-process `SIGKILL`, healthy restart and unchanged document inventory.
5. A real child exit at the restoring journal boundary immediately before import. Replaying that partial target must refuse; it is stopped and quarantined, not repaired or resumed.
6. A new independent-root same-version restore from the original backup, disjoint named volumes, exact content and a further stop/start verification.

The failure hook injects a pre-import interruption; it does not claim a database migration was interrupted. A [Docker process kill](https://docs.docker.com/reference/cli/docker/container/kill/) does not cut power to hardware or exercise volatile storage-controller caches. PostgreSQL's [reliability documentation](https://www.postgresql.org/docs/18/wal-reliability.html) explains why those storage failures are distinct. The trial does not remove original named volumes or publish backup contents. Its application backups and partial projects stay on disposable runners.

The independent-machine encrypted recovery result remains separately attributed to immutable `v0.8.0` application source in [the earlier rehearsal](portability.md). It is not relabelled as a same-runner crash test or an upgrade result. Public baseline assets are SHA256-locked in [the review policy](../modules/portability/readiness.json).

## Produce the readiness report

Download the three JSON evidence assets from `v0.10.0-alpha.3`, `windows-bootstrap-summary.json` from `v0.10.0-alpha.2`, and the new failure proof. Then run:

```sh
python -m homelab portability assess \
  --baseline-root /absolute/private/published-baseline \
  --failure-proof /absolute/private/failure-proof.json \
  --controller-sha EXACT_FAILURE_CONTROLLER_COMMIT \
  --output /absolute/private/phase9-readiness.json
```

The assessment validates source/runtime identity, all actual failure checks, nonempty content, elapsed-time bounds and locked public baseline hashes. It saves a private no-overwrite report with the role-specific matrix. While required evidence is absent it returns **exit 2**, `status: incomplete`, `phase9_complete: false` and `ready_for_phase10: false`. The review workflow deliberately checks that truthful incomplete result; its green status means the review is accurate, not that missing tests passed. Handwritten booleans and automatic waivers are not accepted as hardware evidence.

## Required owner acceptance

Five gates remain visible until appropriate independent evidence exists:

- Fresh Windows desktop content restore, real browser workflow and a separately authorized reboot.
- macOS Docker application recovery on an actual suitable owner-operated Mac.
- Linux ARM64 application/image/recovery-tool compatibility and nonempty application restore.
- Interrupted database upgrade plus verified rollback/recovery on synthetic disposable data.
- Physical power/storage failure and replacement-drive identity on dedicated test hardware.

Do not perform physical failure drills on the running homelab. Select a separate PC/VM or appropriate dedicated hardware, provide the encrypted synthetic backup and key independently, and follow the application guide. Physical power interruption and upgrade rollback need their own reviewed procedures; process-crash evidence cannot substitute for them. See [the validation record](validation/phase9-readiness.md). Phase 9 remains incomplete and stable `0.10.0` must not be published while its required gates are missing.
