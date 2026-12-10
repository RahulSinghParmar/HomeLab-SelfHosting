# Stateful security upgrade and recovery validation

Prepared 2026-12-11 for `1.0.0-alpha.4`. Required final-source evidence is the four-module [hosted workflow](../../.github/workflows/stateful-security-upgrades.yml), its reduced proofs and exact-source regression/security/first-run/native checks. Earlier diagnostic jobs do not substitute for the attached release evidence.

| Module | Historical application | Selected application | Actual content checked |
| --- | --- | --- | --- |
| Uptime Kuma | 2.5.5 full | 2.5.13-slim | Two HTTP monitors, selected status page and real down/up heartbeat history |
| Vaultwarden | 1.37.1 Debian | 1.37.5 Alpine | Rendered/decrypted secure note, unchanged item identity and byte-exact decrypted attachment in independent browser sessions |
| Firefly III | 6.6.6 | 6.7.15 | Actual synthetic transaction/account/category/tag data and exact receipt attachment |
| Paperless-ngx | 3.2.1 | 3.5.1 | Nonempty PDF, original checksum, searchable text, title and tag metadata |

The [immutable policy](../../modules/releases/security-upgrades.json) also binds MariaDB/Alpine and PostgreSQL/Valkey refreshes without changing database major versions. Each old baseline comes from the published `1.0.0-alpha.3` source ZIP with SHA256 `c3995fc51fbbb806c75d94a21dcd2dc622ce2a91036b30571e1a8375fa440269`. Historical manifests are never rewritten to claim a new image. A separate explicit handoff changes only reviewed image fields in a disposable test Compose project.

Each module must pass thirteen checks: old-version nonempty content; application-consistent pre-upgrade backup; actual different binary version; unchanged upgraded content; upgraded restart persistence; controlled candidate outage; fresh-root old-version content recovery; recovered restart persistence; current-default fresh installation; current-default consistent backup; independent current-default content recovery; recovered current-default restart persistence; and equality of unrelated container identities/images/start times/state before and after owned cleanup.

The current-default checks are additional real lifecycle executions using the promoted module's normal guards and backup format. They do not relabel an already migrated fixture as a new installation. The [proof verifier](../../homelab/security_upgrades.py) rejects missing checks, wrong source/image pairs, mismatched actual versions, unreviewed fields and production/compatibility overclaims.

## Corrections exposed by the tests

Kuma's Linux recovery originally copied owner-private host files into a root container with all capabilities dropped and then failed with `EACCES`. Recovery now builds an explicit root-owned archive for the container copy; host backup ownership, permissions and bytes remain unchanged. Its current controller recognizes only its exact current pin and the policy's exact historical image. A historical backup selects the old image, never the migrated data directory.

Vaultwarden's new Web Vault renamed the item menu from Options to More options. The browser validator accepts those exact labels and still requires real decryption, attachment download and two independent sessions. Its errors expose a fixed stage and error category rather than page contents. A recovered restart previously attempted to overwrite exclusively created browser evidence. The controller now preserves validated recovery state and refuses malformed recovery metadata.

The current Web Vault also adds first-time attachments from the item's Edit view. The fixture follows [that supported workflow](https://bitwarden.com/help/attachments/), verifies the intended decrypted note before entering its attachment editor, saves the item and verifies downloaded bytes after reload. Existing attachments and the historical UI retain their separate supported paths.

Firefly 6.7 protects the CLI export token as a system preference. Its guarded single synthetic account initializer uses the same internal API as upstream's [access-token correction command](https://github.com/firefly-iii/firefly-iii/blob/v6.7.15/app/Console/Commands/Correction/CreatesAccessTokens.php). Server preference policy and existing private accounts are not changed. Authentication failures report a bounded stage/class rather than token or exception-body contents.

An optional short fresh-install diagnostic supports Vaultwarden and Firefly through `--field module=vaultwarden --field install_probe=true` (or `module=firefly`). Its different proof kind and explicit refusal of upgrade/recovery acceptance prevent that faster check from replacing the complete thirteen-check gate.

The explicit test handoff compares effective Compose settings, including its literal-dollar escaping and equivalent bind/mount ordering. Normalizing order does not omit bind options, source/target paths, credentials, resource limits or security settings. Restart tests wait for a just-stopped TCP publication to clear without relaxing port exclusivity.

## Scope and remaining findings

These are disposable hosted Linux amd64 applications using synthetic data. No existing Windows container, private application record, public route, credential, resource limit or installation is modified. Windows/macOS application runtime upgrades, native clients, production-size datasets, external mail delivery and interrupted schema migration are not certified here. A controlled stop is not a simulated crash during migration. New-version writes after cutover are not recovered by a pre-upgrade backup.

The [same-database comparison](security-candidates.md) retains all advisories and scan failures/retries. The selected official images reduce findings but still contain high/critical occurrences. AFFiNE, FlareSolverr and the Immich database have unchanged flagged candidates; many other newer image candidates still lack their own compatibility/recovery rehearsal. Source locks, installed custom toolchains, legal review, other architectures and wider Phase 8/9/10 acceptance remain separate blockers. This milestone does not grant stable production approval.
