"""Read-only tunnel route discovery; private identities never enter stdout."""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import ipaddress
import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request

from .config import ConfigError, need
from .glance import docker, local_runtime


CONTRACT = "phase8-remote-access-discovery-v1"
MAX_CONFIG_BYTES = 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _opener():
    # Endpoint discovery must not send local requests through environment proxies.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def _hostname(value: object, *, wildcard: bool = False) -> str:
    need(isinstance(value, str) and len(value) <= 253, "Invalid route hostname")
    name = value.lower().rstrip(".")
    check = name[2:] if wildcard and name.startswith("*.") else name
    need("." in check and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                             for part in check.split(".")), "Invalid route hostname")
    try:
        ipaddress.ip_address(check)
    except ValueError:
        return name
    raise ConfigError("IP addresses cannot be public route hostnames")


def origin(value: object) -> dict:
    """Reduce a configured origin without making a network request."""
    need(isinstance(value, str) and len(value) <= 2048, "Invalid origin")
    if value.startswith("http_status:"):
        need(bool(re.fullmatch(r"http_status:[1-5][0-9]{2}", value)), "Invalid status origin")
        return {"kind": "status", "status": int(value.split(":")[1])}
    try:
        uri = urllib.parse.urlsplit(value)
        port = uri.port if uri.port is not None else (443 if uri.scheme == "https" else 80)
    except ValueError as error:
        raise ConfigError("Invalid origin URL") from error
    need(not uri.username and not uri.password and not uri.query and not uri.fragment,
         "Credentialed or query-bearing origins require manual review")
    if uri.scheme not in {"http", "https"}:
        # Non-HTTP protocols are inventoried, never dialled by this adapter.
        return {"kind": "non-http", "scheme": uri.scheme or "unknown"}
    host = uri.hostname
    need(bool(host) and 1 <= port <= 65535, "Invalid origin address")
    loopback = host.lower() in {"localhost", "127.0.0.1", "::1"}
    return {"kind": "http", "scheme": uri.scheme, "host": host.lower(),
            "port": port, "path": uri.path or "/", "loopback": loopback}


def reduce_config(payload: object) -> dict:
    need(isinstance(payload, dict) and isinstance(payload.get("config"), dict),
         "Tunnel endpoint did not return a versioned configuration")
    config = payload["config"]
    rows = config.get("ingress")
    need(isinstance(rows, list) and 0 < len(rows) <= 500, "Tunnel ingress is absent or too large")
    defaults = config.get("originRequest") or {}
    need(isinstance(defaults, dict), "Invalid tunnel origin defaults")
    reduced = []
    for index, row in enumerate(rows):
        need(isinstance(row, dict), "Invalid ingress row")
        hostname = _hostname(row["hostname"], wildcard=True) if row.get("hostname") else None
        path = row.get("path") or None
        need(path is None or isinstance(path, str) and len(path) <= 2048,
             "Invalid ingress path expression")
        options = row.get("originRequest") or {}
        need(isinstance(options, dict), "Invalid route origin options")
        tls_bypass = options.get("noTLSVerify", defaults.get("noTLSVerify", False))
        need(type(tls_bypass) is bool, "Invalid TLS verification setting")
        host_header = options.get("httpHostHeader", defaults.get("httpHostHeader")) or None
        need(host_header is None or isinstance(host_header, str)
             and len(host_header) <= 253 and not re.search(r"[\s/@?#]", host_header),
             "Invalid origin Host header")
        server_name = options.get("originServerName", defaults.get("originServerName")) or None
        need(server_name is None or isinstance(server_name, str)
             and len(server_name) <= 253 and not re.search(r"[\s/@?#]", server_name),
             "Invalid origin TLS server name")
        target = origin(row.get("service"))
        reduced.append({"index": index, "hostname": hostname, "path_regex": path,
                        "origin": target, "origin_tls_verification_disabled": tls_bypass,
                        "origin_host_header": host_header,
                        "origin_server_name": server_name,
                        "catch_all": hostname is None and path is None})
    return {"version": payload.get("version"), "routes": reduced,
            "final_404_catch_all": (reduced[-1]["catch_all"]
                                    and reduced[-1]["origin"] == {"kind": "status", "status": 404})}


def _request(url: str, *, hostname: str | None = None) -> tuple[object, dict]:
    request = urllib.request.Request(url, headers={"User-Agent": "HomeLabDiscovery/1.0",
                                                   **({"Host": hostname} if hostname else {})})
    try:
        response = _opener().open(request, timeout=8)
    except urllib.error.HTTPError as error:
        response = error
    return response, {"status": int(response.code), "tls_verified": url.startswith("https://")}


def probe(url: str, *, hostname: str | None = None) -> dict:
    """GET headers only; do not follow redirects, store cookies or retain bodies."""
    try:
        response, result = _request(url, hostname=hostname)
        with response:
            location = response.headers.get("Location", "")
            if 300 <= result["status"] < 400:
                destination = urllib.parse.urlsplit(urllib.parse.urljoin(url, location))
                expected = hostname or urllib.parse.urlsplit(url).hostname
                if destination.hostname and destination.hostname.endswith(".cloudflareaccess.com"):
                    result["redirect"] = "access-login"
                elif destination.hostname == expected:
                    result["redirect"] = "same-host"
                else:
                    result["redirect"] = "other-host"
            else:
                result["redirect"] = "none"
            result["authentication_challenge"] = bool(response.headers.get("WWW-Authenticate"))
        return {"checked": True, **result}
    except (OSError, ValueError, urllib.error.URLError):
        return {"checked": True, "status": 0, "error": "connection-or-tls-failed"}


def read_tunnel(port: int) -> dict:
    need(type(port) is int and 1 <= port <= 65535, "Invalid metrics port")
    base = f"http://127.0.0.1:{port}"
    try:
        response, status = _request(base + "/config")
        with response:
            need(status["status"] == 200, "Tunnel configuration endpoint unavailable")
            raw = response.read(MAX_CONFIG_BYTES + 1)
        need(len(raw) <= MAX_CONFIG_BYTES, "Tunnel configuration exceeds the bounded read")
        reduced = reduce_config(json.loads(raw))
    except (OSError, ValueError, urllib.error.URLError) as error:
        raise ConfigError("Local tunnel configuration could not be reduced safely") from error
    return {**reduced, "readiness": probe(base + "/ready"), "metrics_port": port,
            "source": "connector-local-versioned-config",
            "provider_dns_exported": False, "provider_access_policy_exported": False}


INSPECT = ('{"name":{{json .Name}},"state":{{json .State.Status}},'
           '"started_at":{{json .State.StartedAt}},"restart_count":{{.RestartCount}},'
           '"ports":{{json .NetworkSettings.Ports}},'
           '"project":{{json (index .Config.Labels "com.docker.compose.project")}},'
           '"service":{{json (index .Config.Labels "com.docker.compose.service")}}}')


def docker_snapshot(runtime: dict) -> list[dict]:
    ids = docker(["ps", "-aq"], context=runtime["context"]).split()
    if not ids:
        return []
    output = docker(["inspect", "--format", INSPECT, *ids], context=runtime["context"])
    result = []
    for line in output.splitlines():
        row = json.loads(line)
        bindings = []
        for container_port, entries in (row["ports"] or {}).items():
            for entry in entries or []:
                host = entry.get("HostIp") or "0.0.0.0"
                bindings.append({"host_ip": host, "host_port": int(entry["HostPort"]),
                                 "container_port": container_port,
                                 "all_interfaces": host in {"0.0.0.0", "::"}})
        result.append({**{key: row[key] for key in ("state", "started_at", "restart_count",
                                                   "project", "service")},
                       "name": row["name"].lstrip("/"), "bindings": bindings})
    return sorted(result, key=lambda row: row["name"])


WINDOWS_QUERY = r"""
$ErrorActionPreference='Stop'
$ports=@($env:HOMELAB_DISCOVERY_PORTS|ConvertFrom-Json)
$services=@(foreach($name in @('Cloudflared','Tailscale','JellyfinServer','BeszelAgent')){
  $s=Get-Service -Name $name -ErrorAction SilentlyContinue
  [pscustomobject]@{name=$name;present=($null-ne$s);state=if($s){[string]$s.Status}else{'missing'};start_type=if($s){[string]$s.StartType}else{$null}}
})
$listeners=@(Get-NetTCPConnection -State Listen -ErrorAction Stop|Where-Object LocalPort -in $ports|ForEach-Object{
  $process=Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
  [pscustomobject]@{address=$_.LocalAddress;port=$_.LocalPort;process=if($process){$process.ProcessName}else{'unknown'}}
})
$firewall=@(Get-NetFirewallProfile -ErrorAction Stop|ForEach-Object{
  [pscustomobject]@{profile=[string]$_.Name;enabled=[bool]$_.Enabled}
})
$monitorTasks=@(Get-ScheduledTask -ErrorAction Stop|Where-Object TaskName -Match 'glances.*monitor')
$tasks=@(foreach($task in $monitorTasks){
  $info=$task|Get-ScheduledTaskInfo -ErrorAction Stop
  [pscustomobject]@{role='glances-monitor';state=[string]$task.State;enabled=[bool]$task.Settings.Enabled;last_result=[long]$info.LastTaskResult}
})
[ordered]@{status='checked';services=$services;listeners=$listeners;firewall_profiles=$firewall;tasks=$tasks}|ConvertTo-Json -Depth 5 -Compress
"""


def _run(arguments: list[str], *, environment: dict | None = None) -> str:
    result = subprocess.run(arguments, capture_output=True, text=True, timeout=45,
                            env={**os.environ, **(environment or {})}, shell=False,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    need(result.returncode == 0, "Read-only host query failed; raw output withheld")
    return result.stdout


def host_snapshot(ports: list[int]) -> dict:
    if os.name != "nt":
        return {"status": "unverified-platform", "services": [], "listeners": [],
                "firewall_profiles": []}
    shell = shutil.which("pwsh")
    need(bool(shell), "PowerShell 7 is required for Windows listener discovery")
    try:
        return json.loads(_run([shell, "-NoProfile", "-NonInteractive", "-Command", WINDOWS_QUERY],
                               environment={"HOMELAB_DISCOVERY_PORTS": json.dumps(ports)}))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise ConfigError("Native listener discovery failed; no readiness claim is available") from error


def tailscale_snapshot() -> dict:
    binary = shutil.which("tailscale")
    if not binary:
        return {"status": "not-installed"}
    try:
        value = json.loads(_run([binary, "status", "--json"]))
        serve = json.loads(_run([binary, "serve", "status", "--json"])) or {}
        routes = []
        for listener, definition in (serve.get("Web") or {}).items():
            for path, handler in (definition.get("Handlers") or {}).items():
                # File/text handlers are identified without retaining their contents or paths.
                mode = ("proxy" if handler.get("Proxy") else "filesystem" if handler.get("Path")
                        else "text" if handler.get("Text") else "unknown")
                routes.append({"listener": listener, "path": path, "mode": mode,
                               "origin": origin(handler["Proxy"]) if mode == "proxy" else None})
        return {"status": "checked", "backend_state": value.get("BackendState"),
                "self_online": (value.get("Self") or {}).get("Online"),
                "peers_present": bool(value.get("Peer")),
                "serve_configured": bool(serve.get("TCP") or serve.get("Web")),
                "funnel_enabled": any((serve.get("AllowFunnel") or {}).values()),
                "routes": routes,
                "acl_exported": False, "remote_client_verified": False}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"status": "unavailable", "acl_exported": False,
                "remote_client_verified": False}


def correlate(route: dict, containers: list[dict], native: dict) -> dict:
    target = route["origin"]
    if target["kind"] != "http" or not target["loopback"]:
        return {"containers": [], "listeners": [], "status": "manual-protocol-or-network-review"}
    port = target["port"]
    rows = []
    for container in containers:
        matching = [binding for binding in container["bindings"]
                    if binding["host_port"] == port and binding["container_port"].endswith("/tcp")
                    and (binding["all_interfaces"] or binding["host_ip"] == target["host"]
                         or target["host"] == "localhost" and binding["host_ip"] in {"127.0.0.1", "::1"})]
        if matching:
            rows.append({"name": container["name"], "service": container["service"],
                         "project": container["project"], "bindings": matching})
    listeners = [row for row in native["listeners"] if row["port"] == port]
    return {"containers": rows, "listeners": listeners,
            "status": "matched-port" if rows or listeners else "no-observed-listener"}


def route_probes(route: dict, *, origins: bool, public: bool) -> dict:
    result = {"origin": {"checked": False}, "public": {"checked": False}}
    target = route["origin"]
    # Arbitrary ingress regexes cannot be converted into real application URLs.
    if route["path_regex"]:
        return {**result, "reason": "path-regex-needs-explicit-client-test"}
    if origins and target["kind"] == "http" and target["loopback"]:
        host = f'[{target["host"]}]' if ":" in target["host"] else target["host"]
        url = f'{target["scheme"]}://{host}:{target["port"]}{target["path"]}'
        result["origin"] = probe(url, hostname=route["origin_host_header"] or route["hostname"])
    if public and route["hostname"] and not route["hostname"].startswith("*."):
        result["public"] = probe("https://" + route["hostname"] + "/")
    return result


def audit(*, metrics_port: int = 20241, probe_origins: bool = False,
          probe_public: bool = False) -> dict:
    need(type(metrics_port) is int and 1 <= metrics_port <= 65535, "Invalid metrics port")
    runtime = local_runtime()
    before = docker_snapshot(runtime)
    tunnel = read_tunnel(metrics_port)
    ports = sorted({metrics_port, *[row["origin"]["port"] for row in tunnel["routes"]
                                   if row["origin"]["kind"] == "http" and row["origin"]["loopback"]]})
    native = host_snapshot(ports)
    tailscale = tailscale_snapshot()
    routes = [row for row in tunnel["routes"] if not row["catch_all"]]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        probes = list(pool.map(lambda row: route_probes(row, origins=probe_origins,
                                                       public=probe_public), routes))
    mapped = [{**row, "mapping": correlate(row, before, native), "probes": evidence,
               "authentication_verified": False, "external_network_verified": False,
               "websocket_verified": False, "desired_access": "owner-review-required"}
              for row, evidence in zip(routes, probes)]
    after = docker_snapshot(runtime)
    return {"kind": "homelab-remote-access-discovery", "contract": CONTRACT,
            "collected_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "privacy": "private-hostnames-and-service-metadata",
            "tunnel": {key: value for key, value in tunnel.items() if key != "routes"},
            "native": native, "tailscale": tailscale, "containers": before,
            "routes": mapped, "container_lifecycle_unchanged": before == after,
            "changes_made": False, "production_ready": False,
            "evidence_boundary": "public-probes-originate-on-the-server-network"}


def summary(report: dict) -> dict:
    """Allowlisted public console result: no domains, paths, names or responses."""
    need(report.get("kind") == "homelab-remote-access-discovery"
         and report.get("contract") == CONTRACT, "Unsupported discovery report")
    routes = report["routes"]
    return {"kind": "homelab-remote-access-summary", "contract": CONTRACT,
            "route_count": len(routes),
            "hostname_count": len({row["hostname"] for row in routes if row["hostname"]}),
            "tunnel_ready": report["tunnel"]["readiness"].get("status") == 200,
            "final_404_catch_all": report["tunnel"]["final_404_catch_all"],
            "unmatched_route_count": sum(row["mapping"]["status"] == "no-observed-listener"
                                         for row in routes),
            "all_interface_container_count": sum(any(binding["all_interfaces"]
                                                      for binding in row["bindings"])
                                                 for row in report["containers"]),
            "origin_probe_failures": sum(row["probes"]["origin"].get("checked", False)
                                         and (row["probes"]["origin"].get("status", 0) == 0
                                              or row["probes"]["origin"].get("status", 0) >= 500)
                                         for row in routes),
            "public_probe_failures": sum(row["probes"]["public"].get("checked", False)
                                         and (row["probes"]["public"].get("status", 0) == 0
                                              or row["probes"]["public"].get("status", 0) >= 500)
                                         for row in routes),
            "container_lifecycle_unchanged": report["container_lifecycle_unchanged"],
            "changes_made": False, "production_ready": False}
