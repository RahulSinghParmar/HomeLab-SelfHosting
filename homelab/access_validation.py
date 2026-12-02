"""Credential-free access probes and separately attributed client acceptance."""
from __future__ import annotations

import base64
import concurrent.futures
import datetime as dt
import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import struct
import subprocess
import time
import urllib.parse
import uuid
import io
import zipfile

from .config import canonical, keys, need
from . import remote_access
from .optional_integrations import _https

CONTRACT = "phase8-access-validation-v1"
MAX_BODY = 65536
CLIENT_CHECKS = {"login", "logout_denial", "reload", "upload_download", "search_preview",
                 "cross_client_sync", "editor_terminal", "reconnect"}
MODES = {"status-denial", "login-redirect", "null-identity", "empty-filter"}


def _sha(value):
    need(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value), "Expected an exact source commit")
    return value


def _time(value):
    need(isinstance(value, str), "Expected a UTC observation time")
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    need(parsed.tzinfo is not None and parsed.utcoffset() == dt.timedelta(), "Use UTC observation times")
    age = dt.datetime.now(dt.timezone.utc) - parsed
    need(dt.timedelta(minutes=-5) <= age <= dt.timedelta(hours=72), "Evidence is stale or future-dated")
    return parsed


def make_plan(value):
    keys(value, {"kind", "schema_version", "repository", "applications"}, "Access validation settings")
    need(value["kind"] == "homelab-access-validation-settings" and type(value["schema_version"]) is int
         and value["schema_version"] == 1, "Unsupported access validation settings")
    need(isinstance(value["repository"], str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", value["repository"]),
         "Expected an owner/repository identity")
    rows = value["applications"]
    need(isinstance(rows, list) and 1 <= len(rows) <= 16, "Select one to sixteen applications")
    ids = set()
    for row in rows:
        keys(row, {"id", "public_url", "local_url", "auth_path", "auth_mode", "login_path",
                   "socket_io", "client_checks"}, "Access validation application")
        need(isinstance(row["id"], str) and re.fullmatch(r"[a-z][a-z0-9-]{0,47}", row["id"])
             and row["id"] not in ids, "Invalid or duplicate application identity")
        ids.add(row["id"])
        public = _https(row["public_url"])
        need(public.path == "" and public.netloc == public.hostname, "Use a canonical HTTPS root without a trailing slash")
        local = remote_access.origin(row["local_url"])
        need(local["kind"] == "http" and local["scheme"] == "http" and local["host"] == "127.0.0.1"
             and local["path"] == "/", "Local checks require an HTTP IPv4-loopback root")
        path = row["auth_path"]
        need(isinstance(path, str) and path.startswith("/") and not path.startswith("//")
             and len(path) <= 256 and not any(c in path for c in "?#\\\r\n\x00")
             and not any(c.isspace() for c in path) and "%" not in path and ".." not in path.split("/"),
             "Use a fixed credential-free authentication path")
        need(isinstance(row["auth_mode"], str) and row["auth_mode"] in MODES, "Unsupported anonymous boundary mode")
        if row["auth_mode"] == "null-identity":
            need(path == "/graphql", "Null-identity mode uses only the fixed currentUser query")
        elif row["auth_mode"] == "empty-filter":
            need(re.fullmatch(r"/api/collections/[a-z][a-z0-9_-]*/records", path), "Expected a filtered collection path")
        elif row["auth_mode"] == "status-denial":
            need(path.startswith(("/api/", "/_matrix/client/", "/remote.php/dav/")), "Use an application protected API path")
        if row["auth_mode"] == "login-redirect":
            need(isinstance(row["login_path"], str) and row["login_path"] in {"/login", "/accounts/login/", "/sign-in"},
                 "Select the installed application's exact login path")
        else:
            need(row["login_path"] is None, "Only redirect checks accept a login path")
        checks = row["client_checks"]
        need(type(row["socket_io"]) is bool and isinstance(checks, list) and all(isinstance(c, str) and c in CLIENT_CHECKS for c in checks)
             and len(checks) == len(set(checks)), "Unsupported client checks")
        need(not checks or "login" in checks, "Selected client trials require login")
    need(any(row["socket_io"] for row in rows) and any(row["client_checks"] for row in rows),
         "Acceptance requires a selected socket and an authenticated client trial")
    need(any("logout_denial" in row["client_checks"] for row in rows), "Select an explicit logout/denial trial")
    plan = {"kind": "homelab-access-validation-plan", "contract": CONTRACT,
            "settings": json.loads(canonical(value)), "credential_reads_allowed": False, "application_writes_allowed": False}
    plan["plan_id"] = hashlib.sha256(canonical(plan).encode()).hexdigest()
    return plan


def validate_plan(value):
    keys(value, {"kind", "contract", "settings", "credential_reads_allowed", "application_writes_allowed", "plan_id"}, "Access plan")
    need(canonical(value) == canonical(make_plan(value["settings"])), "Access plan drift; recreate the review")
    return value


def _tls_socket(host):
    """Connect only to an explicitly resolved global address; preserve TLS SNI."""
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    need(0 < len(addresses) <= 32, "Unexpected public DNS result")
    need(all(ipaddress.ip_address(row[4][0]).is_global for row in addresses), "Public probes refuse non-global destinations")
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    deadline = time.monotonic() + 8
    for family, kind, protocol, _, address in addresses:
        raw = socket.socket(family, kind, protocol)
        try:
            raw.settimeout(max(0.1, deadline - time.monotonic()))
            raw.connect(address)
            return context.wrap_socket(raw, server_hostname=host)
        except OSError:
            raw.close()
            if time.monotonic() >= deadline:
                break
    raise OSError("Public TLS connection failed")


def _http(root, path, *, identity=False):
    host = urllib.parse.urlsplit(root).hostname
    connection = http.client.HTTPSConnection(host, timeout=8)
    try:
        connection.sock = _tls_socket(host)
        headers = {"User-Agent": "HomeLabDiscovery/1.0",
                   "Accept": "text/html,application/xhtml+xml" if path == "/" else "application/json"}
        body = None
        if identity:
            body = b'{"query":"query { currentUser { id } }"}'
            headers["Content-Type"] = "application/json"
        connection.request("POST" if identity else "GET", path, body=body, headers=headers)
        response = connection.getresponse()
        payload = response.read(MAX_BODY + 1) if identity or "/collections/" in path else b""
        need(len(payload) <= MAX_BODY, "Response exceeds the bounded read")
        return response.status, response.getheader("Location", ""), payload
    finally:
        connection.close()


def _boundary(row, status, location, payload):
    mode = row["auth_mode"]
    if mode == "status-denial":
        return status == 401
    if mode == "login-redirect":
        target = urllib.parse.urlsplit(urllib.parse.urljoin(row["public_url"], location))
        return (status in {302, 303, 307, 308} and target.scheme == "https" and not target.username
                and not target.password and target.netloc == urllib.parse.urlsplit(row["public_url"]).netloc
                and target.path == row["login_path"])
    if status != 200:
        return False
    data = json.loads(payload)
    if mode == "null-identity":
        return isinstance(data, dict) and data.get("data") == {"currentUser": None} and not data.get("errors")
    return (isinstance(data, dict) and data.get("items") == []
            and type(data.get("totalItems")) is int and data["totalItems"] == 0)


def _read(sock, length):
    result = bytearray()
    while len(result) < length:
        packet = sock.recv(length - len(result))
        need(bool(packet), "Truncated WebSocket response")
        result.extend(packet)
    return bytes(result)


def _frame(sock):
    first, second = _read(sock, 2)
    need(first & 128 and not first & 112 and not second & 128, "Unsupported or masked server frame")
    opcode, length = first & 15, second & 127
    need(opcode in {1, 2, 8, 9, 10}, "Unsupported WebSocket opcode")
    if length == 126:
        length = struct.unpack("!H", _read(sock, 2))[0]
        need(length >= 126, "Noncanonical frame length")
    elif length == 127:
        length = struct.unpack("!Q", _read(sock, 8))[0]
        need(length >= 65536, "Noncanonical frame length")
    need(length <= MAX_BODY and (opcode < 8 or length <= 125) and not (opcode == 8 and length == 1),
         "Invalid or oversized WebSocket frame")
    return opcode, _read(sock, length)


def _send(sock, opcode, payload=b""):
    need(len(payload) <= 125, "Probe frames must be small")
    mask = os.urandom(4)
    sock.sendall(bytes([128 | opcode, 128 | len(payload)]) + mask
                 + bytes(value ^ mask[i % 4] for i, value in enumerate(payload)))


def _upgrade(sock, host):
    key = base64.b64encode(os.urandom(16)).decode()
    request = (f"GET /socket.io/?EIO=4&transport=websocket HTTP/1.1\r\nHost: {host}\r\n"
               f"Origin: https://{host}\r\nUser-Agent: HomeLabDiscovery/1.0\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {key}\r\n\r\n")
    sock.sendall(request.encode("ascii"))
    head = bytearray()
    while not head.endswith(b"\r\n\r\n"):
        need(len(head) < 8192, "WebSocket headers exceed the bound")
        head.extend(_read(sock, 1))
    lines = head.decode("ascii").split("\r\n")
    need(lines[0].split()[:2] == ["HTTP/1.1", "101"], "WebSocket upgrade was not accepted")
    headers = {}
    for line in lines[1:]:
        if line:
            name, value = line.split(":", 1)
            name = name.lower()
            if name in {"sec-websocket-accept", "upgrade", "connection", "sec-websocket-extensions", "sec-websocket-protocol"}:
                need(name not in headers, "Duplicate WebSocket negotiation header")
                headers[name] = value.strip()
    expected = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
    need(headers.get("sec-websocket-accept") == expected and headers.get("upgrade", "").lower() == "websocket"
         and "upgrade" in [item.strip() for item in headers.get("connection", "").lower().split(",")]
         and "sec-websocket-extensions" not in headers and "sec-websocket-protocol" not in headers,
         "Invalid or unrequested WebSocket negotiation")


def _engine_session(host):
    with _tls_socket(host) as sock:
        _upgrade(sock, host)
        session = None
        for _ in range(8):
            opcode, packet = _frame(sock)
            if opcode == 9:
                _send(sock, 10, packet)
            elif opcode == 1 and packet.startswith(b"0"):
                hello = json.loads(packet[1:])
                need(isinstance(hello, dict), "Malformed Engine.IO greeting")
                session = hello.get("sid")
                need(isinstance(session, str) and 0 < len(session) <= 512, "Invalid Engine.IO session")
                break
            else:
                need(opcode != 8, "Socket closed before Engine.IO greeting")
        need(session is not None, "Engine.IO greeting missing")
        nonce = os.urandom(12)
        _send(sock, 9, nonce)
        pong = False
        for _ in range(8):
            opcode, packet = _frame(sock)
            if opcode == 10 and packet == nonce:
                pong = True
                break
            if opcode == 9:
                _send(sock, 10, packet)
            elif opcode == 1 and packet == b"2":
                _send(sock, 1, b"3")
            need(opcode != 8, "Socket closed before nonce-matched pong")
        need(pong, "WebSocket pong missing")
        _send(sock, 8, struct.pack("!H", 1000))
        return session


def _probe_application(row, local):
    result = {"id": row["id"], "https_verified": False, "root_status": 0, "auth_status": 0,
              "anonymous_boundary_passed": False, "local_origin_responded": None,
              "websocket_upgrade_ping_reconnect": None, "authenticated_session_automated": False}
    try:
        root, _, _ = _http(row["public_url"], "/")
        result.update(https_verified=True, root_status=root)
        status, location, payload = _http(row["public_url"], row["auth_path"], identity=row["auth_mode"] == "null-identity")
        result.update(auth_status=status, anonymous_boundary_passed=_boundary(row, status, location, payload))
    except (OSError, ValueError, TypeError, http.client.HTTPException):
        result["http_error"] = "public-tls-response-or-boundary-failed"
    if local:
        code = remote_access.probe(row["local_url"], hostname=urllib.parse.urlsplit(row["public_url"]).hostname).get("status", 0)
        result["local_origin_responded"] = 200 <= code < 400 or code in {401, 403}
    if row["socket_io"]:
        result["websocket_upgrade_ping_reconnect"] = False
        try:
            host = urllib.parse.urlsplit(row["public_url"]).hostname
            first, second = _engine_session(host), _engine_session(host)
            result["websocket_upgrade_ping_reconnect"] = first != second
        except (OSError, ValueError, TypeError):
            result["websocket_error"] = "upgrade-engine-pong-or-reconnect-failed"
    return result


def run_probes(plan, *, vantage, challenge, source_sha):
    plan = validate_plan(plan)
    _sha(source_sha)
    need(isinstance(challenge, str) and str(uuid.UUID(challenge)) == challenge, "Use a fresh UUID challenge")
    need(vantage in {"server-network", "github-hosted"}, "Unsupported observation vantage")
    provenance = None
    if vantage == "github-hosted":
        need(os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
             and os.environ.get("GITHUB_SERVER_URL") == "https://github.com"
             and os.environ.get("GITHUB_REPOSITORY") == plan["settings"]["repository"]
             and os.environ.get("GITHUB_SHA") == source_sha
             and re.fullmatch(r"[1-9][0-9]*", os.environ.get("GITHUB_RUN_ID", "")), "Hosted-runner provenance missing")
        provenance = {"repository": plan["settings"]["repository"], "run_id": int(os.environ["GITHUB_RUN_ID"]),
                      "runner_environment": "github-hosted"}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        samples = list(pool.map(lambda row: _probe_application(row, vantage == "server-network"), plan["settings"]["applications"]))
    return {"kind": "homelab-access-probe", "contract": CONTRACT, "plan_id": plan["plan_id"],
            "challenge": challenge, "source_sha": source_sha, "vantage": vantage, "provenance": provenance,
            "observed_at": dt.datetime.now(dt.timezone.utc).isoformat(), "samples": samples,
            "credentials_read": False, "application_configuration_changed": False,
            "authenticated_session_automated": False}


def probe_passed(report, *, local=False):
    return bool(report["samples"]) and all(row["https_verified"] is True and 200 <= row["root_status"] < 400
        and row["anonymous_boundary_passed"] is True
        and row["websocket_upgrade_ping_reconnect"] in (None, True)
        and (not local or row["local_origin_responded"] is True) for row in report["samples"])


def _github(path, *, binary=False):
    try:
        result = subprocess.run(["gh", "api", path], check=True, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=60)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("GitHub evidence unavailable; check authenticated CLI access and the selected run") from None
    need(len(result.stdout) <= 2 * 1024 * 1024, "GitHub response exceeds the bounded artifact contract")
    if binary:
        return result.stdout
    value = json.loads(result.stdout)
    need(isinstance(value, dict), "Expected a GitHub metadata object")
    return value


def fetch_external(plan, run_id, *, source_sha):
    plan = validate_plan(plan)
    _sha(source_sha)
    need(type(run_id) is int and run_id > 0, "Expected a GitHub run ID")
    base = "repos/" + plan["settings"]["repository"] + "/actions/"
    metadata = _github(base + f"runs/{run_id}")
    need(metadata.get("head_sha") == source_sha and metadata.get("status") == "completed"
         and metadata.get("conclusion") == "success" and metadata.get("event") == "workflow_dispatch"
         and metadata.get("path") == ".github/workflows/remote-access-acceptance.yml",
         "The external workflow must succeed at the exact reviewed source")
    artifacts = _github(base + f"runs/{run_id}/artifacts")
    candidates = [item for item in artifacts.get("artifacts", [])
                  if item.get("name") == "remote-access-evidence" and item.get("expired") is False]
    need(len(candidates) == 1, "Expected one unexpired reduced-evidence artifact")
    artifact = candidates[0]
    need(type(artifact.get("id")) is int and artifact["id"] > 0, "Invalid artifact identity")
    archive = _github(base + f"artifacts/{artifact['id']}/zip", binary=True)
    digest = "sha256:" + hashlib.sha256(archive).hexdigest()
    need(artifact.get("digest") == digest, "Downloaded artifact digest mismatch")
    need(zipfile.is_zipfile(io.BytesIO(archive)), "Invalid external artifact archive")
    with zipfile.ZipFile(io.BytesIO(archive)) as package:
        need(package.namelist() == ["report.json"], "Unexpected external artifact contents")
        entry = package.getinfo("report.json")
        need(entry.file_size <= MAX_BODY, "Reduced external report is oversized")
        report = json.loads(package.read(entry))
    metadata["verified_artifact"] = {"id": artifact["id"], "archive_digest": digest,
                                     "report_digest": hashlib.sha256(canonical(report).encode()).hexdigest()}
    return report, metadata


def assess(plan, local, external, owner, run_metadata, *, source_sha):
    plan = validate_plan(plan)
    _sha(source_sha)
    expected = {row["id"] for row in plan["settings"]["applications"]}
    for report, vantage in ((local, "server-network"), (external, "github-hosted")):
        need(report.get("kind") == "homelab-access-probe" and report.get("contract") == CONTRACT
             and report.get("plan_id") == plan["plan_id"] and report.get("source_sha") == source_sha
             and report.get("vantage") == vantage, "Probe identity/source/scope mismatch")
        _time(report["observed_at"])
        need(isinstance(report.get("samples"), list) and len(report["samples"]) == len(expected)
             and {row["id"] for row in report["samples"]} == expected, "Probe application coverage mismatch")
        for sample in report["samples"]:
            row = next(row for row in plan["settings"]["applications"] if row["id"] == sample["id"])
            need((row["socket_io"] and type(sample["websocket_upgrade_ping_reconnect"]) is bool)
                 or (not row["socket_io"] and sample["websocket_upgrade_ping_reconnect"] is None), "Socket evidence coverage drift")
        need(report.get("credentials_read") is False and report.get("application_configuration_changed") is False
             and report.get("authenticated_session_automated") is False, "Unexpected probe authentication/mutation claim")
    need(local["challenge"] == external["challenge"] and str(uuid.UUID(local["challenge"])) == local["challenge"], "Challenge mismatch")
    provenance = external["provenance"]
    need(isinstance(provenance, dict) and provenance.get("runner_environment") == "github-hosted"
         and provenance.get("repository") == plan["settings"]["repository"]
         and run_metadata.get("id") == provenance.get("run_id") and run_metadata.get("head_sha") == source_sha
         and run_metadata.get("status") == "completed" and run_metadata.get("conclusion") == "success"
         and run_metadata.get("event") == "workflow_dispatch"
         and run_metadata.get("path") == ".github/workflows/remote-access-acceptance.yml"
         and run_metadata.get("repository", {}).get("full_name") == plan["settings"]["repository"],
         "Verify the completed external workflow through the GitHub API")
    need(run_metadata.get("verified_artifact", {}).get("report_digest")
         == hashlib.sha256(canonical(external).encode()).hexdigest(), "External report no longer matches the fetched artifact")
    keys(owner, {"kind", "plan_id", "challenge", "observed_at", "provenance", "device", "browser_version", "network", "results"}, "Owner client record")
    need(owner["kind"] == "homelab-owner-client-evidence" and owner["plan_id"] == plan["plan_id"]
         and owner["challenge"] == local["challenge"] and owner["provenance"] == "owner-reported"
         and owner["network"] in {"mobile-data", "independent-network"}, "Owner evidence scope/network mismatch")
    _time(owner["observed_at"])
    for name in ("device", "browser_version"):
        need(isinstance(owner[name], str) and 0 < len(owner[name]) <= 120
             and not any(c in owner[name] for c in "\r\n\x00"), "Record the client or explicitly mark its version not recorded")
    required = {row["id"]: row["client_checks"] for row in plan["settings"]["applications"] if row["client_checks"]}
    keys(owner["results"], set(required), "Owner client results")
    for identity, checks in required.items():
        keys(owner["results"][identity], set(checks), "Owner application checks")
        need(all(type(value) is bool for value in owner["results"][identity].values()), "Client results must be explicit booleans")
    accepted = (probe_passed(local, local=True) and probe_passed(external)
                and all(all(checks.values()) for checks in owner["results"].values()))
    return {"kind": "homelab-access-acceptance", "contract": CONTRACT, "plan_id": plan["plan_id"], "source_sha": source_sha,
            "selected_scope_accepted": accepted, "application_count": len(expected),
            "automated_external_workflow_verified": True, "owner_client_provenance": "owner-reported",
            "client_version_recorded": owner["browser_version"] != "not-recorded",
            "all_catalog_applications_certified": False, "optional_vpn_smtp_oauth_activated": False,
            "production_configuration_changed": False}
