"""Opt-in, private-reference and non-authenticating transport boundaries."""
import contextlib
import copy
import io
import json
import ssl
import unittest
from unittest import mock

from homelab import optional_integrations as module, remote_access
from homelab.cli import main
from homelab.config import ConfigError, ROOT, load_json


def settings(*features):
    value = load_json(ROOT / "modules/optional-integrations/settings.example.json")
    for feature in features:
        value[feature]["enabled"] = True
    if "oauth" in features:
        for profile in value["oauth"]["profiles"]:
            profile["callback_confirmed"] = True
    return value


def smtp_client():
    client = mock.MagicMock()
    client.__enter__.return_value = client
    client.ehlo.return_value = (250, b"synthetic capability text")
    client.has_extn.return_value = True
    return client


def discovery():
    return {"issuer": "https://accounts.google.com",
            "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
            "token_endpoint": "https://oauth2.googleapis.com/token",
            "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
            "response_types_supported": ["code"], "code_challenge_methods_supported": ["S256"],
            "unrelated_private_value": "DO_NOT_EXPORT"}


class OptionalIntegrationTests(unittest.TestCase):
    def test_defaults_disabled_and_plan_deterministic_without_mutation(self):
        value = settings()
        before = copy.deepcopy(value)
        plan = module.make_plan(value)
        self.assertEqual(plan, module.make_plan(value))
        self.assertEqual(before, value)
        self.assertEqual(module.summary(plan)["enabled_features"], [])
        self.assertFalse(plan["configuration_applied"])
        self.assertFalse(plan["mail_submitted"])
        with self.assertRaises(ConfigError):
            module.handoff(plan)

    def test_all_disabled_diagnostics_stop_before_network_or_daemon_queries(self):
        plan = module.make_plan(settings())
        with mock.patch.object(remote_access, "tailscale_snapshot") as vpn, \
             mock.patch.object(module.smtplib, "SMTP") as smtp, \
             mock.patch.object(remote_access, "_opener") as web:
            for function, args in ((module.vpn_audit, (plan,)), (module.smtp_probe, (plan,)),
                                   (module.oauth_check, (plan, "notes-oidc"))):
                with self.assertRaises(ConfigError):
                    function(*args)
            vpn.assert_not_called()
            smtp.assert_not_called()
            web.assert_not_called()

    def test_inline_secrets_unsafe_refs_and_type_drift_are_refused(self):
        for feature, changes in (("smtp", {"password": "DO_NOT_EXPORT"}),
                                 ("smtp", {"enabled": 1}), ("vpn", {"enabled": 0})):
            value = settings()
            value[feature].update(changes)
            with self.assertRaises(ConfigError):
                module.validate_settings(value)
        for reference in ("relative", "/private/../secret", "/private/${SECRET}"):
            value = settings()
            value["smtp"]["password_file"] = reference
            with self.assertRaises(ConfigError):
                module.validate_settings(value)

    def test_credentials_are_references_not_file_reads(self):
        value = settings("smtp", "oauth")
        with mock.patch.object(module.Path, "read_text", side_effect=AssertionError("No credential reads")):
            module.make_plan(value)

    def test_vpn_does_not_allow_funnel_exit_nodes_subnets_or_arbitrary_origins(self):
        for field in ("funnel", "exit_node", "advertise_routes"):
            value = settings("vpn")
            value["vpn"][field] = True
            with self.assertRaises(ConfigError):
                module.validate_settings(value)
        for origin in ("http://192.0.2.1:80", "https+insecure://localhost:443",
                       "http://127.0.0.1:80/path", "http://localhost:80"):
            value = settings("vpn")
            value["vpn"]["origin"] = origin
            with self.assertRaises(ConfigError):
                module.validate_settings(value)

    def test_vpn_matching_keeps_acl_and_remote_device_unverified(self):
        value = settings("vpn")
        vpn = value["vpn"]
        snapshot = {"backend_state": "Running", "self_online": True, "serve_configured": True,
                    "funnel_enabled": False, "routes": [{"listener": vpn["tailnet_hostname"] + ":443",
                    "path": "/", "mode": "proxy", "origin": remote_access.origin(vpn["origin"])}]}
        with mock.patch.object(remote_access, "tailscale_snapshot", return_value=snapshot), \
             mock.patch.object(remote_access, "probe", return_value={"status": 200}) as probe:
            result = module.vpn_audit(module.make_plan(value))
        self.assertTrue(result["serve_route_matches"])
        self.assertTrue(result["funnel_disabled"])
        self.assertFalse(result["acl_verified"])
        self.assertFalse(result["remote_device_verified"])
        probe.assert_called_once_with(vpn["origin"], hostname=vpn["tailnet_hostname"])

    def test_vpn_unmatched_virtual_host_is_not_accepted_as_a_healthy_origin(self):
        with mock.patch.object(remote_access, "tailscale_snapshot", return_value={}), \
             mock.patch.object(remote_access, "probe", return_value={"status": 503}):
            result = module.vpn_audit(module.make_plan(settings("vpn")))
        self.assertFalse(result["origin_responded"])
        self.assertFalse(result["funnel_disabled"])

    def test_smtp_starttls_is_mandatory_and_never_authenticates_or_sends(self):
        client = smtp_client()
        with mock.patch.object(module.smtplib, "SMTP", return_value=client) as connect:
            result = module.smtp_probe(module.make_plan(settings("smtp")))
        self.assertTrue(result["smtp_tls_established"])
        context = client.starttls.call_args.kwargs["context"]
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertGreaterEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        self.assertEqual(connect.call_args.kwargs["local_hostname"], "localhost")
        self.assertEqual(client.ehlo.call_count, 2)
        client.login.assert_not_called()
        client.sendmail.assert_not_called()
        client.send_message.assert_not_called()
        self.assertFalse(result["credentials_read"])
        self.assertFalse(result["mail_submitted"])

    def test_smtp_no_starttls_or_bad_greeting_fails_without_plaintext_fallback(self):
        for good_greeting in (True, False):
            client = smtp_client()
            client.has_extn.return_value = False
            if not good_greeting:
                client.ehlo.return_value = (550, b"DO_NOT_EXPORT")
            with mock.patch.object(module.smtplib, "SMTP", return_value=client):
                result = module.smtp_probe(module.make_plan(settings("smtp")))
            self.assertFalse(result["smtp_tls_established"])
            client.starttls.assert_not_called()
            client.login.assert_not_called()
            self.assertNotIn("DO_NOT_EXPORT", json.dumps(result))

    def test_smtp_implicit_tls_and_transport_failure_are_distinct_from_delivery(self):
        value = settings("smtp")
        value["smtp"].update(security="implicit-tls", port=465)
        client = smtp_client()
        with mock.patch.object(module.smtplib, "SMTP_SSL", return_value=client):
            result = module.smtp_probe(module.make_plan(value))
        self.assertTrue(result["smtp_tls_established"])
        self.assertFalse(result["delivery_verified"])
        client.starttls.assert_not_called()
        with mock.patch.object(module.smtplib, "SMTP_SSL", side_effect=OSError("DO_NOT_EXPORT")):
            result = module.smtp_probe(module.make_plan(value))
        self.assertFalse(result["smtp_tls_established"])
        self.assertNotIn("DO_NOT_EXPORT", json.dumps(result))

    def test_smtp_rejects_plaintext_header_injection_and_boolean_port(self):
        for change in ({"security": "plain"}, {"sender": "owner@example.com\r\nBcc: victim@example.com"},
                       {"port": True}):
            value = settings("smtp")
            value["smtp"].update(change)
            with self.assertRaises(ConfigError):
                module.validate_settings(value)

    def test_oauth_requires_real_callback_confirmation_same_origin_and_identity_scopes(self):
        value = settings()
        value["oauth"]["enabled"] = True
        with self.assertRaises(ConfigError):
            module.validate_settings(value)
        for edit in ({"redirect_uri": "https://other.example.com/callback"},
                     {"redirect_uri": "http://notes.example.com/callback"},
                     {"redirect_uri": "https://notes.example.com/callback?token=private"},
                     {"redirect_uri": "https://notes.example.com/%2e%2e/callback"},
                     {"scopes": ["openid", "repo"]}, {"pkce_required": False}, {"state_required": False}):
            value = settings("oauth")
            value["oauth"]["profiles"][0].update(edit)
            with self.assertRaises(ConfigError):
                module.validate_settings(value)

    def test_github_profile_has_no_oidc_issuer_or_repository_scopes(self):
        plan = module.make_plan(settings("oauth"))
        with mock.patch.object(remote_access, "_opener") as network:
            result = module.oauth_check(plan, "portal-github")
            network.assert_not_called()
        self.assertTrue(result["github_metadata_offline"])
        self.assertFalse(result["authenticated_login_verified"])
        value = settings("oauth")
        value["oauth"]["profiles"][1]["issuer"] = "https://token.actions.githubusercontent.com"
        with self.assertRaises(ConfigError):
            module.validate_settings(value)

    def test_oidc_discovery_is_bounded_and_does_not_fetch_returned_endpoints(self):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.code = 200
        response.read.return_value = json.dumps(discovery()).encode()
        opener = mock.MagicMock()
        opener.open.return_value = response
        with mock.patch.object(remote_access, "_opener", return_value=opener):
            result = module.oauth_check(module.make_plan(settings("oauth")), "notes-oidc")
        self.assertTrue(result["oidc_metadata_checked"])
        self.assertFalse(result["authenticated_login_verified"])
        self.assertEqual(opener.open.call_count, 1)
        self.assertEqual(opener.open.call_args.args[0].full_url,
                         "https://accounts.google.com/.well-known/openid-configuration")
        response.read.assert_called_once_with(module.MAX_DISCOVERY_BYTES + 1)
        self.assertNotIn("DO_NOT_EXPORT", json.dumps(result))

    def test_oidc_wrong_issuer_unsafe_endpoint_and_oversize_metadata_fail(self):
        for kind in ("issuer", "endpoint", "size", "response-types", "pkce-types"):
            data = discovery()
            if kind == "issuer":
                data["issuer"] = "https://other.example.com"
            elif kind == "endpoint":
                data["token_endpoint"] = "http://insecure.example.com/token"
            elif kind == "response-types":
                data["response_types_supported"] = "code"
            elif kind == "pkce-types":
                data["code_challenge_methods_supported"] = "S256"
            response = mock.MagicMock()
            response.__enter__.return_value = response
            response.code = 200
            response.read.return_value = (b"x" * (module.MAX_DISCOVERY_BYTES + 1)
                                          if kind == "size" else json.dumps(data).encode())
            with mock.patch.object(remote_access, "_opener") as opener:
                opener.return_value.open.return_value = response
                result = module.oauth_check(module.make_plan(settings("oauth")), "notes-oidc")
            self.assertFalse(result["oidc_metadata_checked"])

    def test_handoff_contains_only_selected_features_and_plan_tampering_is_refused(self):
        plan = module.make_plan(settings("smtp"))
        result = module.handoff(plan)
        self.assertIn("smtp", result)
        self.assertNotIn("vpn", result)
        self.assertNotIn("oauth", result)
        plan["mail_submitted"] = True
        with self.assertRaises(ConfigError):
            module.validate_plan(plan)

    def test_cli_requires_advertised_s256_without_claiming_login_success(self):
        plan = module.make_plan(settings("oauth"))
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.code = 200
        data = discovery()
        data.pop("code_challenge_methods_supported")
        response.read.return_value = json.dumps(data).encode()
        stdout = io.StringIO()
        with mock.patch("homelab.cli.load_json", return_value=plan), \
             mock.patch("homelab.cli.write_private") as write, \
             mock.patch.object(remote_access, "_opener") as opener, contextlib.redirect_stdout(stdout):
            opener.return_value.open.return_value = response
            self.assertEqual(main(["optional-integrations", "oauth-check", "--plan", "fixture.json",
                                   "--profile", "notes-oidc", "--output", "result.json"]), 2)
        result = write.call_args.args[1]
        self.assertTrue(result["oidc_metadata_checked"])
        self.assertFalse(result["pkce_s256_advertised"])
        self.assertFalse(result["authenticated_login_verified"])

    def test_console_results_remove_mailboxes_paths_issuers_and_endpoints(self):
        plan = module.make_plan(settings("smtp", "oauth"))
        text = json.dumps(module.summary(plan))
        self.assertNotIn("owner@example.com", text)
        self.assertNotIn("/private/", text)
        result = module.public_result({"kind": "fixture", "issuer": "DO_NOT_EXPORT",
                                       "token_endpoint": "DO_NOT_EXPORT", "oidc_metadata_checked": True})
        self.assertNotIn("DO_NOT_EXPORT", json.dumps(result))
        stdout = io.StringIO()
        with mock.patch("homelab.cli.load_json", return_value=settings()), contextlib.redirect_stdout(stdout):
            self.assertEqual(main(["optional-integrations", "validate", "--settings", "fixture.json"]), 0)
        self.assertNotIn("example.com", stdout.getvalue())
        self.assertNotIn("/private/", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
