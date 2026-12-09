# Troubleshooting

| Symptom | First check | Safe next step |
| --- | --- | --- |
| Python missing or too old | `python --version` | Use the reviewed Windows private runtime or install an appropriate interpreter yourself; launchers do not install one |
| A PowerShell launcher is blocked | Current script policy and available Python | Use the isolated Python entry point; do not relax system policy globally |
| Output already exists | Exact requested filename and previous report | Keep the existing bytes and choose a new filename |
| Port is occupied | Doctor and the selected application's current bindings | Select a genuinely unused port; do not stop an unfamiliar application |
| Drive/path is missing | Settings, actual drive identity and mount | Restore the intended storage and verify identity; do not create an empty replacement over missing authoritative data |
| Docker unavailable or wrong context | Docker Desktop/Engine readiness and selected local context | Restore the intended local engine; remote context overrides are blocked |
| Private ACL adapter unavailable | Read the bounded error and host load | The Windows helper has a 60-second deadline and no automatic elevation/retry. Preserve partial state and inspect it before selecting a fresh path |
| Ownership, image or permission drift | The module's private journal, plan and exact image reference | Preserve state and review the cause; do not edit labels/ACLs merely to pass a check |
| Interrupted restore refused | The restoring journal and original backup | Quarantine the partial target and restore into a separately reviewed fresh root |
| Upgrade failed | Pre-change consistent backup and migration boundary | Follow the application's rollback procedure; older binaries may not read an upgraded database |
| Public page loads but socket/upload fails | Local workflow, origin and actual client transport | Follow the remote-access guide; do not disable TLS or remove authentication to make a probe pass |
| Release assessment returns 2 | `release-readiness.json` blocker list | Complete the specified evidence review; successful packaging does not authorize stable publication |
| Checksum differs | Version, source and exact filename | Preserve the changed bytes; obtain the intended trusted release instead of bypassing the check |

When requesting help, provide the toolkit version, OS/CPU architecture, application image digest, minimal redacted error, action and whether it was a new isolated installation or existing production service. Never post passwords, recovery keys, private settings, full environment dumps, database files or raw support bundles. See [the security policy](../SECURITY.md).
