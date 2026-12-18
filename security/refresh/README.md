# Recheck the candidate inventories

The [December review](../../docs/validation/critical-image-refresh.md) keeps the earlier scan ledger intact. The source of each inventory matters. A follow-up may have replaced an image ID without replacing the old job link. The roster resolves the final image ID to the matching producer and inventory digest before reading anything.

## Verify the public comparison

Run from the repository root with Python 3.12 or newer.

```sh
python -B -m unittest discover -s tests -p "test_*refresh.py"
```

These offline tests recount all roles and check their provenance and approval boundaries. Full reproduction also requires the original evidence bytes.

## Collect the original evidence

Use a private directory outside the checkout. Retain the original ZIPs before GitHub's artifact expiration. A missing archive makes a new verification incomplete. Do not substitute a newer job with the same name.

1. For every job in [archives.json](archives.json), verify the repository, producer commit, job conclusion, artifact name, size and SHA-256 against authenticated GitHub metadata. Store the untouched ZIP in `inputs/` under its bare SHA-256 without an extension. One job can supply multiple roles. Never execute or unpack artifact code.
2. Verify each job in [inputs.json](inputs.json) against the same metadata and workflow path. Use the keys as file names, for example `refresh.zip`, `debian.zip` and `code-server.zip`. The inventory workflow is `inventory-refresh.yml` and the distribution workflow is `distribution-review.yml`. Use `custom-image-security.yml` for code-server and `personal-data-security.yml` for Karakeep and Paperless. Job metadata is checked by the operator before the offline comparison.
3. Verify `publisher.zip` from shard 0 of `security-candidates.yml`. Use the two digest references in `publisher_request` to check each registry index, Linux amd64 manifest and configuration digest. Check the release revision on the configuration against the upstream source commit. This comparison never replaces a project role.
4. Preserve the [Debian tracker JSON](https://security-tracker.debian.org/tracker/data/json) as `debian.json` at the original collection time. The feed changes continuously. Keep the exact upstream Paperless source lock at the recorded commit as `paperless-upstream.lock`. The two text hashes use LF line endings.
5. Run the command below against that directory. Compare the resulting JSON with [the checked-in report](../../docs/validation/critical-image-refresh.json). A different inventory, missing role, stale database, unexpected distribution decision, unmatched rebuild or failed recovery invalidates this snapshot.

```sh
python -I -B security/refresh/report.py /path/to/private-evidence
```

## Perform a new review

The following manual workflows run on disposable GitHub-hosted Linux runners. They do not deploy to a home server or publish a release.

```sh
gh workflow run inventory-refresh.yml --ref main
gh workflow run distribution-review.yml --ref main
gh workflow run custom-image-security.yml --ref main -f module=code-server
gh workflow run personal-data-security.yml --ref main -f profile=karakeep
gh workflow run personal-data-security.yml --ref main -f profile=paperless
```

The inventory workflow reads only the pinned repository artifacts using the job token during download. Trivy runs in a separate step with an empty ignore file and one frozen database. The distribution job checks the official signing fingerprints, signed repository indexes and package hashes. It inspects selected libraries and headers as data without installing the downloaded packages.

For a later snapshot, review the new authenticated metadata, tracker bytes, vendor notices and signed package selections first. Use new dated evidence and preserve the old locks. Compare like-for-like database digests and individual occurrences, including duplicates. An inventory refresh cannot establish runtime reachability, license clearance, a kernel patch or the state of a deployed service. Separate application trials are required for any proposed patch.
