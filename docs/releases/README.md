# Releases and versioning

The [guided installer](../local-install.md) is prepared as 1.0.0-rc.2 and remains unpublished. Older prereleases without attached assets were retired. Their notes remain here for historical reference. Stable milestones and releases with attached evidence were retained.

Current handoff: **[1.0.0-rc.1](v1.0.0-rc.1.md)**, a prerelease with [maintenance guidance](../maintenance-guide.md), [module/platform support boundaries](../release-support.md) and explicit stable blockers. Latest stable milestone: **[0.8.0](v0.8.0.md)**. A release-candidate label does not waive acceptance gates.

## Version policy

| Change | Version example | Release type |
| --- | --- | --- |
| Early bounded phase work | `0.5.0-alpha.1` | Prerelease |
| Integrated phase candidate | `0.5.0-rc.1` | Prerelease |
| Completed milestone | `0.5.0` | Stable release |
| Compatible fix or documentation update | `0.5.1` | Patch release |
| Backward-compatible feature set | `0.6.0` | Minor release |
| Incompatible public behavior after 1.0 | `2.0.0` | Major release |

Never reuse a version or move an existing tag. If a published release needs correction, prepare and publish the next version.

## Release checklist

1. Finish the phase's declared implementation, documentation and recovery evidence.
2. Update `CHANGELOG.md`, package/catalog versions, support matrix and release notes.
3. Review and stage only the intended files.
4. Run repository, phase-specific, publication, complete regression and whitespace checks.
5. Commit with a concise product-focused subject and push the exact commit.
6. Require the full GitHub Actions matrix to pass.
7. Create an annotated tag and matching GitHub release from that commit; mark alpha/RC versions as prereleases.
8. Start the next update from a clean synchronized branch.

## Published notes

- [0.1.0](v0.1.0.md) — repository foundation
- [0.2.0](v0.2.0.md) — configuration discovery
- [0.3.0](v0.3.0.md) — planning and host doctor
- [0.4.0](v0.4.0.md) — safe execution primitives
- [0.5.0-alpha.1](v0.5.0-alpha.1.md) — isolated Glance starter
- [0.5.0-alpha.2](v0.5.0-alpha.2.md) — isolated Uptime Kuma
- [0.5.0-rc.1](v0.5.0-rc.1.md) — integrated Phase 4 candidate
- [0.6.0-alpha.1](v0.6.0-alpha.1.md) — Paperless-ngx application-aware recovery candidate
- [0.6.0-alpha.2](v0.6.0-alpha.2.md) — Paperless-ngx encrypted recovery vault candidate
- [0.6.0-alpha.3](v0.6.0-alpha.3.md) — Paperless off-host clean-runner recovery candidate
- [0.6.0-alpha.4](v0.6.0-alpha.4.md) — AFFiNE application-aware recovery candidate
- [0.6.0-alpha.5](v0.6.0-alpha.5.md) — AFFiNE browser-rendered encrypted off-host recovery candidate
- [0.6.0-alpha.6](v0.6.0-alpha.6.md) — Nextcloud application-aware local recovery candidate
- [0.6.0-alpha.7](v0.6.0-alpha.7.md) — Nextcloud encrypted off-host clean-runner recovery candidate
- [0.6.0-alpha.8](v0.6.0-alpha.8.md) — Firefly III application-aware local recovery candidate
- [0.6.0-alpha.9](v0.6.0-alpha.9.md) — Firefly III encrypted off-host clean-runner recovery candidate
- [0.6.0-alpha.10](v0.6.0-alpha.10.md) — Vaultwarden browser-verified local recovery candidate
- [0.6.0-alpha.11](v0.6.0-alpha.11.md) — Vaultwarden encrypted off-host clean-runner recovery candidate
- [0.6.0-alpha.12](v0.6.0-alpha.12.md) — Karakeep application-aware local recovery candidate
- [0.6.0-alpha.13](v0.6.0-alpha.13.md) — Karakeep encrypted off-host recovery candidate
- [0.6.0-rc.1](v0.6.0-rc.1.md) — Phase 5 integrated encrypted-recovery candidate
- [0.6.0-rc.2](v0.6.0-rc.2.md) — owner-operated backup design candidate
- [0.6.0](v0.6.0.md) — completed Phase 5 encrypted recovery kit
- [0.7.0-alpha.1](v0.7.0-alpha.1.md) — Phase 6 media safety and acceleration foundation
- [0.7.0-alpha.2](v0.7.0-alpha.2.md) — Immich protected-original recovery candidate
- [0.7.0-alpha.3](v0.7.0-alpha.3.md) — Immich encrypted off-host recovery candidate
- [0.7.0-alpha.4](v0.7.0-alpha.4.md) — Jellyfin explicit deployment-selection candidate
- [0.7.0-alpha.5](v0.7.0-alpha.5.md) — Jellyfin application recovery and exact direct-play candidate
- [0.7.0-alpha.6](v0.7.0-alpha.6.md) — Jellyfin encrypted application and owner-managed media recovery candidate
- [0.7.0](v0.7.0.md) — completed Phase 6 media recovery and acceleration kit
- [0.8.0-alpha.1](v0.8.0-alpha.1.md) — Phase 7 reproducible code-server foundation
- [0.8.0-alpha.2](v0.8.0-alpha.2.md) — Matrix identity and application-aware recovery foundation
- [0.8.0-alpha.3](v0.8.0-alpha.3.md) — Non-owning existing-instance Coolify adapter
- [0.8.0-alpha.4](v0.8.0-alpha.4.md) — Encrypted code-server production migration
- [0.8.0-alpha.5](v0.8.0-alpha.5.md) — Matrix, Element and optional TURN integration
- [0.8.0-alpha.6](v0.8.0-alpha.6.md) — Explicit backup-gated Docker update manager
- [0.8.0-alpha.7](v0.8.0-alpha.7.md) — Coolify controller handoff and Windows compatibility validation
- [0.8.0-alpha.8](v0.8.0-alpha.8.md) — Cross-platform Coolify controller path correction
- [0.8.0-rc.1](v0.8.0-rc.1.md) — Integrated Phase 7 candidate and native lifecycle validation
- [0.8.0](v0.8.0.md) — Completed Phase 7 with actual Windows reboot recovery
- [0.9.0-alpha.1](v0.9.0-alpha.1.md) — Read-only remote-access discovery and exposure mapping
- [0.9.0-alpha.2](v0.9.0-alpha.2.md) — Public-access documentation and optional Cloudflare Tunnel handoff
- [0.9.0-alpha.3](v0.9.0-alpha.3.md) — Optional VPN, SMTP and OAuth configuration and bounded diagnostics
- [0.10.0-alpha.1](v0.10.0-alpha.1.md) — Tagged-source portability and bounded clean-machine recovery

- [0.10.0-alpha.2](v0.10.0-alpha.2.md) — Private Windows runtime bootstrap
- [0.10.0-alpha.3](v0.10.0-alpha.3.md) — Native Linux/macOS compatibility
- [0.10.0-rc.1](v0.10.0-rc.1.md) — Failure recovery and hardware support review
- [1.0.0-alpha.1](v1.0.0-alpha.1.md) — Production source release preparation

- [1.0.0-alpha.2](v1.0.0-alpha.2.md) - Security, privacy, dependency and documentation review
- [1.0.0-alpha.3](v1.0.0-alpha.3.md) - New-user application walkthrough and upgrade recovery validation
- [1.0.0-alpha.4](v1.0.0-alpha.4.md) - Four stateful image upgrades, fresh-default recovery and security findings
- [1.0.0-rc.1](v1.0.0-rc.1.md) - Maintenance, support and evidence-custody handoff; stable acceptance blocked
