# Redis and Meilisearch companion notice review

Reviewed 18 December 2026. [Digest ledger](companion-notices.json) · [Publisher inputs](personal-data-security.md) · [Other packaged notices](artifact-licenses.md)

This read-only review covers three Linux amd64 **security candidates**. It leaves the original application pins, running services, release approval and license choices unchanged.

| Candidate | Verified publisher artifact | Remaining decision |
| --- | --- | --- |
| Nextcloud cache | Redis 8.2.13 on Alpine, seven layers | Review the [8.2.13 terms](https://github.com/redis/redis/blob/8.2.13/LICENSE.txt) and included modules. |
| AFFiNE cache | Redis 8.12.2 on Alpine, seven layers | Review the [8.12.2 terms](https://github.com/redis/redis/blob/8.12.2/LICENSE.txt) and included modules. |
| Karakeep search | Meilisearch v1.60.1, six layers | Preserve the [MIT](https://github.com/meilisearch/meilisearch/blob/v1.60.1/LICENSE-MIT) and [OpenLDAP](https://github.com/meilisearch/meilisearch/blob/v1.60.1/LICENSE-OPENLDAP) notices where applicable and resolve the edition boundary. |

## What was verified

The registry indexes, platform manifests, configuration blobs and **20 layer entries** were checked against their SHA-256 digests. The two Redis versions come from the image configurations. Each Redis image includes seven matching program files, including modules for Bloom, Search, Time Series and JSON. Meilisearch and meilitool were present in the search image. The receipt records the exact file digests.

No regular file path matched the case-insensitive license, licence, copyright, copying or notice search in these layers. This is a filename observation. It cannot detect text embedded inside executables, files named differently, or determine whether distribution conditions are satisfied. The checks inspect individual layers without reconstructing the merged filesystem.

### Redis

The [Redis license options](https://redis.io/legal/licenses/) for these versions include RSALv2, SSPLv1 and AGPLv3. The review records hashes of both tagged texts and makes no selection for an operator. Review the chosen terms, source and notice obligations for the proposed distribution or hosted use. Check the four bundled modules and other dependencies independently.

### Meilisearch

The pinned registry index links the Linux amd64 manifest to a build statement. Its subject digest matches that platform. Its commit matches the image's revision label. The recorded build request supplied empty `EXTRA_ARGS`. The [revision's Dockerfile](https://github.com/meilisearch/meilisearch/blob/0f6d9a31754406c36b9414e56edaa3fb189d0d0c/Dockerfile) passes that variable to Cargo. The [server feature list](https://github.com/meilisearch/meilisearch/blob/0f6d9a31754406c36b9414e56edaa3fb189d0d0c/crates/meilisearch/Cargo.toml) declares enterprise separately from its defaults.

These records support a default-feature build. They do not independently authenticate the builder, establish every feature selected through Cargo dependency unification, or prove that the binaries exclude all Enterprise Edition code. The [root license](https://github.com/meilisearch/meilisearch/blob/v1.60.1/LICENSE) identifies multiple terms. Confirm actual feature closure and the scope of the [Enterprise terms](https://github.com/meilisearch/meilisearch/blob/v1.60.1/LICENSE-EE) before redistributing a build.

## Reproduction

The default command validates the frozen receipt, current candidate policies and original trial identities offline. The optional recheck requires about 184 MB of anonymous HTTPS transfers and temporary space for the largest compressed layer. No image is run or imported into Docker.

```sh
python -I -B security/license_review/companions.py
python -B -m unittest discover -s tests -p test_companion_notices.py
python -I -B security/license_review/companions.py --recheck
```

Changed publisher content or mismatched provenance requires a new review. Production and redistribution approval remain open.
