"""Opt-in VPN/mail/identity handoff and non-authenticating diagnostics."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import smtplib
import ssl
import urllib.error
import urllib.parse
import urllib.request

from .config import canonical, keys, need
from . import remote_access


CONTRACT = "phase8-optional-integrations-v1"
MAX_DISCOVERY_BYTES = 512 * 1024
PROFILE_FIELDS = {"id", "application_id", "provider", "issuer", "canonical_url",
                  "redirect_uri", "scopes", "client_id_file", "client_secret_file",
                  "callback_confirmed", "pkce_required", "state_required", "nonce_required"}


def _secret_reference(value: object) -> str:
    need(isinstance(value, str) and 0 < len(value) < 512
         and (PurePosixPath(value).is_absolute() or PureWindowsPath(value).is_absolute())
         and len(PurePosixPath(value.replace("\\", "/")).parts) >= 3
         and ".." not in PurePosixPath(value.replace("\\", "/")).parts
         and not any(char in value for char in "$\x00\r\n"),
         "Secret references must be dedicated absolute private paths")
    path = Path(value)
    if path.is_absolute():
        need(not any((parent / ".git").exists() or parent.is_symlink()
                     or (hasattr(parent, "is_junction") and parent.is_junction())
                     for parent in (path, *path.parents)),
             "Secret references must stay outside Git and links/junctions")
    return value


def _https(value: object) -> urllib.parse.SplitResult:
    need(isinstance(value, str) and len(value) <= 2048
         and not any(char in value for char in "\\\x00\r\n")
         and not any(char.isspace() for char in value), "Invalid HTTPS configuration URL")
    parsed = urllib.parse.urlsplit(value)
    need(parsed.scheme == "https" and not parsed.username and not parsed.password
         and not parsed.query and not parsed.fragment and parsed.port in (None, 443),
         "Identity URLs require HTTPS without credentials, query, fragment or custom port")
    remote_access._hostname(parsed.hostname)
    need(".." not in urllib.parse.unquote(parsed.path).split("/"), "Unsafe identity URL path")
    return parsed


def validate_settings(value: object) -> dict:
    keys(value, {"kind", "schema_version", "vpn", "smtp", "oauth"}, "Optional integration settings")
    need(value["kind"] == "homelab-optional-integrations-settings"
         and type(value["schema_version"]) is int and value["schema_version"] == 1,
         "Unsupported optional integration settings")
    vpn = value["vpn"]
    keys(vpn, {"enabled", "provider", "tailnet_hostname", "origin", "funnel", "exit_node",
               "advertise_routes"}, "VPN settings")
    need(type(vpn["enabled"]) is bool and vpn["provider"] == "tailscale", "Unsupported VPN mode")
    need(all(vpn[name] is False for name in ("funnel", "exit_node", "advertise_routes")),
         "This private Serve workflow cannot enable Funnel, exit nodes or subnet advertisements")
    host = remote_access._hostname(vpn["tailnet_hostname"])
    need(host == vpn["tailnet_hostname"] and host.endswith(".ts.net"),
         "Use the actual lowercase device tailnet HTTPS hostname")
    target = remote_access.origin(vpn["origin"])
    need(target["kind"] == "http" and target["scheme"] == "http"
         and target["host"] == "127.0.0.1" and target["path"] == "/",
         "This Serve handoff supports one HTTP IPv4-loopback root only")

    smtp = value["smtp"]
    keys(smtp, {"enabled", "host", "port", "security", "sender", "username_file", "password_file"},
         "SMTP settings")
    need(type(smtp["enabled"]) is bool and smtp["security"] in {"starttls", "implicit-tls"},
         "SMTP requires explicit mandatory TLS or STARTTLS")
    need(remote_access._hostname(smtp["host"]) == smtp["host"], "Use a normalized SMTP server hostname")
    need(type(smtp["port"]) is int and 1 <= smtp["port"] <= 65535, "Invalid SMTP port")
    sender = smtp["sender"]
    need(isinstance(sender, str) and len(sender) <= 254
         and bool(re.fullmatch(r"[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+", sender)),
         "Use a simple sender mailbox without display names or header text")
    remote_access._hostname(sender.rsplit("@", 1)[1])
    need(_secret_reference(smtp["username_file"]) != _secret_reference(smtp["password_file"]),
         "SMTP username and password require distinct private references")

    oauth = value["oauth"]
    keys(oauth, {"enabled", "profiles"}, "OAuth settings")
    need(type(oauth["enabled"]) is bool and isinstance(oauth["profiles"], list)
         and 1 <= len(oauth["profiles"]) <= 8, "Select one to eight optional identity profiles")
    ids = set()
    for row in oauth["profiles"]:
        keys(row, PROFILE_FIELDS, "Identity profile")
        for name in ("id", "application_id"):
            need(isinstance(row[name], str) and bool(re.fullmatch(r"[a-z][a-z0-9-]{0,47}", row[name])),
                 "Invalid identity profile/application ID")
        need(row["id"] not in ids, "Duplicate identity profile")
        ids.add(row["id"])
        need(row["provider"] in {"oidc", "github"}, "Unsupported identity provider")
        canonical_url = _https(row["canonical_url"])
        redirect = _https(row["redirect_uri"])
        need(canonical_url.path in ("", "/") and redirect.path not in ("", "/")
             and (canonical_url.hostname, canonical_url.port or 443)
             == (redirect.hostname, redirect.port or 443),
             "Register an exact callback path on the application's canonical HTTPS origin")
        need(type(row["callback_confirmed"]) is bool
             and (not oauth["enabled"] or row["callback_confirmed"]),
             "Confirm every callback from the installed application before enabling OAuth")
        need(row["state_required"] is True and row["pkce_required"] is True
             and row["nonce_required"] is (row["provider"] == "oidc"),
             "Use state and PKCE S256; OIDC additionally requires nonce validation")
        scopes = row["scopes"]
        allowed = {"openid", "profile", "email"} if row["provider"] == "oidc" else {"read:user", "user:email"}
        need(isinstance(scopes, list) and bool(scopes)
             and all(isinstance(scope, str) and scope in allowed for scope in scopes)
             and len(scopes) == len(set(scopes)), "Only selected identity scopes are supported")
        if row["provider"] == "oidc":
            _https(row["issuer"])
            need(not row["issuer"].endswith("/") and "openid" in scopes,
                 "OIDC requires an exact non-trailing-slash issuer and openid scope")
        else:
            need(row["issuer"] is None, "GitHub user OAuth is not an OIDC issuer")
        need(_secret_reference(row["client_id_file"]) != _secret_reference(row["client_secret_file"]),
             "Client ID and secret require distinct private references")
    return json.loads(canonical(value))


def make_plan(settings: dict) -> dict:
    settings = validate_settings(settings)
    result = {"kind": "homelab-optional-integrations-plan", "contract": CONTRACT,
              "settings": settings, "provider_writes_allowed": False,
              "configuration_applied": False, "credentials_read": False, "mail_submitted": False}
    result["plan_id"] = hashlib.sha256(canonical(result).encode()).hexdigest()
    return result


def validate_plan(value: object) -> dict:
    keys(value, {"kind", "contract", "settings", "provider_writes_allowed", "configuration_applied",
                 "credentials_read", "mail_submitted", "plan_id"}, "Optional integrations plan")
    need(canonical(value) == canonical(make_plan(value["settings"])), "Optional plan drift; recreate the review")
    return value


def summary(plan: dict) -> dict:
    plan = validate_plan(plan)
    return {"kind": "homelab-optional-integrations-summary", "contract": CONTRACT,
            "plan_id": plan["plan_id"], "enabled_features": [name for name in ("vpn", "smtp", "oauth")
                                                            if plan["settings"][name]["enabled"]],
            "provider_writes_allowed": False, "configuration_applied": False,
            "credentials_read": False, "mail_submitted": False}


def handoff(plan: dict) -> dict:
    plan = validate_plan(plan)
    result = {"kind": "homelab-optional-integrations-handoff", "contract": CONTRACT,
              "plan_id": plan["plan_id"], "configuration_applied": False}
    for name in ("vpn", "smtp", "oauth"):
        if plan["settings"][name]["enabled"]:
            result[name] = plan["settings"][name]
    need(len(result) > 4, "Enable a selected feature before rendering its private handoff")
    if "vpn" in result:
        result["vpn_owner_command_arguments"] = ["tailscale", "serve", "--bg", "--https=443",
                                                  result["vpn"]["origin"]]
    if "oauth" in result:
        result["oauth_flow_requirements"] = {"response_type": "code", "pkce_method": "S256",
                                             "application_owns_token_validation": True}
    return result


def _enabled(plan: dict, feature: str) -> dict:
    plan = validate_plan(plan)
    need(plan["settings"][feature]["enabled"], "Enable the selected feature before running diagnostics")
    return plan["settings"][feature]


def vpn_audit(plan: dict) -> dict:
    settings = _enabled(plan, "vpn")
    snapshot = remote_access.tailscale_snapshot()
    expected = remote_access.origin(settings["origin"])
    matches = [row for row in snapshot.get("routes", [])
               if row["listener"] == settings["tailnet_hostname"] + ":443" and row["path"] == "/"
               and row["mode"] == "proxy" and row["origin"] == expected]
    # Host-header matching matters when Serve forwards into a virtual-host proxy.
    origin = remote_access.probe(settings["origin"], hostname=settings["tailnet_hostname"])
    code = origin.get("status", 0)
    return {"kind": "homelab-optional-vpn-audit", "contract": CONTRACT, "plan_id": plan["plan_id"],
            "vpn_online": snapshot.get("backend_state") == "Running" and snapshot.get("self_online") is True,
            "serve_configured": snapshot.get("serve_configured", False),
            "serve_route_matches": len(matches) == 1,
            "funnel_disabled": snapshot.get("funnel_enabled") is False,
            "origin_http_status": code, "origin_responded": 200 <= code < 400 or code in {401, 403},
            "acl_verified": False, "remote_device_verified": False,
            "exit_node_policy_verified": False, "subnet_policy_verified": False,
            "configuration_applied": False}


def smtp_probe(plan: dict) -> dict:
    settings = _enabled(plan, "smtp")
    result = {"kind": "homelab-optional-smtp-probe", "contract": CONTRACT, "plan_id": plan["plan_id"],
              "smtp_tls_established": False, "smtp_authenticated": False, "credentials_read": False,
              "mail_submitted": False, "delivery_verified": False, "configuration_applied": False}
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        if settings["security"] == "implicit-tls":
            client = smtplib.SMTP_SSL(settings["host"], settings["port"], local_hostname="localhost",
                                      timeout=8, context=context)
        else:
            client = smtplib.SMTP(settings["host"], settings["port"], local_hostname="localhost", timeout=8)
        with client:
            need(client.ehlo()[0] == 250, "SMTP greeting was not accepted")
            if settings["security"] == "starttls":
                need(client.has_extn("starttls"), "SMTP STARTTLS is unavailable; plaintext fallback is forbidden")
                client.starttls(context=context)
                need(client.ehlo()[0] == 250, "SMTP TLS greeting was not accepted")
            result["smtp_tls_established"] = True
    except (OSError, ValueError, smtplib.SMTPException):
        result["error"] = "connection-greeting-or-tls-failed"
    return result


def oauth_check(plan: dict, profile_id: str) -> dict:
    settings = _enabled(plan, "oauth")
    rows = [row for row in settings["profiles"] if row["id"] == profile_id]
    need(len(rows) == 1, "Select one configured identity profile")
    profile = rows[0]
    result = {"kind": "homelab-optional-oauth-check", "contract": CONTRACT, "plan_id": plan["plan_id"],
              "oidc_metadata_checked": False, "github_metadata_offline": False,
              "authorization_code_supported": False, "pkce_s256_advertised": False,
              "credentials_read": False, "authenticated_login_verified": False,
              "configuration_applied": False}
    if profile["provider"] == "github":
        return {**result, "github_metadata_offline": True, "authorization_code_supported": True,
                "pkce_s256_advertised": True,
                "authorization_endpoint": "https://github.com/login/oauth/authorize",
                "token_endpoint": "https://github.com/login/oauth/access_token"}
    request = urllib.request.Request(profile["issuer"] + "/.well-known/openid-configuration",
                                     headers={"User-Agent": "HomeLabIdentityCheck/1.0", "Accept": "application/json"})
    try:
        with remote_access._opener().open(request, timeout=8) as response:
            need(response.code == 200, "OIDC metadata endpoint unavailable")
            raw = response.read(MAX_DISCOVERY_BYTES + 1)
        need(len(raw) <= MAX_DISCOVERY_BYTES, "OIDC metadata exceeds the bounded read")
        metadata = json.loads(raw)
        need(isinstance(metadata, dict) and metadata.get("issuer") == profile["issuer"],
             "OIDC issuer does not exactly match the configured issuer")
        for key in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
            _https(metadata.get(key))
        response_types = metadata.get("response_types_supported")
        methods = metadata.get("code_challenge_methods_supported", [])
        need(isinstance(response_types, list) and all(isinstance(item, str) for item in response_types)
             and "code" in response_types, "Provider does not advertise a valid code-flow list")
        need(isinstance(methods, list) and all(isinstance(item, str) for item in methods),
             "Malformed provider PKCE metadata")
        return {**result, "oidc_metadata_checked": True, "authorization_code_supported": True,
                "pkce_s256_advertised": "S256" in methods,
                **{key: metadata[key] for key in ("issuer", "authorization_endpoint", "token_endpoint", "jwks_uri")}}
    except (OSError, ValueError, TypeError, urllib.error.URLError):
        return {**result, "error": "discovery-or-issuer-validation-failed"}


def public_result(result: dict) -> dict:
    fields = {"kind", "contract", "plan_id", "configuration_applied", "credentials_read",
              "vpn_online", "serve_configured", "serve_route_matches", "funnel_disabled",
              "origin_http_status", "origin_responded", "acl_verified", "remote_device_verified",
              "exit_node_policy_verified", "subnet_policy_verified", "smtp_tls_established",
              "smtp_authenticated", "mail_submitted", "delivery_verified", "oidc_metadata_checked",
              "github_metadata_offline", "authorization_code_supported", "pkce_s256_advertised",
              "authenticated_login_verified", "error"}
    return {key: value for key, value in result.items() if key in fields}
