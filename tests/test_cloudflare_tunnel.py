"""Optional connector settings, rendering, drift and private-output boundaries."""
import contextlib
import copy
import io
import json
import unittest
from unittest import mock

from homelab import cloudflare_tunnel as module, remote_access
from homelab.cli import main
from homelab.config import ConfigError, load_json


def settings(mode="native", *, enabled=True):
    name = "native" if mode == "native" else "compose"
    value = load_json(module.ROOT / f"modules/cloudflare-tunnel/{name}.settings.example.json")
    value["enabled"] = enabled
    return value


def observed(value):
    return {**remote_access.reduce_config({"version": 1, "config": module.ingress(value)}),
            "readiness": {"status": 200}}


class CloudflareTunnelTests(unittest.TestCase):
    def test_examples_are_disabled_and_no_execution_is_allowed(self):
        for mode in ("native", "compose"):
            plan = module.make_plan(settings(mode, enabled=False))
            self.assertFalse(plan["settings"]["enabled"])
            self.assertFalse(plan["activation_performed"])
            self.assertFalse(plan["provider_writes_allowed"])
            with self.assertRaises(ConfigError):
                module.compose(plan)

    def test_plan_is_deterministic_and_does_not_mutate_settings(self):
        value = settings()
        before = copy.deepcopy(value)
        first = module.make_plan(value)
        self.assertEqual(first, module.make_plan(value))
        self.assertEqual(value, before)
        first["settings"]["routes"][0]["hostname"] = "changed.example.com"
        self.assertEqual(value, before)

    def test_unknown_keys_and_invalid_boolean_types_are_refused(self):
        for edit in ({"token": "DO_NOT_EXPORT"}, {"enabled": 1}, {"schema_version": True}):
            value = {**settings(), **edit}
            with self.assertRaises(ConfigError):
                module.validate_settings(value)

    def test_unsafe_origins_and_credentials_are_refused(self):
        for url in ("http://" + "user:password@localhost/", "http://localhost:0",
                    "http://localhost/?token=DO_NOT_EXPORT", "tcp://localhost:5432",
                    "http://192.0.2.1:8080", "http://localhost:8080/subpath"):
            value = settings()
            value["routes"][0]["origin"] = url
            with self.subTest(url=url), self.assertRaises(ConfigError):
                module.validate_settings(value)

    def test_public_admin_requires_explicit_acknowledgement_and_application_auth(self):
        value = settings()
        row = value["routes"][0]
        row["audience"] = "admin"
        with self.assertRaises(ConfigError):
            module.validate_settings(value)
        row["admin_public_access_acknowledged"] = True
        module.validate_settings(value)
        row["authentication"] = "none"
        with self.assertRaises(ConfigError):
            module.validate_settings(value)

    def test_unauthenticated_status_requires_a_deliberate_path_rule(self):
        value = settings()
        row = value["routes"][0]
        row.update(audience="public-status", authentication="none")
        with self.assertRaises(ConfigError):
            module.validate_settings(value)
        row["path"] = "^/status(?:/.*)?$"
        module.validate_settings(value)

    def test_duplicates_wildcards_and_shadowed_paths_are_refused(self):
        value = settings()
        value["routes"].append({**value["routes"][0], "id": "specific", "path": "^/status"})
        with self.assertRaises(ConfigError):
            module.validate_settings(value)
        value["routes"].reverse()
        module.validate_settings(value)
        value["routes"][0]["hostname"] = "*.example.com"
        with self.assertRaises(ConfigError):
            module.validate_settings(value)

    def test_plan_tampering_cannot_add_provider_writes_or_loosen_tls(self):
        for key, value in (("provider_writes_allowed", True), ("activation_performed", True),
                           ("connector_image", "cloudflare/cloudflared:latest")):
            plan = module.make_plan(settings())
            plan[key] = value
            with self.assertRaises(ConfigError):
                module.validate_plan(plan)
        plan = module.make_plan(settings())
        plan["dashboard_handoff"]["ingress"][0]["originRequest"]["noTLSVerify"] = True
        with self.assertRaises(ConfigError):
            module.validate_plan(plan)

    def test_compose_is_profile_gated_pinned_and_has_no_host_control_or_ports(self):
        result = module.compose(module.make_plan(settings("compose")))
        app = result["services"]["cloudflared"]
        self.assertRegex(app["image"], r"^cloudflare/cloudflared:2026\.11\.2@sha256:[0-9a-f]{64}$")
        self.assertEqual(app["profiles"], ["public-access"])
        self.assertEqual(app["user"], "65532:65532")
        self.assertTrue(app["read_only"])
        self.assertNotIn("ports", app)
        self.assertNotIn("volumes", app)
        self.assertNotIn("environment", app)
        self.assertNotIn("network_mode", app)
        self.assertIn("--token-file", app["command"])
        self.assertNotIn("--token", app["command"])
        self.assertIn("127.0.0.1:20241", app["command"])
        self.assertTrue(result["networks"]["origin0"]["external"])
        self.assertEqual(app["secrets"], ["tunnel_token"])

    def test_compose_cannot_reuse_native_localhost_or_host_gateway_assumptions(self):
        for url in ("http://localhost:3010", "http://127.0.0.1:3010",
                    "http://host.docker.internal:3010", "http://192.0.2.1:3010"):
            value = settings("compose")
            value["routes"][0]["origin"] = url
            with self.assertRaises(ConfigError):
                module.validate_settings(value)
        value = settings("compose")
        value["docker_networks"] = []
        with self.assertRaises(ConfigError):
            module.validate_settings(value)

    def test_token_file_reference_is_not_a_value_and_is_not_read(self):
        value = settings("compose")
        value["token_file"] = "/private/missing/synthetic-token"
        with mock.patch.object(module.Path, "read_text", side_effect=AssertionError("No credential reads")):
            module.validate_settings(value)
        for path in ("relative-token", "/private/${TOKEN}", "/private/../token"):
            value["token_file"] = path
            with self.assertRaises(ConfigError):
                module.validate_settings(value)

    def test_ingress_preserves_order_host_header_tls_name_and_404(self):
        value = settings()
        row = value["routes"][0]
        row.update(origin="https://127.0.0.1:8443", http_host_header="notes.example.com",
                   origin_server_name="notes.example.com")
        result = module.ingress(value)
        self.assertEqual(result["ingress"][-1], {"service": "http_status:404"})
        self.assertEqual(result["ingress"][0]["originRequest"], {
            "noTLSVerify": False, "httpHostHeader": "notes.example.com",
            "originServerName": "notes.example.com"})

    def test_selected_verification_preserves_unrelated_routes_and_never_certifies_access(self):
        value = settings()
        snapshot = observed(value)
        extra = {**copy.deepcopy(snapshot["routes"][0]), "hostname": "unrelated.example.com", "index": 1}
        snapshot["routes"].insert(1, extra)
        before = copy.deepcopy(snapshot)
        result = module.verify_selected(module.make_plan(value), snapshot)
        self.assertTrue(result["selected_configuration_matches"])
        self.assertFalse(result["public_access_accepted"])
        self.assertFalse(result["access_policy_verified"])
        self.assertEqual(snapshot, before)

    def test_tls_drift_missing_fallback_duplicate_and_not_ready_fail_verification(self):
        value = settings()
        value["routes"][0].update(origin="https://127.0.0.1:8443",
                                   origin_server_name="notes.example.com")
        plan = module.make_plan(value)
        for change in ("origin_server_name", "origin_tls_verification_disabled", "fallback", "duplicate", "ready"):
            snapshot = observed(value)
            if change == "fallback":
                snapshot["final_404_catch_all"] = False
            elif change == "ready":
                snapshot["readiness"]["status"] = 503
            elif change == "duplicate":
                snapshot["routes"].insert(0, copy.deepcopy(snapshot["routes"][0]))
            else:
                snapshot["routes"][0][change] = True if change.endswith("disabled") else "other.example.com"
            self.assertFalse(module.verify_selected(plan, snapshot)["selected_configuration_matches"])

    def test_failed_or_regex_origin_is_not_accepted_and_compose_cannot_probe_from_host(self):
        plan = module.make_plan(settings())
        with mock.patch.object(remote_access, "probe", return_value={"checked": True, "status": 503}):
            result = module.check_origins(plan)
            self.assertFalse(result["all_origins_responded"])
        value = settings()
        value["routes"][0]["path"] = "^/glances"
        with mock.patch.object(remote_access, "probe") as request:
            self.assertFalse(module.check_origins(module.make_plan(value))["all_origins_responded"])
            request.assert_not_called()
        with self.assertRaises(ConfigError):
            module.check_origins(module.make_plan(settings("compose")))

    def test_disabled_verification_cannot_query_or_claim_success(self):
        with self.assertRaises(ConfigError):
            module.verify_selected(module.make_plan(settings(enabled=False)), observed(settings()))
        plan = module.make_plan(settings(enabled=False))
        with mock.patch("homelab.cli.load_json", return_value=plan), \
             mock.patch.object(remote_access, "read_tunnel") as request, \
             contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["cloudflare-tunnel", "verify", "--plan", "fixture.json",
                                   "--output", "fixture-output.json"]), 2)
            request.assert_not_called()

    def test_tls_server_name_override_is_left_for_an_actual_connector_test(self):
        value = settings()
        value["routes"][0].update(origin="https://127.0.0.1:8443",
                                   origin_server_name="notes.example.com")
        with mock.patch.object(remote_access, "probe") as request:
            result = module.check_origins(module.make_plan(value))
        self.assertFalse(result["all_origins_responded"])
        self.assertEqual(result["routes"][0]["reason"],
                         "origin-server-name-needs-connector-tls-test")
        request.assert_not_called()

    def test_console_contains_no_hostname_or_private_secret_path(self):
        plan = module.make_plan(settings("compose"))
        result = module.summary(plan)
        text = json.dumps(result)
        self.assertNotIn("example.com", text)
        self.assertNotIn("/private/", text)
        stdout = io.StringIO()
        with mock.patch("homelab.cli.load_json", return_value=settings("compose")), \
             contextlib.redirect_stdout(stdout):
            self.assertEqual(main(["cloudflare-tunnel", "validate", "--settings", "fixture.json"]), 0)
        self.assertNotIn("example.com", stdout.getvalue())
        self.assertNotIn("/private/", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
