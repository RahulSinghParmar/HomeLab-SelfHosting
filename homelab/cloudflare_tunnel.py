"""Optional remotely managed connector handoff; no provider writes or enrollment."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

from .config import ROOT, canonical, keys, load_json, need
from . import remote_access


CONTRACT = "phase8-cloudflare-tunnel-handoff-v1"
LOCK = ROOT / "modules/cloudflare-tunnel/image-lock.json"
ROUTE_FIELDS = {"id", "hostname", "path", "origin", "http_host_header",
                "origin_server_name", "audience", "authentication",
                "admin_public_access_acknowledged"}


def _digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def validate_settings(value: object) -> dict:
    keys(value, {"kind", "schema_version", "enabled", "connector", "architecture",
                 "project", "token_file", "docker_networks", "routes"}, "Tunnel settings")
    need(value["kind"] == "homelab-cloudflare-tunnel-settings"
         and type(value["schema_version"]) is int and value["schema_version"] == 1,
         "Unsupported tunnel settings")
    need(type(value["enabled"]) is bool, "Tunnel enabled must be an explicit boolean")
    need(value["connector"] in {"existing-native", "new-compose"}, "Invalid connector mode")
    need(value["architecture"] in {"amd64", "arm64"}, "Unsupported connector architecture")
    need(isinstance(value["project"], str)
         and re.fullmatch(r"hl-[a-z0-9]+(?:-[a-z0-9]+)*", value["project"])
         and len(value["project"]) <= 48, "Invalid dedicated connector project")
    networks = value["docker_networks"]
    need(isinstance(networks, list) and len(networks) <= 8
         and all(isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}", name)
                 for name in networks) and len(networks) == len(set(networks)),
         "Invalid or duplicate reviewed Docker network")
    if value["connector"] == "existing-native":
        need(value["token_file"] is None and not networks,
             "Existing native services retain their own credentials and network ownership")
    else:
        path = value["token_file"]
        need(isinstance(path, str) and (PurePosixPath(path).is_absolute()
                                      or PureWindowsPath(path).is_absolute())
             and len(path) < 512 and not any(char in path for char in "$\r\n\x00")
             and ".." not in PurePosixPath(path.replace("\\", "/")).parts
             and len(PurePosixPath(path.replace("\\", "/")).parts) >= 3,
             "A dedicated absolute private token-file reference is required")
        need(bool(networks), "Compose mode requires explicitly selected existing application networks")
        local = Path(path)
        if local.is_absolute():
            need(not any((parent / ".git").exists() or parent.is_symlink()
                         or (hasattr(parent, "is_junction") and parent.is_junction())
                         for parent in (local, *local.parents)),
                 "Token-file references must stay outside Git and link/junction mappings")
    routes = value["routes"]
    need(isinstance(routes, list) and 1 <= len(routes) <= 50, "Select between one and fifty tunnel routes")
    ids, identities = set(), set()
    for row in routes:
        keys(row, ROUTE_FIELDS, "Tunnel route")
        need(isinstance(row["id"], str) and re.fullmatch(r"[a-z][a-z0-9-]{0,47}", row["id"])
             and row["id"] not in ids, "Invalid or duplicate route ID")
        ids.add(row["id"])
        hostname = remote_access._hostname(row["hostname"])
        need(hostname == row["hostname"], "Use normalized lowercase route hostnames")
        path = row["path"]
        need(path is None or isinstance(path, str) and path.startswith("^")
             and len(path) <= 256 and not any(char in path for char in "\r\n\x00"),
             "Path rules must be bounded anchored expressions; validate them with Cloudflared")
        identity = (hostname, path)
        need(identity not in identities, "Duplicate hostname/path route")
        # A hostname-wide rule before a more specific rule would shadow the latter.
        need((hostname, None) not in identities, "Place specific paths before their hostname-wide rule")
        identities.add(identity)
        target = remote_access.origin(row["origin"])
        need(target["kind"] == "http" and target["path"] == "/",
             "Only HTTP(S) origin roots are supported by this handoff")
        if value["connector"] == "existing-native":
            need(target["loopback"], "Native handoff supports loopback origins only")
        else:
            need(not target["loopback"] and target["host"] != "host.docker.internal"
                 and re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", target["host"]),
                 "Compose origins must use reviewed service aliases on selected Docker networks")
        for field in ("http_host_header", "origin_server_name"):
            need(row[field] is None or remote_access._hostname(row[field]) == row[field],
                 "Use a normalized hostname for the origin Host/TLS override")
        need(target["scheme"] == "https" or row["origin_server_name"] is None,
             "Origin server name is meaningful only for HTTPS origins")
        need(row["audience"] in {"application", "public-status", "admin"}
             and row["authentication"] in {"application", "access-and-application", "none"},
             "An explicit route audience and authentication choice is required")
        need(type(row["admin_public_access_acknowledged"]) is bool,
             "Admin exposure acknowledgement must be boolean")
        need(row["authentication"] != "none" or row["audience"] == "public-status",
             "Only deliberately public status content may omit application authentication")
        need(row["authentication"] != "none" or path is not None,
             "Public status content without authentication needs an explicit path rule")
        need(row["audience"] != "admin" or row["admin_public_access_acknowledged"],
             "Public administration requires explicit owner acknowledgement; prefer private access")
    # Round-trip removes aliases to mutable caller structures.
    return json.loads(canonical(value))


def ingress(settings: dict) -> dict:
    settings = validate_settings(settings)
    rows = []
    for row in settings["routes"]:
        options = {"noTLSVerify": False}
        if row["http_host_header"]:
            options["httpHostHeader"] = row["http_host_header"]
        if row["origin_server_name"]:
            options["originServerName"] = row["origin_server_name"]
        rows.append({"hostname": row["hostname"], "service": row["origin"],
                     **({"path": row["path"]} if row["path"] else {}), "originRequest": options})
    return {"ingress": [*rows, {"service": "http_status:404"}]}


def make_plan(settings: dict) -> dict:
    settings = validate_settings(settings)
    lock = load_json(LOCK)
    plan = {"kind": "homelab-cloudflare-tunnel-plan", "contract": CONTRACT,
            "settings": settings, "connector_image": lock["image"],
            "dashboard_handoff": ingress(settings), "provider_writes_allowed": False,
            "activation_performed": False, "public_access_accepted": False}
    plan["plan_id"] = _digest(plan)
    return plan


def validate_plan(value: object) -> dict:
    keys(value, {"kind", "contract", "settings", "connector_image", "dashboard_handoff",
                 "provider_writes_allowed", "activation_performed", "public_access_accepted", "plan_id"},
         "Tunnel plan")
    need(canonical(value) == canonical(make_plan(value["settings"])),
         "Tunnel plan or image lock changed; recreate the review plan")
    return value


def summary(plan: dict) -> dict:
    plan = validate_plan(plan)
    return {"kind": "homelab-cloudflare-tunnel-summary", "contract": CONTRACT,
            "plan_id": plan["plan_id"], "enabled": plan["settings"]["enabled"],
            "connector": plan["settings"]["connector"],
            "route_count": len(plan["settings"]["routes"]),
            "provider_writes_allowed": False, "activation_performed": False,
            "public_access_accepted": False}


def compose(plan: dict) -> dict:
    plan = validate_plan(plan)
    settings = plan["settings"]
    need(settings["enabled"] and settings["connector"] == "new-compose",
         "Enable new-compose mode explicitly before rendering its optional connector")
    networks = {"egress": {"driver": "bridge"}}
    selected = ["egress"]
    for index, name in enumerate(settings["docker_networks"]):
        key = f"origin{index}"
        networks[key] = {"external": True, "name": name}
        selected.append(key)
    return {"name": settings["project"], "services": {"cloudflared": {
        "image": plan["connector_image"], "platform": "linux/" + settings["architecture"],
        "profiles": ["public-access"], "restart": "unless-stopped", "user": "65532:65532",
        "command": ["tunnel", "--no-autoupdate", "--metrics", "127.0.0.1:20241",
                    "run", "--token-file", "/run/secrets/tunnel_token"],
        "secrets": ["tunnel_token"], "networks": selected,
        "read_only": True, "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"],
        "mem_limit": "256m", "cpus": 0.5, "pids_limit": 64,
        "healthcheck": {"test": ["CMD", "cloudflared", "tunnel", "--metrics",
                                  "127.0.0.1:20241", "ready"],
                        "interval": "30s", "timeout": "5s", "retries": 3, "start_period": "30s"},
        "logging": {"driver": "json-file", "options": {"max-size": "5m", "max-file": "2"}},
        "labels": {"org.homelab.module": "cloudflare-tunnel", "org.homelab.plan": plan["plan_id"]}
    }}, "networks": networks, "secrets": {"tunnel_token": {"file": settings["token_file"]}}}


def verify_selected(plan: dict, observed: dict) -> dict:
    """Compare selected rules with a fresh connector snapshot; no account writes."""
    plan = validate_plan(plan)
    need(plan["settings"]["enabled"], "Enable the route review before checking an applied connector")
    expected = remote_access.reduce_config({"version": 0, "config": plan["dashboard_handoff"]})
    actual = observed["routes"]
    matches = []
    positions = []
    for wanted in expected["routes"][:-1]:
        rows = [row for row in actual if (row["hostname"], row["path_regex"])
                == (wanted["hostname"], wanted["path_regex"])]
        match = len(rows) == 1 and all(rows[0][key] == wanted[key] for key in (
            "origin", "origin_host_header", "origin_server_name", "origin_tls_verification_disabled"))
        matches.append(match)
        if match:
            positions.append(rows[0]["index"])
    ordered = positions == sorted(positions)
    ready = observed.get("readiness", {}).get("status") == 200
    return {"kind": "homelab-cloudflare-tunnel-verification", "contract": CONTRACT,
            "plan_id": plan["plan_id"], "selected_routes": len(matches),
            "matching_routes": sum(matches), "selected_order_matches": ordered,
            "connector_ready": ready, "final_404_catch_all": observed["final_404_catch_all"],
            "selected_configuration_matches": all(matches) and ordered and ready
                                              and observed["final_404_catch_all"],
            "provider_dns_verified": False, "access_policy_verified": False,
            "external_client_verified": False, "websocket_verified": False,
            "public_access_accepted": False, "changes_made": False}


def check_origins(plan: dict) -> dict:
    plan = validate_plan(plan)
    need(plan["settings"]["enabled"] and plan["settings"]["connector"] == "existing-native",
         "Host-side origin checks require explicitly enabled native mode; Compose needs a connector-network test")
    routes = remote_access.reduce_config({"config": plan["dashboard_handoff"]})["routes"][:-1]
    rows = []
    for intended, route in zip(plan["settings"]["routes"], routes):
        reason = None
        if route["path_regex"]:
            probe = {"checked": False}
            reason = "path-regex-needs-explicit-client-test"
        elif route["origin_server_name"] and route["origin_server_name"] != route["origin"]["host"]:
            probe = {"checked": False}
            reason = "origin-server-name-needs-connector-tls-test"
        else:
            probe = remote_access.route_probes(route, origins=True, public=False)["origin"]
        code = probe.get("status", 0)
        rows.append({"id": intended["id"], "checked": probe.get("checked", False),
                     "http_status": code, "reason": reason,
                     "origin_response_acceptable": 200 <= code < 400 or code in {401, 403}})
    return {"kind": "homelab-cloudflare-origin-check", "contract": CONTRACT,
            "plan_id": plan["plan_id"], "routes": rows,
            "all_origins_responded": all(row["checked"] and row["origin_response_acceptable"] for row in rows),
            "authentication_verified": False, "public_access_accepted": False, "changes_made": False}
