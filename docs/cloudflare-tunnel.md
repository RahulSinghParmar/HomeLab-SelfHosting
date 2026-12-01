# Optional Cloudflare Tunnel integration

This module prepares a reviewed route handoff and, optionally, a new Compose connector. Both settings examples are disabled by default. Commands validate, plan, render private files, check native origins or compare selected rules; they never call a provider write API or enroll a connector.

The existing Windows host keeps its native Cloudflared service. The Compose path is for a separately configured remotely managed tunnel and selected application networks. It does not migrate that service or start an extra production replica.

## Prerequisites and modes

Cloudflare's [setup guide](https://developers.cloudflare.com/tunnel/get-started/) covers the owner account, domain, connector and published-application route. A remotely managed tunnel stores ingress configuration on Cloudflare. A tunnel token starts a connector; account API credentials control separate management operations. This release needs no account API token.

| Mode | Origin addresses | Provided workflow |
| --- | --- | --- |
| `existing-native` | HTTP(S) loopback roots | Private route plan, origin-response checks and selected applied-config comparison |
| `new-compose` | Service aliases on reviewed existing Docker networks | Profile-gated pinned connector definition; authenticated enrollment remains owner-operated |

Native mode supports an already managed service. Fresh native service registration follows upstream/dashboard guidance; it is not implemented here. Container rendering selects Linux amd64/arm64 images. ARM64 manifest presence does not certify its runtime, and the Windows offline trial does not certify Linux/macOS production networking.

## Prepare private settings

Create a protected private directory outside Git. Save an edited copy of the [native example](../modules/cloudflare-tunnel/native.settings.example.json) or [Compose example](../modules/cloudflare-tunnel/compose.settings.example.json) there. Keep actual domains and credentials out of the public examples.

Set `enabled` to `true` in the private copy only when preparing this integration. Select hostname, origin, audience and authentication for every route. Native mode has no token-file reference: the existing service retains credential/lifecycle ownership. Compose mode contains an absolute file reference, never the token value.

```powershell
python -m homelab cloudflare-tunnel validate --settings D:\HomelabPrivate\tunnel-settings.json
python -m homelab cloudflare-tunnel plan --settings D:\HomelabPrivate\tunnel-settings.json --output D:\HomelabPrivate\tunnel-plan.json
```

Use appropriate absolute Linux/macOS paths on those hosts. Private output requires an existing protected parent and new `.json` filename. The existing no-overwrite/Git/link guards apply. stdout exposes counts, mode and the plan fingerprint rather than hostnames, network names or secret-file paths.

The schema rejects unknown/inline-secret fields, non-HTTP origins, wildcard hostnames, duplicate routes and hostname-wide rules that shadow later specific paths. Public administration requires acknowledgement and application authentication. Anonymous status content requires an explicit path expression. These are declared policies, not enforcement or proof that a regex excludes management paths.

HTTPS origin certificate verification remains enabled. `origin_server_name` supplies a certificate hostname when needed; `http_host_header` separately controls virtual-host routing. Both values survive rendering and drift comparison.

## Existing native connector

Check selected loopback roots before editing the dashboard:

```powershell
python -m homelab cloudflare-tunnel check-origins --plan D:\HomelabPrivate\tunnel-plan.json --output D:\HomelabPrivate\origin-check.json
python -m homelab cloudflare-tunnel render-ingress --plan D:\HomelabPrivate\tunnel-plan.json --output D:\HomelabPrivate\ingress-review.json
```

Checks use no credentials and follow no redirects. HTTP 2xx/3xx/401/403 can satisfy this limited response gate; authentication/workflows remain unverified. Missing/5xx origins and skipped regex routes fail it. A TLS server-name override different from the origin address also requires an actual connector TLS test; the host check does not bypass certificates or guess SNI behavior. Compose mode refuses host-side origin checks because service-alias reachability needs a connector-network test.

Rendered JSON is a selected ingress **review fragment**, including a final 404 fallback. For an existing shared tunnel, change only the selected published-application rows in the dashboard, preserving unrelated rules and order. The provider configuration PUT API replaces the configuration; sending a selected fragment over the full existing configuration could remove other services. This module has no PUT/apply command.

For a new dedicated tunnel, use the fragment to inform the complete initial dashboard configuration. Configure actual application/Access policy separately. Then compare selected rules with the fresh local connector:

```powershell
python -m homelab cloudflare-tunnel verify --plan D:\HomelabPrivate\tunnel-plan.json --metrics-port 20241 --output D:\HomelabPrivate\route-verification.json
```

The verifier requires selected hostname/path identities, origins, Host/TLS names, certificate-verification flags and relative order to match, plus a final 404 fallback and ready connector. It reads `/config` and `/ready` on connector loopback and leaves unrelated routes alone. It does not establish active DNS, authorization, WebSockets or correct matching of every request against earlier wildcard/regex rules. Complete actual-path and [external-client acceptance](public-access.md#external-acceptance) separately.

## Dashboard and DNS workflow

1. Open the owner account's Networking > Tunnels and select the correct tunnel. Use a dedicated test tunnel for trials.
2. Review each selected Published application hostname/path/service URL. Record previous values and preserve unrelated routes on a shared tunnel.
3. Keep origin TLS verification enabled. Set an Origin Server Name or Host override only where required.
4. Confirm DNS, proxy and certificate settings. The [DNS guide](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/routing-to-tunnel/dns/) explains tunnel CNAMEs and why DNS/connector state are independent.
5. Configure intended application authentication and compatible Access policies. Review the [application matrix](public-access.md#application-configuration-matrix).
6. Verify the selected configuration and run independent-network client tests. Failed required checks keep public access unaccepted.

The HTTP tunnel itself needs outbound connector connectivity rather than new router inbound forwarding. Check Cloudflare's current egress requirements, including TCP/UDP 7844 as applicable. This does not configure TURN or other direct non-HTTP services.

## Optional new Compose connector

Use a dedicated tunnel whose routes target service aliases reachable on the selected application networks, such as `http://notes:3010`. Compose mode refuses loopback, arbitrary IP origins and `host.docker.internal`; it cannot silently translate a native-host route map into working container networking. Native-host services use the native connector workflow.

The owner stores the exact token as plain text, without JSON/quotes or an installation command, in the private file referenced by `token_file`. The module never reads that file. Cloudflare supports [`--token-file`](https://developers.cloudflare.com/tunnel/reference/run-parameters/#token-file) in suitable releases. Protect it and keep it out of Git, `.env`, command arguments, screenshots and public diagnostics.

The container runs as UID/GID 65532. On Linux, file-backed Compose secrets retain relevant host access semantics: ensure that UID can read the mount without broad read permissions. Rootless/user namespaces need their own mapped-UID checks. Verify Docker Desktop mount/permission behavior before enrollment; the synthetic file trial does not prove real credential-file access.

```powershell
python -m homelab cloudflare-tunnel render-compose --plan D:\HomelabPrivate\tunnel-plan.json --output D:\HomelabPrivate\tunnel-compose.json
docker compose -f D:\HomelabPrivate\tunnel-compose.json --profile public-access config --quiet
```

Before activation, confirm the project name is unused, external application networks and aliases exist, the chosen architecture matches the Docker engine, and the token belongs to the intended dedicated tunnel. Emulation is not runtime certification. Rendering does not adopt a project or reserve resources. Starting a connector with a production token can send production traffic to this machine.

Only after the owner completes that review and chooses to enroll the new connector:

```powershell
docker compose -f D:\HomelabPrivate\tunnel-compose.json --profile public-access pull
docker compose -f D:\HomelabPrivate\tunnel-compose.json --profile public-access up -d
docker compose -f D:\HomelabPrivate\tunnel-compose.json --profile public-access ps
```

The [image is digest-pinned](../modules/cloudflare-tunnel/image-lock.json). Metrics bind to connector loopback; there are no published host ports, host networking or Docker socket. Only named origin networks and an outbound bridge are attached. The 256-MiB/0.5-CPU ceilings are initial template limits, not benchmarks. Readiness does not establish origin/application health.

The distroless image needs no shell/curl for its readiness check:

```powershell
docker compose -f D:\HomelabPrivate\tunnel-compose.json --profile public-access exec cloudflared cloudflared tunnel --metrics 127.0.0.1:20241 ready
```

The ingress review file is not mounted into this remotely managed connector; effective routes come from the account. Avoid debug logs when collecting diagnostics because request headers may contain credentials.

## Operations and recovery

Use the same explicit file/profile for `ps`, `stop cloudflared`, `start cloudflared` and `restart cloudflared`. Other applications keep their own lifecycle. Stopping the connector does not delete DNS records or application data.

Prepare and test a new image lock before updates; container auto-update is disabled. For token rotation, update the private file and perform a controlled selected-connector restart. One connector can briefly disconnect. Follow the [token/rotation guide](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/remote-tunnel-permissions/) for replica and incident procedures.

Retain private route settings and provider history with encrypted recovery material. Use a dedicated test tunnel for restore drills, keeping production token custody separate. Existing native registration, migration of inline token arguments, shared-tunnel edits and account recovery remain explicit owner operations.

The [validation record](validation/cloudflare-tunnel.md) distinguishes what passed from remaining enrollment/client gates. Phase 8 remains open.
