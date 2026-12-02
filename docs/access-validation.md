# Authentication, WebSocket and external-client validation

This workflow closes the declared remote-access validation scope. It combines credential-free application boundary checks, real TLS/WebSocket exchanges, an independently located GitHub-hosted runner and separately attributed owner client results. It changes no application, route or provider account and reads no application credentials.

Passing selected checks is not certification of every endpoint, every application or every native client. The [reference record](validation/access-validation.md) names the tested scope and remaining optional gaps. Local Docker publication and ingress review remain part of the release security review; these probes are not a router/firewall penetration test.

## Private selection and planning

Copy the [settings example](../modules/remote-access/validation.settings.example.json) to an existing protected directory outside Git. Select canonical HTTPS roots, exact loopback origins and the installed application's anonymous boundary. No password, token, header or arbitrary request body field is supported.

```powershell
python -m homelab access-validation validate --settings D:\HomelabPrivate\access-settings.json
python -m homelab access-validation plan --settings D:\HomelabPrivate\access-settings.json --output D:\HomelabPrivate\access-plan.json
```

Use suitable absolute paths on Linux/macOS. Existing private-output permissions, link/Git and no-overwrite guards apply. Plans are deterministic and fingerprinted; recreate them after changing selection. Private settings contain actual topology and must not become repository files or artifacts.

| Boundary mode | Required observation | What it does not establish |
| --- | --- | --- |
| `status-denial` | Selected protected API returns 401 | Coverage of other API paths or application roles |
| `login-redirect` | Redirect to the exact login path on the same HTTPS origin | A successful authenticated session |
| `null-identity` | Fixed read-only AFFiNE `currentUser` query returns null, without errors | Workspace permissions or arbitrary GraphQL authorization |
| `empty-filter` | PocketBase collection returns zero items and zero total count | Authorization of every collection or a guessed record ID |

Root responses use HTML negotiation; API checks request JSON. A proxy/WAF 403, an application 404 and a successful HTML login page do not silently pass an API denial check. Filtered empty 200 responses are evaluated explicitly rather than being called unauthorized data access. No redirects are followed and no browser cookies are reused.

Public connections resolve DNS, reject non-global destinations and connect to the reviewed resolved address while preserving hostname/certificate validation. Verified TLS has a TLS 1.2 minimum. Requests use no environment proxy, credentials, certificate bypass or arbitrary query parameters. Body reads are bounded; bodies, headers and session IDs do not enter reports. DNS lookup duration follows the host resolver; socket operations have explicit timeouts.

## Local and server-network observations

Choose a fresh UUID as the trial correlation identifier and the exact reviewed source commit. It correlates evidence; it is not proof that a human completed a challenge.

```powershell
python -m homelab access-validation probe --plan D:\HomelabPrivate\access-plan.json --challenge TRIAL_UUID --source-sha EXACT_COMMIT --output D:\HomelabPrivate\server-probe.json
```

The command checks selected loopback roots using the application's Host header and public HTTPS paths. Its vantage is always `server-network`; it cannot promote itself to independent-client evidence. A response alone does not prove complete local application behavior. Keep a working local administration path independently of the tunnel.

Selected Socket.IO checks use actual [WebSocket protocol](https://datatracker.ietf.org/doc/html/rfc6455) upgrades, validate the server's accept value, receive an [Engine.IO greeting](https://socket.io/docs/v4/engine-io-protocol/), send a masked random ping, verify its matching pong and reconnect with a fresh session. The bounded probe supports complete uncompressed frames and refuses unsupported negotiation, fragmentation, malformed frames and oversized payloads. It is a diagnostic, not a general Socket.IO application client.

These exchanges send no application namespace, room subscription, document event or authentication token. They establish transport through the selected public path. Authenticated editor/terminal, workspace synchronization, notification and application-specific realtime tests remain client exercises. In particular, opening a public Socket.IO transport does not prove an authentication bypass.

## Independent external automation

The optional [external workflow](../.github/workflows/remote-access-acceptance.yml) is manual-dispatch only and uses a GitHub-hosted Ubuntu runner with read-only repository permissions. Configure the fixed repository secret `HOMELAB_REMOTE_ACCESS_SETTINGS` with the private settings JSON. It contains selected public URLs and loopback metadata, not application credentials. Do not overwrite an existing secret without reviewing its owner. The workflow does not create the secret or enroll a provider.

```powershell
# Supply JSON through stdin; do not paste it into a public command, issue or log.
Get-Content -Raw D:\HomelabPrivate\access-settings.json | gh secret set HOMELAB_REMOTE_ACCESS_SETTINGS
gh workflow run remote-access-acceptance.yml --ref REVIEWED_REF -f expected_sha=EXACT_COMMIT -f challenge=TRIAL_UUID
```

The expected SHA must equal the dispatched ref's actual SHA. Runner provenance checks use the [GitHub environment](https://docs.github.com/en/actions/reference/workflows-and-actions/variables), including `RUNNER_ENVIRONMENT`; a self-hosted or local environment is not accepted. Only the selected public paths are probed. Loopback checks are omitted on the external runner.

Logs expose counts, booleans and a plan fingerprint. The seven-day artifact contains only role IDs, statuses, booleans, timestamps and source/run identifiers. No private settings, hostnames, response bodies, cookies, credentials or Engine.IO session IDs are uploaded. Review the workflow source before dispatching it with private settings. Withdraw a test-only secret after the trial, preserving any pre-existing owner configuration.

## Actual client evidence

Use a phone on mobile data or another independent network. Keep the owner record outside Git. Record UTC time, device, browser/app version, the same plan/trial IDs and explicit results for each selected `client_checks` field. If a version was not supplied, use `not-recorded`; the result will retain that gap and does not certify that platform/version.

Start from the [non-passing owner record example](../modules/remote-access/owner.evidence.example.json), replace its plan/trial/time/device fields and make its application/check keys match the private plan exactly. Set a check to true only for an actual completed observation; the old date and false defaults deliberately cannot pass assessment.

- Check actual login and selected protected workflows using a non-sensitive fixture.
- Test selected logout/reload denial and recovery access without changing passwords or logging out other devices.
- Exercise uploads/downloads, search/preview, real editor/terminal or cross-client sync as selected.
- Briefly disconnect only the client and verify reconnect where selected. Do not stop production services to simulate this.
- Native media/mobile/WebDAV clients require their own recorded exercises; browser success is not native-client proof.

Owner observations are `owner-reported`, never relabeled as automated login, byte-exact transfer proof or packet capture. The repository does not store real owner evidence or generate a passing owner record automatically. At least one authenticated client exercise and one logout/denial exercise are required across the selection. Optional SMTP/OAuth/VPN activation is a separate decision.

## Final assessment and release gate

```powershell
python -m homelab access-validation assess --plan D:\HomelabPrivate\access-plan.json --local-report D:\HomelabPrivate\server-probe.json --owner-evidence D:\HomelabPrivate\owner-client.json --external-run RUN_ID --source-sha EXACT_COMMIT --output D:\HomelabPrivate\acceptance.json
```

Assessment fetches the selected completed workflow through the authenticated GitHub CLI. It verifies repository, workflow identity, event, source SHA, run identity, the artifact archive digest and exact report contents. It never extracts arbitrary archive paths. Locally modified external evidence is not accepted in place of a fresh fetch. Retain the private inputs and reduced result if future offline review is needed; offline copies alone are not a new online verification.

All selected application and socket rows must be present. Local/public response gates, required socket exchanges, independent workflow evidence and each selected owner check must pass. Scope/source/trial mismatch, unknown values, stale/future evidence, failed checks, failed runs or modified artifact contents block acceptance. Evidence is valid for a bounded 72-hour trial, not continuous availability. A failure returns exit code `2` or a validation error without declaring the phase passed.

Before a release, additionally review applied ingress, diagnostic/backend host-port publication and before/after container lifecycle metadata. Keep unavailable or unselected integrations explicitly outside acceptance. Require the exact final commit's full CI matrix. Phase completion describes this toolkit and its declared reference scope; it does not repair unselected production routes or certify the complete catalog.
