# Optional integrations validation

Reference checks performed on 2026-12-01 with the Windows native Tailscale client 1.104.7. This record covers non-mutating configuration/diagnostic behavior. It does not activate integrations or certify remote clients.

## VPN routing

The existing node was online, its Serve root matched the configured loopback port 80 target and Funnel was disabled. Probing that target with the tailnet hostname returned **404**. The same target with an existing public proxy hostname returned **302**. This supports a virtual-host routing mismatch at the current Serve target; no proxy/Serve configuration was changed.

A direct dashboard candidate on loopback port 8081 returned **200** with the tailnet Host header. A private candidate plan and owner-command handoff were prepared but not applied. The existing audit correctly returns exit code `2` for the 404. Tailnet ACL/grants, exit/subnet policy and actual second-device access remain unverified. An HTTP response does not establish a working remote application.

## SMTP transport

An anonymous connection to Gmail port 587 completed EHLO, certificate-verified STARTTLS, a second EHLO and QUIT. No credential file was read, no SMTP authentication was attempted and no email was submitted. Settings used a synthetic sender reference that was not sent to the server. Successful TLS transport does not validate app-password availability, sender authorization, inbox delivery or spam placement.

## Identity metadata

Google's public OIDC discovery metadata matched the configured issuer and advertised authorization code and S256. The fixture used an example-domain callback and a synthetic application ID. Its callback acknowledgement was solely a synthetic diagnostic input, not evidence of a real provider registration or an application's supported callback.

Only discovery metadata was requested. No client ID/secret was read, no authorization/token/JWKS endpoint was contacted, and no account settings or sign-in session was created. GitHub endpoints are an offline handoff based on its official OAuth documentation; GitHub account access was not tested.

## Automated boundaries

Focused regression checks cover disabled-feature refusal before queries, strict/private credential references, immutable plans, loopback-only VPN targets, Host-aware routing and unavailable state, mandatory verified SMTP TLS without authentication/mail, callback/identity-scope restrictions, bounded issuer-validated discovery, malformed metadata, required S256 CLI gating and private console summaries. The full release matrix runs these tests with the existing regressions on Windows, Linux and macOS, Python 3.12 and 3.14.

Live native VPN behavior is evidenced on Windows only. SMTP and OIDC networking is evidenced from this reference machine; other-platform live networking, actual credentials and per-application authentication remain unverified. Existing unavailable Glances and legacy-office origins from the earlier [exposure record](remote-access-discovery.md) are not repaired or recertified here.

The phase remains open for owner policy choices, client/WebSocket/upload tests and real delivery/sign-in evidence. No service, container, route, provider account or production application setting was changed during these checks.
