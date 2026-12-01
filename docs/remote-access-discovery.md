# Remote-access discovery and exposure mapping

Phase 8 begins with a read-only inventory of the current access paths. This milestone discovers applied tunnel routes, correlates their origins with published Docker ports and Windows listeners, and records Tailscale Serve metadata. It does not deploy a tunnel, change DNS, install an identity gateway or reconfigure an application.

## Run the discovery

Use a local Linux-amd64 Docker engine and Python 3.12+. Windows listener/service discovery additionally requires PowerShell 7 and permission to query the relevant networking APIs. Other host operating systems retain an explicit unverified native-listener status.

Create a protected private directory outside every Git checkout. The command requires an existing parent, refuses symlink/junction output ancestors and never overwrites an existing report. Windows reports inherit that directory's ACL; verify it before collecting private metadata.

```powershell
# Minimal collection: local Docker metadata, connector config/readiness and native status.
python -m homelab remote-access audit --output D:\HomelabPrivate\remote-access-01.json

# Optional GET checks of loopback origins and HTTPS hostnames found in that config.
python -m homelab remote-access audit --probe-origins --probe-public --output D:\HomelabPrivate\remote-access-02.json

# Shareable counts only; the source report stays private.
python -m homelab remote-access summary --report D:\HomelabPrivate\remote-access-02.json
```

Use `--metrics-port PORT` when the connector uses a different local port. The configuration request is fixed to `http://127.0.0.1:PORT/config`, followed by a `/ready` check. The collector does not search arbitrary network hosts or read tunnel tokens. A missing/unsupported local configuration endpoint stops discovery with a value-free error.

Cloudflare documents the native connector's default loopback metrics ports in its [metrics guide](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/monitor-tunnels/metrics/). The versioned `/config` endpoint is an implementation detail verified against [Cloudflared's source](https://github.com/cloudflare/cloudflared/blob/master/metrics/metrics.go); it must remain private and may require adaptation after a connector upgrade. A later provider export can use the documented [read-only configuration API](https://developers.cloudflare.com/api/typescript/resources/zero_trust/subresources/tunnels/subresources/cloudflared/subresources/configurations/methods/get/).

## What the report contains

| Evidence | Retained fields | Interpretation |
| --- | --- | --- |
| Applied connector config | Ordered hostname/path rules, origin scheme/host/port, Host override, TLS-verification flag, final 404 fallback | What this connector is configured to forward |
| Docker runtime | Container/project/service names, active port bindings, state/start time/restart count | The locally published target and whether it also binds other interfaces |
| Windows host | Selected service state, relevant listener addresses/process names, firewall profile state, Glances task state/result | Native ownership and current listener availability |
| Tailscale | Backend/self-online state, Serve listener/path/proxy mapping, Funnel flag | Existing private-access configuration; ACL and remote-client readiness remain unverified |
| Optional requests | HTTP status, TLS success, redirect category, challenge-header presence | Anonymous reachability from the server's network |

No full container environment, service command line, credential, peer identity/IP, response cookie, raw redirect URL, HTML body, document or application account is retained. File/text Serve handlers are identified by type without copying their content or filesystem source. The private report still contains sensitive hostnames and topology and must stay outside public issues and Git.

Default discovery queries local metadata and the connector only. `--probe-origins` checks HTTP(S) origins only on `localhost`, `127.0.0.1` or `::1`; other network targets remain manual. `--probe-public` sends anonymous HTTPS GET requests to the exact non-wildcard hostnames in the applied configuration. Both modes disable environment HTTP proxies, stop at the first redirect, retain headers only and keep normal certificate verification. Origin Host headers preserve virtual-host routing through a shared proxy.

Path regular expressions require an explicit application-path test and are never guessed into a URL. Wildcard routes, non-HTTP protocols, arbitrary private-network origins and inaccessible connector APIs remain clearly unverified.

## Review the exposure map

For each route, record its lifecycle owner, intended audience, canonical URL, origin, authentication method, native-client requirements and acceptance tests. Desired access remains `owner-review-required` in collected evidence; observed publication does not constitute approval for future exposure.

| Intended use | Recommended review |
| --- | --- |
| Personal-data applications | Public HTTPS with application authentication where remote clients need it; verify uploads, callbacks and native clients |
| Administration: Portainer, Coolify, Beszel, monitoring controls | Prefer private access or explicitly reviewed additional access controls; check compatibility before changing existing routes |
| Status page | Publish the selected status page; review access to the separate Kuma management interface |
| Glance and native hardware views | Review which metrics are visible anonymously and whether both routes should share the same policy |
| Backend databases, caches and connector metrics/config | Keep internal or loopback-only; no public ingress |
| TURN, peer-to-peer and other non-HTTP services | Separate protocol, DNS, firewall and external-client validation |

[Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) provides tailnet access; [Funnel](https://tailscale.com/docs/features/tailscale-funnel) is a separate public-exposure feature. An online Tailscale service alone proves neither ACL correctness nor access from another device. A Serve route into a virtual-host proxy also needs a matching proxy route for its incoming hostname.

## Evidence limits and next stages

An active ingress rule may be unused by public DNS. This collector does not export provider DNS/Access policies, router port forwards, detailed firewall rules, Tailscale ACLs, OAuth settings or SMTP credentials. A successful homepage/redirect does not verify application authentication, a WebSocket, upload size, client sync, federation or a call. All online probes originate from the server network; independent-device proof remains required.

The [reference discovery record](validation/remote-access-discovery.md) lists observed gaps. Next steps are owner-reviewed access policy and proposed route changes, then external browser/native-client/WebSocket validation. Phase 8 remains incomplete until those stages pass.
