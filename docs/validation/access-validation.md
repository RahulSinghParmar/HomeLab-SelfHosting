# Remote-access acceptance record

Reference validation started on 2026-12-02. Detailed selected hostnames, origins, private plans and owner evidence remain outside Git.

## Server-network preflight

Eleven selected applications passed verified public HTTPS roots, explicit anonymous boundaries and their loopback origin-response checks: AFFiNE, Paperless-ngx, code-server, Immich, Nextcloud, Vaultwarden, Portainer, Beszel, Firefly III, Matrix and Coolify. Eight selected protected APIs returned 401. Code-server redirected to its login path; AFFiNE returned no current user; Beszel returned an empty filtered collection. These are sampled boundaries, not complete authorization coverage.

AFFiNE passed a real public WebSocket upgrade, Engine.IO greeting, nonce-matched ping/pong and reconnect with a fresh session. The probe sent no namespace, workspace event or credential. An earlier anonymous application-namespace attempt did not complete; that is not treated as authenticated sync evidence or repaired by this work. A separate exploratory Kuma transport also completed, outside the final selected application plan.

## Owner client observations

The owner reported the requested code-server, AFFiNE and Paperless client checklists as passing and identified the client as an iPhone 15 using a mobile network. The checklists covered editor/terminal and reconnect/logout, note reload/cross-client sync, and PDF upload/search/preview/download/logout. Browser/app versions were not supplied and remain `not-recorded`. These are owner-reported functional observations; no independent screenshot, packet capture or byte-checksum proof is asserted.

No authenticated application credentials were read by the automated checks. The owner's disposable test content and sessions are not published. The native Immich/Jellyfin/Nextcloud client exercises were not separately reported and remain unverified.

## Pending release evidence

The independent hosted-runner workflow, exact-source artifact verification, final lifecycle/publication review and full CI matrix must pass before phase completion or tagging. Preflight from the server network alone does not satisfy that gate.

## Explicit exclusions

The existing Tailscale Serve Host-routing gap, unavailable Glances origin and legacy office route remain outside the accepted selection. Optional fresh connector enrollment, VPN/SMTP/OAuth activation, real email delivery, OAuth login, native media/mobile clients and TURN relay/calls retain their separate gates. No route, provider policy, application configuration or container lifecycle was changed to make the checks pass.
