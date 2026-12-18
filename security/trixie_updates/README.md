# Paired Paperless and Trixie trials

This review uses the previous hardened Linux amd64 image as the starting point. It never reads application credentials, backups or Docker configuration from an existing installation. Changes apply only to temporary test projects. The two Nextcloud roles use the same application recipe and exercise different service configurations.

| Profile | Input held constant | Test change |
| --- | --- | --- |
| `paperless` | Hardened PostgreSQL 18 and Valkey | Paperless 3.6.0 to 3.6.2, Django 5.2.19 to 5.2.20, refreshed OS layer |
| `code-server` | Editor 4.150.0, Node and developer tools | Trixie linux-libc-dev 6.12.121-1 to 6.12.122-1 |
| `nextcloud-custom` | Nextcloud 34.0.7, original module helpers | Same header package, WebDAV, background job and SMB fixtures |
| `nextcloud-data` | Nextcloud 34.0.7, reviewed database and cache | Same header package on app and cron, including database restore |
| `firefly` | Firefly III 6.7.17, MariaDB 10.11 and cron | Same header package with finance fixtures |

## Run in isolation

Use a reviewed commit on the repository's main branch. The manual job has read access to repository content, no deployment steps and no registry push. It requires an empty local Docker engine on a disposable GitHub-hosted Linux runner. Each matrix entry runs on its own machine. No global Docker prune is used.

```sh
gh workflow run trixie-security.yml --ref main -f profile=all
```

For a targeted rerun, replace `all` with one profile from the table. Inspect the producer commit, job and conclusion for each artifact independently. Record unsuccessful attempts. A successful workflow only establishes completion of the trial. The offline verifier must also accept the comparison.

## Review the evidence

1. Start from the [previous review](../../docs/validation/critical-image-refresh.md). Verify the publisher index, Linux amd64 configuration, Debian package hash and dated archive inputs in [build.py](build.py). The offline header transaction checks APT signatures on the pinned historical archive. Expiry is relaxed for that snapshot only. It must install one package in one layer and preserve the runtime identity. Paperless uses a separate application build with signed OS updates.
2. Check the GitHub repository, workflow, branch, exact commit, job identity, successful conclusion, artifact size and digest against authenticated metadata. Keep the five unmodified ZIPs in a private directory under the profile names, for example `paperless.zip`. The original [artifact records](inputs.json) are frozen. Collect the archives before the 30-day retention period expires.
3. Run the checks below from the repository root with Python 3.12 or newer. The report reader works offline. It only parses the three expected JSON members in each ZIP and never extracts or executes code. Compare the generated JSON with the [reviewed evidence](../../docs/validation/trixie-security.json).
4. Verify both package versions through the actual image inventories and the running fixtures. Review each paired scan using its original frozen database, including duplicate package occurrences. Reject a missing target in the baseline, an unresolved target in the candidate, or any added high or critical package and advisory pair. Record any change between the earlier roster and the newly built baseline separately.

```sh
python -B -m unittest discover -s tests -p "test_trixie*.py"
python -I -B security/trixie_updates/report.py /path/to/private-evidence
```

## Recovery criteria

Before handoff, create synthetic content, make a consistent backup and preserve the original image. Upgrade the existing test storage, check content and restart. Stop the candidate and restore the original backup into separate storage using the original image. Recheck the content after restart. Independently create a new candidate project, populate it, back it up and restore it into another fresh root.

For Paperless, verify the text PDF and an image-only OCR fixture through the document model. Require the same stored file hashes, metadata, one OCR term match, the selected Django version and no pending migrations. The query is an ORM lookup. Browser search and interrupted-migration recovery require separate evidence. Recovery uses the document exporter and importer. The backup also contains a checked PostgreSQL dump and filesystem copies.

These tests do not modify a host kernel, sign off redistribution, authorize production updates or test recovery of a particular user's live data. For a subsequent review preserve the existing snapshot and bind new jobs to new metadata.
