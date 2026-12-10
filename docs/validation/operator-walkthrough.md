# Selected application installation and upgrade recovery evidence

Prepared 2026-12-10 for `1.0.0-alpha.3`. This record defines the required evidence; the attached exact-commit proofs and workflow results establish which executions passed.

The [walkthrough contract](../../modules/releases/walkthrough.json) binds the old toolkit source ZIP/commit, Glance 0.8.6 and 0.8.8 image digests, application scope and production refusal. Source packaging and extracted CLI execution retain their separate reproducibility checks. The source-only first-run rehearsal now also creates a private settings parent and refuses an existing parent, for eleven checks on each supported CLI platform.

The application rehearsal must execute all 20 named checks on the actual host: source/settings upgrade and return; extracted-source fresh module install; private files; rendered Home/Operations with OK/expected ERROR; module restart; verified export; different-root restore; bad confirmation, occupied port and tampered export refusal; quiesced upgrade backup; different actual image/binary version; rendered upgraded content; injected HTTP 503 refusal; no automatic downgrade; old-image recovery from the pre-upgrade backup into a new project/root; recovered restart persistence; unrelated-container baseline equality and owned-resource cleanup.

The browser uses the existing digest-pinned Playwright 1.64.0 runtime and lockfile. Its request routing permits only the disposable dashboard origin. Screenshots contain the public synthetic starter, never existing dashboards, accounts, documents or host statistics. Only screenshot hashes, reduced check results and public image identities appear in the proof.

Native Linux plans explicitly use the invoking UID/GID so owner-only bind-mounted configuration stays private and all capabilities remain dropped. Update recovery storage is owner-restricted, disjoint from backup sources and outside Git; existing broad permissions, source/recovery overlap and linked backup content are refused. A scoped audit inspects only the selected project.

The reference Windows execution uses an existing Windows Docker Desktop engine; it is not a clean Windows OS or another person's installation. Hosted Linux is one actual Linux amd64 Docker application execution. macOS/ARM64 application behavior, public clients, full-catalog installation, hardware recovery, physical power loss and database upgrade interruption remain unverified. The test's failed health probe must not be described as an application schema migration.

Required public evidence is an exact-source hosted workflow, the reference proof when available, three synthetic rendered screenshots per execution with matching hashes, and the reviewed source release. Publication also requires full regression/bootstrap, native compatibility, source first-run and current security-review jobs. A fresh source/dependency review is required when image pins change. Stable `1.0.0`, Phase 9 completion and independent human acceptance remain blocked by their wider requirements.

## Observed implementation rehearsal

The [first complete hosted run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48548688313), on `40b5ce363681f13efd2a5bf8c97dd89dd011e5eb`, passed all 20 checks on Linux amd64. Earlier runs exposed a textual CLI confirmation being parsed as JSON and a JSON-only report writer being used for a YAML-named configuration file; both were corrected before the complete run. Cross-platform tests also required canonical temporary paths on macOS, preserving the existing symlink refusal.

The final release's attached proof identifies its own exact source and execution host. An earlier successful run is not substituted for final-commit evidence. Windows reference execution remains a separate requirement before its proof can be published.

## Synthetic screenshot guide

- [Installation](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/releases/download/v1.0.0-alpha.3/operator-linux-installation.png): Home navigation, visible starter content, self-check OK and the intentionally unavailable fixture's ERROR.
- [Upgraded application](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/releases/download/v1.0.0-alpha.3/operator-linux-upgrade.png): the same synthetic content after the fixture changes from 0.8.6 to 0.8.8; the application version is visible in the footer.
- [Fresh-root recovery](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/releases/download/v1.0.0-alpha.3/operator-linux-recovery.png): the original content served by the restored 0.8.6 image. The reduced proof checks a new container/root, backup equality and restart persistence; the screenshot alone does not establish those properties.

These are release attachments rather than binaries committed to source. Verify their `SHA256SUMS` and matching screenshot hashes in the proof. The reference Windows screenshots use the `operator-windows-` prefix. No screenshot represents the owner's production dashboard or a database migration.
