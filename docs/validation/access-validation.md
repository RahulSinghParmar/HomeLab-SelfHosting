# Remote-access acceptance record

Reference validation started on 2026-12-02. Detailed selected hostnames, origins, private plans and owner evidence remain outside Git.

## Server-network preflight

Eleven selected applications passed verified public HTTPS roots, explicit anonymous boundaries and their loopback origin-response checks: AFFiNE, Paperless-ngx, code-server, Immich, Nextcloud, Vaultwarden, Portainer, Beszel, Firefly III, Matrix and Coolify. Eight selected protected APIs returned 401. Code-server redirected to its login path; AFFiNE returned no current user; Beszel returned an empty filtered collection. These are sampled boundaries, not complete authorization coverage.

AFFiNE passed a real public WebSocket upgrade, Engine.IO greeting, nonce-matched ping/pong and reconnect with a fresh session. The probe sent no namespace, workspace event or credential. An earlier anonymous application-namespace attempt did not complete; that is not treated as authenticated sync evidence or repaired by this work. A separate exploratory Kuma transport also completed, outside the final selected application plan.

## Owner client observations

The owner reported the requested code-server, AFFiNE and Paperless client checklists as passing from a phone using a mobile network. Device details remain in the private record. The checklists covered editor/terminal and reconnect/logout, note reload/cross-client sync, and PDF upload/search/preview/download/logout. Browser/app versions were not supplied and remain `not-recorded`. These are owner-reported functional observations; no independent screenshot, packet capture or byte-checksum proof is asserted.

No authenticated application credentials were read by the automated checks. The owner's disposable test content and sessions are not published. The native Immich/Jellyfin/Nextcloud client exercises were not separately reported and remain unverified.

## Independent hosted observation

The owner explicitly authorized transferring the credential-free selected URL settings to a temporary GitHub Actions secret. The [hosted external workflow](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/46860057136) ran the reviewed source checkpoint and verified TLS, but every selected root and protected API returned **403**. The socket upgrade also failed. Its failed status is preserved; these responses are not accepted as application authentication or a successful external transport test.

The reduced diagnostic archive was downloaded and verified against its GitHub artifact digest. No private settings, hostnames, bodies, headers, cookies, credentials or session IDs appear in that artifact. A prior malformed invocation stopped before probing and supplied no application evidence.

The temporary URL-settings secret was removed after the trial. The pre-existing recovery-workflow secrets were preserved. Retained artifacts expire after seven days and contain only the reduced evidence described above.

The contrast with healthy server-network probes and owner mobile tests suggests source-dependent access handling, but the responsible rule or provider component was not verified. Country/bot/datacenter policy intent remains an owner decision. No protection was relaxed, proxy substituted or alternate source used to evade the denial.

## Local security and release boundary

All 57 before/after container lifecycle records matched. No observed Docker host binding exposed the selected PostgreSQL/MariaDB/Redis/Meilisearch/browser-debug/Docker Engine API ports. Applied HTTP ingress origins remained loopback-only, origin TLS-bypass flags were absent and connector readiness passed. Router/NAT reachability and comprehensive authorization coverage were not audited.

The external workflow did not pass, so automatic selected-scope acceptance and Phase 8 completion remain open. Full CI and publication review validate the toolkit but cannot override that runtime result. A new test or explicitly reviewed policy/client acceptance decision is required before a stable Phase 8 release.

## Explicit exclusions

The existing Tailscale Serve Host-routing gap, unavailable Glances origin and legacy office route remain outside the accepted selection. Optional fresh connector enrollment, VPN/SMTP/OAuth activation, real email delivery, OAuth login, native media/mobile clients and TURN relay/calls retain their separate gates. No route, provider policy, application configuration or container lifecycle was changed to make the checks pass.
