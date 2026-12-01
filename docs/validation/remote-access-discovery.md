# Phase 8 remote-access discovery record

Observed 2026-12-01 on the Windows Docker Desktop reference host. Detailed route identities, tailnet hostname and runtime topology are retained only in the protected private discovery directory outside Git.

## Result

Discovery completed. Remote-access production acceptance remains open.

- The native Cloudflared service was automatic/running. Its loopback readiness endpoint returned 200; the separately observed metrics showed four edge connections.
- Applied configuration version 37 contained 24 ordered entries: 23 forwarding routes over 22 distinct hostnames and a final `http_status:404` fallback.
- Anonymous HTTPS root checks returned HTTP responses below 400 for 21 hostnames. One stale office route returned 503. The separate regex-based Glances route was excluded from root-only checks and failed a subsequent explicit path check.
- Nineteen running containers had at least one port bound on every host interface. This is a binding observation; router forwarding, firewall reachability and Internet exposure were not inferred.
- No PostgreSQL/MariaDB/Redis/Meilisearch/Chrome-debug host publication was observed in the current Docker port snapshot.
- All three Windows firewall profiles were enabled. Detailed rules and router/NAT configuration were not exported.
- Tailscale was running and online, with Serve on HTTPS port 443 forwarding to the loopback port-80 proxy. Funnel was disabled. Tailnet ACLs and access from a second device were not verified.
- The before/after container metadata snapshots matched, including state, start time, port bindings and restart count. No service lifecycle or configuration change was performed.

## Sanitized origin map

Hostnames below are deliberately replaced by application roles. Ports describe this dated reference installation, not mandatory installer defaults.

| Route role | Observed origin | Owner | Anonymous observation / follow-up |
| --- | --- | --- | --- |
| Glance dashboard | HTTP loopback 8081 | Docker / Glance | Root 200; decide dashboard audience |
| Glances path under dashboard | HTTP loopback 61208 | Windows scheduled task | No listener; explicit public path 503 |
| Immich | HTTP loopback 22830 | Docker / Immich | Root 200; native-client/upload tests pending |
| Nextcloud | HTTP loopback 8080 | Docker / Nextcloud | Login redirect; WebDAV/client tests pending |
| Stirling-PDF | HTTP loopback 9000 | Docker / Stirling-PDF | Root 200; authentication/workflow policy needs review |
| Jellyfin | HTTP loopback 8096 | Native Windows service | Web redirect; external playback pending |
| Firefly III | HTTP loopback 8085 | Docker / Firefly III | Login redirect; finance access policy needs review |
| code-server | HTTP loopback 8443 | Docker / code-server | Login redirect; remote editor/socket tests pending |
| Vaultwarden | HTTP loopback 9445 | Docker / Vaultwarden | Root 200; selected unauthenticated profile API returned 401 |
| Legacy office integration | HTTP loopback 8082 | No current listener/container match | Local connection failed and public 503; retire or restore after owner decision |
| Uptime Kuma | HTTP loopback 3001 | Docker / Uptime Kuma | Root and selected `/status/default` page 200; distinguish status and management access |
| Portainer | HTTP loopback 9090 | Docker / Portainer | Root 200; selected unauthenticated endpoints API returned 401 |
| Beszel | HTTP loopback 8090 | Docker / Beszel | Root 200; monitoring administration policy needs review |
| Element | HTTP loopback 8089 | Docker / Element | Root 200; cross-network session/call tests pending |
| Matrix | HTTP loopback 8008 | Docker / Synapse | Root redirect; identity/federation and client paths remain separate tests |
| Coolify control plane | HTTP loopback 80 | Coolify-managed Traefik | Login redirect; selected unauthenticated servers API returned 401; dashboard/socket/terminal share the proxy front door |
| Karakeep | HTTP loopback 3030 | Docker / Karakeep | Application redirect; authenticated workflows pending |
| Media requests | HTTP loopback 5455 | Docker / Seerr | Application redirect; confirms the current port rather than historical mappings |
| Paperless-ngx | HTTP loopback 8010 | Docker / Paperless | Login redirect; upload/client tests pending |
| AFFiNE | HTTP loopback 3010 | Docker / AFFiNE | Root 200; sync/socket/upload tests pending |
| Three personal-project hostname rules | HTTP loopback 80 | Controller-owned workloads / external DNS owner | Local proxy responds; one public alias redirects to another hostname. DNS ownership/active forwarding was not inferred and these applications were not adopted |

All observed HTTP application origins were loopback targets in the tunnel configuration. The port number alone does not imply HTTPS: code-server's 8443 and Vaultwarden's 9445 origins use HTTP here. Public probes used HTTPS with certificate verification. Origin TLS-bypass flags were false, but those flags do not encrypt an HTTP origin connection.

The existing proxy configuration has separate dashboard, realtime and terminal routes. Reading those declarations does not prove that either realtime or terminal WebSocket works, or that all upstream targets remain correct after controller updates.

## Concrete gaps

1. **Glances is currently unavailable.** Its enabled scheduled task is `Ready`, its last result is `3221225786` (`0xC000013A`), and no TCP listener exists on its configured origin port. The public Glances status path returned 503. This is a regression relative to the dated Phase 7 proof. The task was not restarted during discovery; the exit value alone does not establish why the process ended.
2. **The legacy office route has no origin.** The applied ingress target is not the Nextcloud origin, despite an older dashboard check using Nextcloud's port. Updating a widget alone would not repair this route.
3. **Administration routes are publicly routable.** Portainer, Coolify, Beszel and Kuma management need an explicit audience policy. Three sampled unauthenticated APIs denied access with 401; this does not establish complete authentication coverage. Account-side Access policy was not exported, and no absence of Access protection is asserted from a homepage response.
4. **Tailnet routing needs a virtual-host test.** Serve currently forwards to the shared proxy. Second-device access and matching of the tailnet hostname to the intended application remain unverified.
5. **HTTP success is a limited observation.** Independent network tests, WebSockets, uploads, native clients, callback/trusted-proxy settings and selected protocol tests remain required. TURN's earlier relay/DDNS gates remain separate.

## Validation and release boundary

Focused tests cover private-data reduction, fixed loopback config reads, request bounds, no redirects/proxy forwarding, virtual-host preservation, TCP/binding correlation, Tailscale reduction and identity-free CLI output. Live discovery passed without modifying service state. The public repository contains neither raw connector JSON nor private topology exports.

This record supports the Phase 8 discovery milestone only. It does not close Phase 8, approve the current exposure policy, repair either unavailable route, activate a VPN or alter Cloudflare/Tailscale settings.
