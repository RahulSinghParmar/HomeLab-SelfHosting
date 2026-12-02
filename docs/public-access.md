# Optional public access

Local deployment and public exposure are separate milestones. Start with loopback URLs; enable trusted-LAN access deliberately; add public routes only after application health and authentication work.

Phase 8 now provides [read-only exposure discovery](remote-access-discovery.md), with a [dated reference-host map and remaining gaps](validation/remote-access-discovery.md). It reads applied connector routes and local bindings; it does not create public access or certify remote-client behavior.

The [optional Cloudflare Tunnel module](cloudflare-tunnel.md) now adds strict disabled-by-default route settings, private plans, an optional secret-file Compose renderer and read-only selected-rule verification. Its [validation record](validation/cloudflare-tunnel.md) distinguishes offline connector compatibility from authenticated deployment. The existing native Windows tunnel retains its current owner and credentials.

## Choose the audience

| Audience | Suggested access | Evidence needed |
| --- | --- | --- |
| Household application users | HTTPS hostname and application authentication | Real login, uploads, client sync and sockets from another network |
| Public status | Deliberately selected anonymous status content | Intended page works; management paths remain protected |
| Infrastructure administrators | Private access preferred; public administration requires explicit review | Authenticated/anonymous boundaries, session expiry and recovery access |
| Backend and connector diagnostics | Internal or loopback-only | No public ingress or unintended host-port publication |

The tunnel settings record an intended authentication policy. They do not create Cloudflare Access rules, change application authentication or establish that a path expression safely excludes administration. Those checks remain explicit acceptance steps.

## Cloudflare Tunnel workflow

1. The owner supplies their own domain and Cloudflare account.
2. Create or select a tunnel through supported tools or the dashboard.
3. Store its credential privately; never embed it in Compose examples or Git.
4. Route a chosen hostname to the verified local application's HTTP endpoint or its configured reverse proxy.
5. Set the application's canonical URL, trusted proxy/origin configuration, and callback URLs.
6. Test login, uploads, WebSockets, redirects, logout, and native clients from outside the LAN.

Inside a container, `localhost` is that container—not the Windows host. Use a deliberately shared network/service name or the documented host endpoint, and validate reachability from the actual tunnel process.

Do not infer a route solely from a port number. For Coolify, dashboard, real-time, and terminal routes need the configured proxy path verified end-to-end; an HTTP 200 on the dashboard does not prove WebSocket functionality.

Choose readable per-app hostnames such as `notes.example.com`. Nested wildcard names require explicit DNS and certificate planning; a wildcard certificate for `*.example.com` does not cover `app.deploy.example.com`.

## Authentication and compatibility

Public application routes require application authentication and a reviewed exposure policy. Administration interfaces should remain private or receive additional access controls. Optional identity gateways must be tested against native clients, WebDAV, APIs, webhooks, and federation; an interactive browser-login wall is not compatible with every client.

Matrix TURN/media calls and other non-HTTP protocols need their own networking plan. Do not assume an HTTP tunnel publishes arbitrary UDP services. Tailscale is an optional private-access path, not mandatory infrastructure.

SMTP, GitHub OAuth, DNS modifications, port forwarding, and identity-provider setup require the owner's external account configuration. The installer must explain these steps and verify them without silently opening ports or publishing services.

The linked official guidance was reviewed for this milestone. Check current provider limits and requirements again before deployment. No public route is created by this release.

## Application configuration matrix

| Application | Configuration to review | Required client exercise |
| --- | --- | --- |
| AFFiNE | Canonical external URL, allowed origins and socket path | Workspace reload, second-device sync and attachment |
| Paperless-ngx | Public URL, allowed hosts/CSRF origins and proxy trust | Login, upload, search, preview and selected client/API |
| Nextcloud | Public hostname, narrow proxy trust, HTTPS detection and generated URLs | WebDAV/mobile sync, large files and discovery redirects |
| Immich | Dedicated hostname root, proxy headers, upload capacity and sockets | Mobile connection, original upload/download and live events |
| Vaultwarden | Canonical HTTPS domain, notifications and separate admin policy | Vault sync, attachment and notifications |
| code-server | External hostname, cookies and editor/terminal sockets | Editor reload, compile and second-device resume |
| Coolify | Existing proxy front door plus version-correct realtime/terminal routes | Dashboard, authenticated realtime events and terminal WebSocket |
| Matrix / Element | Immutable identity, discovery and separate client hostname | Login, encrypted chat/media and independently gated calls |
| Jellyfin | Base URL/proxy trust and streaming requirements | Actual remote-client playback and reconnect |
| Kuma / Beszel / Portainer | Public status versus management audience | Anonymous denials, authenticated operation and session expiry |

The module does not change these application settings. Nextcloud requires explicit [trusted proxy and overwrite settings](https://docs.nextcloud.com/server/latest/admin_manual/configuration_server/reverse_proxy_configuration.html). Immich requires a hostname root, suitable headers and sufficient upload capacity; see its [reverse-proxy guide](https://docs.immich.app/administration/reverse-proxy/). Follow the installed application's own versioned documentation before editing.

For the reference Coolify deployment, the public hostname routes to its existing proxy on HTTP port 80. Ports 6001/6002 are component endpoints, not interchangeable dashboard origins. Preserve the controller-owned configuration and prove realtime/terminal behavior separately.

The origin scheme determines HTTP versus HTTPS; a port such as 8443 is not proof of TLS. Keep HTTPS origin certificate verification enabled, supplying an appropriate Origin Server Name when necessary. Cloudflare's [origin setup guide](https://developers.cloudflare.com/tunnel/get-started/#publish-an-application) covers this distinction.

## External acceptance

The [access-validation workflow](access-validation.md) now implements selected anonymous-boundary checks, verified WebSocket ping/reconnect exchanges and a manual independent-runner workflow. Its [reference record](validation/access-validation.md) keeps server-network success and owner mobile observations separate from a hosted source currently receiving HTTP 403. A source denial must not be reclassified as successful application access or bypassed to make a test green.

Use a phone on mobile data or another remote network. Record release, client version, time and results privately; use non-sensitive test content.

1. Verify DNS, the HTTPS certificate, the intended page and redirects.
2. Check an anonymous protected request, real login, logout/session expiry and the chosen public status path.
3. Upload/download a fixture and verify its bytes. Review current [provider upload limits](https://developers.cloudflare.com/network/maximum-upload-size/) together with application/proxy limits.
4. Exercise real WebSockets and reconnect after a brief network interruption. Cloudflare supports [WebSockets](https://developers.cloudflare.com/network/websockets/); a homepage response is not socket evidence.
5. Exercise selected native clients, WebDAV/API/webhooks and callback URLs.
6. Confirm local access and the intended restrictions on administrative/backend endpoints.

Automatic origin and selected-rule checks keep public acceptance false. They prove local responses and configuration correspondence only. Do not enable blanket caching of authenticated application/API responses; review cache policy against each application's content.

## Recovery and external dependencies

Retain private route settings, previous canonical/proxy values, provider DNS/route records and encrypted credential recovery material. A restored connector using a production token can receive live traffic: use a dedicated tunnel/hostname for restore rehearsals. Keep a tested local administration path when changing public access.

For an optional new Compose connector, stop only its `cloudflared` service to withdraw it without deleting application data. Shared-tunnel/DNS/Access changes remain owner-operated; undo only the exact reviewed changes. The [connector operations guide](cloudflare-tunnel.md#operations-and-recovery) provides that workflow.

The [optional VPN, SMTP and OAuth toolkit](optional-integrations.md) provides disabled settings, private owner handoffs and bounded non-authenticating diagnostics. Keep passwords/client secrets private, confirm the installed application's canonical callback and test actual private access, delivery and sign-in. Its [validation record](validation/optional-integrations.md) records a current Serve Host-routing gap alongside successful SMTP TLS and Google OIDC metadata checks. No email gateway, GitHub login, VPN route change or TURN deployment is enabled by this milestone.
