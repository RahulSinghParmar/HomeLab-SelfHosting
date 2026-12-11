# Release-candidate handoff evidence

Contract: `release-handoff-v1`. This validates publication scope and evidence custody. It does not certify stable production operation.

The [support record](../release-support.json) covers all 21 catalog modules, five platforms, experimental delivery boundaries and guide/evidence links. The [maintenance guide](../maintenance-guide.md) supplies owner selection, health, updates, recovery, retention, incident handling and resource/access procedures. The [human matrix](../release-support.md) states application/platform limitations and remaining stable gates.

## Historical application results

The immutable `v1.0.0-alpha.4` source was `c8260be3b540e925820efaf3ba56303dbdd7d722`. Its source ZIP SHA256 is `97c6e287d60b464195c67f8a7c45fa8a62f114a3bbcb8b4008529aea24fb90a4`. The support record separately locks the published release evidence, readiness, security review and four stateful proofs. Those original reports retain their original controller identity.

`tools/release_handoff_trial.py` reads only those eight public assets. It checks every asset hash, ZIP inventory/member hash, original controller and actual 13-check proof for each selected stateful application. It compares the candidate's complete `homelab/`, `modules/` and `tools/` runtime input sets with the frozen source. Only the exact `__version__` assignment is normalized. The original RC1 proof excluded nine release-validation tools. The post-RC1 [acceptance reconciliation](../production-acceptance.md) adds its read-only verifier as a tenth explicit release-tool exclusion; it changes no application implementation, image pin or application trial. Both the support record and verifier enforce the exact reviewed exclusion set. Changed/added/deleted application inputs refuse reuse. Old code is never executed and Docker is never contacted.

The resulting `release-handoff.json` identifies both controllers, runtime input count/hash, 52 historical application checks, dated image observations and unchanged stable blockers. It explicitly states `application_tests_reexecuted: false`. It is not a fresh image scan, fresh app migration, native hardware test or a replacement for alpha.4's evidence. Tests cover pin/runtime drift, deleted inputs, altered archives, missing/duplicate modules, platform overclaims, exclusion expansion and stable-approval refusal.

## New candidate validation

The candidate requires its own exact-source cross-platform regression/Windows-bootstrap matrix, three-platform identical source-ZIP first-run and `release-handoff.yml` verification. The `source-only` security workflow mode runs maintained full-history, current source, release-kit and source dependency scans; it supplies no image/TLS review and cannot satisfy full-security acceptance. Its raw scanner reports remain private. The existing full-security verifier continues to require all seven source/image reports plus Portainer TLS from one exact source; historical and current reports are never mixed into it.

Release assembly checks those current CI conclusions and reduced source evidence, includes checksum-bound historical originals with their original names/source, and builds an explicit evidence index. Fresh source results are separate from dated image observations. Publication requires a clean exact checkout, immutable annotated tag, artifact checksums and download-after-upload byte verification. No new application/database upgrade is implied by this documentation candidate.

Both `stable_publication_allowed` and `phase10_complete` remain false. A green job means this limited handoff was verified, not that the pending hardware, dependency/license, access-policy or independent-user gates were passed. The base prerequisite report does not automatically ingest scanner evidence; its labels remain separately explained rather than silently waived.
