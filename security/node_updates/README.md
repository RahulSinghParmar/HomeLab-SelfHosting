# Isolated application dependency trials

Use these tools to assess the pinned **Linux amd64** AFFiNE and Uptime Kuma candidates. The [workflow](../../.github/workflows/node-image-security.yml) runs on disposable hosted machines. It builds test images locally on the runner, creates synthetic content and discards the runner. It has no registry push, service deployment or release step.

## Run the trial

From a reviewed commit on the default branch, start both profiles with the GitHub CLI.

```sh
gh workflow run node-image-security.yml --ref main --field profile=both
```

Use `profile=affine` or `profile=kuma` to rerun one failed job. Require a complete successful job for each profile. The verifier rejects mixed commits within a single workflow run. Keep the immutable job URLs and check that each job used a reviewed commit from this repository.

The trial uses three image IDs per application.

1. **Original** is the earlier application used for backup and rollback. This is the signed OS refresh before the Perl fix for AFFiNE, and the pinned publisher image for Kuma.
2. **Parent** includes the earlier AFFiNE Perl fix or Kuma OS refresh. Its build context must match the historical record.
3. **Candidate** adds one application layer to the parent using the [package lock](lock.json). It preserves the existing OS inventory and runtime settings. The installer checks package ownership paths, dependency versions and installed metadata. A process with dropped capabilities and no network verifies imports and behavior.

Within a job each image is scanned against the same frozen databases. A scan tests installed package versions, while the application exercises test the original and candidate in independent storage. The parent supplies the matched scan comparison. There is no test claim for a parent-to-candidate data migration.

AFFiNE uses Node directly for the server and database migration. The runtime-only experiment verifies the exact standalone npm tree and its two command links before removing them from the final filesystem. It retains Node and the application’s own tar dependency. Installing or updating packages with npm or npx inside this experimental container is unavailable. The parent layers still contain the upstream files, so image redistribution remains subject to their terms.

## Check the results

Read the workflow and artifact metadata in GitHub. Confirm the exact head SHA, the workflow path, job success and the SHA-256 digest for the corresponding `node-update-affine` or `node-update-kuma` ZIP. For example, use the following commands with the chosen run ID.

```sh
gh run view RUN_ID --json headSha,jobs,url,workflowName
gh api repos/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/RUN_ID/artifacts --jq '.artifacts[] | [.name,.id,.digest,.expired]'
```

Save the **original ZIP files** from the run outside the checkout. The workflow requests 30 days of retention. Retain verified copies privately if you need to rerun the comparison after expiration. An archive repacked from downloaded files will have a different digest.

```sh
python -I -B security/node_updates/report.py --affine AFFINE_ZIP AFFINE_SHA AFFINE_JOB_URL AFFINE_ZIP_SHA256 --kuma KUMA_ZIP KUMA_SHA KUMA_JOB_URL KUMA_ZIP_SHA256
```

The [report tool](report.py) reads ZIP members in memory, checks both archive hashes, verifies each proof and all six software inventories, then replaces exactly two application roles in the [historical comparison](../reconcile/README.md). It rejects new high or critical package findings even if total counts fall. Only the paired parent and candidate scans measure the package change. The 40-role comparison combines different scan dates.

The command also accepts an extracted directory for debugging and records `archive_bytes_verified: false` for that input. For a release review, require verified ZIP bytes for both profiles. A digest check confirms the bytes supplied. The GitHub job origin and digest must be checked independently against the authenticated service.

## Review a package change

The generic secret scanner reported the **public** npm verification key in the source, history and generated archive. On 18 December 2026 the complete key record matched [npm's published signing keys](https://registry.npmjs.org/-/npm/v1/keys). The verifier parsed the public P-256 key and checked its DER fingerprint. The [review rule](../../homelab/security_review.py) retains the observation and binds the path, scanner rule, exact line, file hash and historical commit where applicable. Any change to the lock file requires a new review.

Review the npm registry signing key, exact release signatures, integrity values, license files and extracted member hashes before changing the lock. Never install these packages into running containers. The remote registry is contacted only for the selected archives. The build uses no package lifecycle scripts. Test every changed package in the relevant application and retain unresolved findings.

```sh
python -B -m unittest discover -s tests -p "test_node*.py"
```

A successful trial leaves the module defaults, existing release assets and production approval unchanged.
