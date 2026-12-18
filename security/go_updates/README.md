# Go runtime and recovery trials

The [manual workflow](../../.github/workflows/go-security.yml) runs against empty GitHub-hosted Linux amd64 engines. Its token has read-only repository access. No image is pushed and the trial does not load any workstation configuration. Each job freezes its own Trivy databases for the paired scans.

## Repeat the comparison

1. Inspect [the lock](lock.json), the [builder](build.py) and the three Dockerfiles. Verify the Go archive against the [Go downloads](https://go.dev/dl/) checksums. Compare source hashes with the pinned upstream commits and the [Cloudflare release](https://github.com/cloudflare/cloudflared/releases/tag/2026.12.2) asset digest. Review changes before replacing any pin.
2. Run `gh workflow run go-security.yml --ref main -f profile=both`. Individual jobs accept `matrix` or `kuma`. The workflow rejects a remote engine and an engine with pre-existing containers.
3. Use the GitHub Actions API to verify the successful job, workflow path, branch and producer commit. Retain the original `go-update-kuma` and `go-update-matrix` ZIP files privately. Compare each archive with the API size and SHA-256 digest. Artifacts expire after 30 days. A failed job can supply diagnostic files only.
4. From the trusted producer checkout, pass each intact ZIP, full commit, public job URL and SHA-256 without the algorithm prefix to the offline verifier. The operator supplies the authenticated GitHub metadata.

```sh
python -I -B security/go_updates/report.py --kuma KUMA_ZIP KUMA_SHA KUMA_JOB KUMA_DIGEST --matrix MATRIX_ZIP MATRIX_SHA MATRIX_JOB MATRIX_DIGEST
```

The reader checks bounded JSON members in memory. It verifies exact inputs, layer recipe, image identities, CycloneDX dependency edges, recovery observations and scanner scope. Any remaining finding on a detected Go package or new high or critical occurrence fails the comparison. A changed advisory feed can require fresh review.

## What the jobs test

- **Kuma** rebuilds the [earlier candidate](../spawn_updates/README.md) with its OS and Node fixes. It compiles the upstream health check and installs the pinned cloudflared Debian package offline, without a tunnel credential. It checks failed and successful health probes and the authenticated monitor fixture before and after recovery.
- **Matrix** checks the original gosu manifests before updating only `golang.org/x/sys` and the minimum Go version it requires. Check [the module hashes](https://sum.golang.org/lookup/golang.org/x/sys@v0.44.0) and [the module manifest](https://proxy.golang.org/golang.org/x/sys/@v/v0.44.0.mod) when reviewing the pin. The trial checks all inputs again after compilation. The pinned Debian-based Synapse image uses extracted packages. The trial builds a local Debian package and copies its files and matching status record. PostgreSQL gets the same static executable and license at the publisher layout. Both helpers must set the requested UID and GID, preserve the child exit status and fail on a missing command. Synapse, PostgreSQL and Element application versions stay fixed across all seven authentication observations.
- **Recovery** uses quiesced backups and distinct storage for the old and updated image restores. A failed trial never changes a module default. To revert during a rehearsal, restore the original backup to separate storage on the original images and verify its contents before using it. Retain the original backup independently of the candidate.

The trial covers synthetic data only. It gives no assurance about production backups, remote connectivity, ARM64 binaries, Windows-native services or redistribution rights.
