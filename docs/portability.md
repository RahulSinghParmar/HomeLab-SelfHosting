# Tagged-source portability and clean-machine recovery

Phase 9 begins with a bounded rehearsal rather than production migration. The coordinator tests a separate immutable published source tree, using synthetic data and independently supplied recovery credentials. A public repository alone cannot restore personal application data or account identities.

The source is `v0.8.0`, commit `74e9d16ce3daf6e576a55d20d9c507ae96870c0d`. This first trial intentionally restores the same compatible application version. It does not upgrade that source or use an unfinished Phase 8 deployment as the recovery baseline. [Policy](../modules/portability/rehearsal.json) and [validation contract](validation/portability.md) define the scope.

## Select a target

```sh
python -m homelab portability plan --target windows-amd64 --modules core paperless-ngx
python -m homelab portability plan --target linux-amd64 --modules core paperless-ngx
python -m homelab portability plan --target macos-arm64 --modules core
```

Plans never execute application operations. An unsupported optional module is explicitly blocked while eligible selections remain usable. A wholly blocked selection exits with code 2. These are rehearsal eligibility decisions, not a new claim that an application cannot run on a platform covered by earlier module evidence.

| Layer | Declared targets | Actual exercise |
| --- | --- | --- |
| Core checkout and storage | Windows amd64; Linux amd64/arm64; macOS amd64/arm64 | Native launcher, Python entry point, paths with spaces, synthetic journal interruption/resume, preserved secret/content, missing storage parent and insufficient memory budget |
| Full application recovery | Paperless-ngx on Linux amd64 | Separate source/consumer hosts, encrypted off-host snapshot, independently supplied key, original fixture checksum, application import and restart |
| Other combinations | Not yet declared for this milestone | Explicitly blocked/unverified; no emulation or mock runtime substituted |

The [GitHub runner reference](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) documents the selected hosted labels. Each core job verifies its actual OS and CPU architecture. Core execution on ARM64 does not certify ARM64 container images, database recovery or GPU acceleration. Hosted macOS has no assumed Docker Desktop/nested-VM runtime.

## Rehearse on disposable hosts

```sh
gh workflow run phase9-clean-recovery.yml --ref REVIEWED_BRANCH_OR_TAG
```

The workflow uses the existing dedicated `PAPERLESS_DR_TEST_PASSWORD` Actions secret from the synthetic recovery workflow. It creates no real account or production recovery key. The secret must remain separate from the encrypted transport artifact; it is injected independently into the source and clean consumer. No private topology, real data or production credentials are uploaded.

Five core jobs and the application producer can run independently. The consumer is a new Linux amd64 job that receives only the encrypted repository/nonsecret manifests and the separate key. A final job requires all five actual core proofs and one complete application proof on the same controller commit. Source application code and images come from the locked release checkout; the new controller adds orchestration and evidence without patching that release.

The consumer verifies full Restic repository data, performs application import, compares the real inventory including original-file hashes and repeats the check after stop/start. Health alone does not pass. See the existing [Paperless recovery guide](paperless-vault.md) for the underlying consistency and recovery contract.

Only encrypted repository data and nonsecret manifests use the seven-day transport artifact. Sanitized core/application proofs expire after fourteen days; the summary lasts thirty days. Source keys, decrypted data and application volumes stay on their disposable jobs and are not uploaded. These trial lifetimes are separate from the owner-operated 7/4/3 backup policy.

## Fault coverage and limits

| Scenario | Implemented exercise | Remaining evidence |
| --- | --- | --- |
| Interrupted operation | A real child process exits after a committed synthetic content journal boundary; a new invocation resumes without secret rotation | Physical power loss, arbitrary mid-write durability and interrupted application/database upgrades |
| Missing storage | An absent parent is rejected without creating replacement storage | Real unplugged/replaced disks, mount identity and network storage failures |
| Insufficient memory | Actual planner refuses a declared one-GiB budget for Paperless | Physical memory pressure, OOM kill and load recovery |
| Wrong recovery secret | Actual Restic authentication refuses a generated wrong key before restore state is created; the correct independent key then restores | Lost physical owner key and real offline-key custody |
| Unavailable registry | Real Docker manifest lookup reaches a dedicated loopback TLS registry fixture returning HTTP 503 and fails; pre-pulled pinned images then permit restore | Real provider outage, uncached-image recovery and an owner image archive/mirror |

The registry fixture uses `--insecure` only against its temporary IPv4-loopback TLS server and disposable self-signed certificate. Real application images and Restic downloads keep normal TLS and reviewed digest/checksum validation. The fixture uses a separate empty Docker client configuration and receives no registry credentials. No shared service or network protection is disabled to inject faults.

## Measurements and evidence

The encrypted snapshot's actual timestamp is read independently on both hosts. `snapshot_age_seconds` measures its age when the consumer worker begins. It describes synthetic backup freshness, not measured business-data loss or a production RPO guarantee.

`restore_elapsed_seconds` covers the worker's tool installation, fault checks, decryption, application import and restart. It excludes earlier VM provisioning, artifact download, image pulls and operator decision time. The first trial bounds that interval at 1,800 seconds and snapshot age at 3,600 seconds. Those are rehearsal gates, not an end-to-end production recovery SLA.

```sh
python -m homelab portability verify --reports /absolute/private/reports --controller-sha EXACT_CONTROLLER_COMMIT --output /absolute/private/summary.json
```

Retain the six sanitized report files under the selected reports directory. Verification rejects mixed source commits, missing/duplicate targets, false or unknown checks, empty data, checksum gaps and invalid timings. Output uses the normal private, no-overwrite JSON guard. A valid summary deliberately keeps `phase9_complete` and `production_recovery_certified` false.

## Follow-on work

The next bounded milestone, `0.10.0-alpha.2`, adds [Windows installation preparation](windows-clean-install.md) with a checksum-pinned private runtime, native shell tests and an explicit full-OS/content-recovery checklist. See [bootstrap evidence](validation/windows-bootstrap.md). It leaves the alpha.1 tagged-source policy and recovery summary unchanged and does not certify a fresh Windows desktop or reboot.

Expand application recovery one module at a time, then add real clean Windows/Linux/macOS Docker targets where available, image/cache recovery, storage identity checks and controlled application-upgrade rollback. Complete operator RPO/RTO and hardware-failure exercises separately. Phase 8's unresolved hosted-source 403, optional VPN route, Glances/office origins and client-policy gaps remain visible; this local recovery milestone does not close them.

Version `0.10.0-alpha.3` adds a separate [native POSIX compatibility matrix](linux-macos-compatibility.md) on the exact candidate commit, with eight Linux/macOS architecture/Python cases and read-only host probes. Its `verify-posix` summary is separate from the six-report immutable-source recovery summary above; they must not be mixed or relabelled as full platform recovery.
