"""Network boundaries, route correlation and private-output regression checks."""
import contextlib
import io
import json
import unittest
from unittest import mock

from homelab import remote_access as module
from homelab.cli import main
from homelab.config import ConfigError


def configuration():
    return {"version": 7, "config": {"originRequest": {"noTLSVerify": False}, "ingress": [
        {"hostname": "dash.example.test", "path": "^/glances(?:/.*)?$",
         "service": "http://localhost:61208", "originRequest": {"token": "DO_NOT_EXPORT"}},
        {"hostname": "deploy.example.test", "service": "http://localhost:80"},
        {"service": "http_status:404"}], "unrelated_secret": "DO_NOT_EXPORT"}}


class RemoteAccessTests(unittest.TestCase):
    def test_config_preserves_order_path_and_fallback_but_drops_unknown_values(self):
        result = module.reduce_config(configuration())
        self.assertEqual(result["routes"][0]["path_regex"], "^/glances(?:/.*)?$")
        self.assertEqual(result["routes"][1]["origin"]["port"], 80)
        self.assertTrue(result["final_404_catch_all"])
        self.assertNotIn("DO_NOT_EXPORT", json.dumps(result))

    def test_missing_catch_all_and_non_404_fallback_are_not_accepted(self):
        value = configuration()
        value["config"]["ingress"].pop()
        self.assertFalse(module.reduce_config(value)["final_404_catch_all"])
        value["config"]["ingress"].append({"service": "http_status:200"})
        self.assertFalse(module.reduce_config(value)["final_404_catch_all"])

    def test_unsafe_hostnames_credentials_and_origin_queries_are_refused(self):
        for host in ("127.0.0.1", "example.test/private", "x\r\nHost: bad", "localhost"):
            with self.subTest(host=host), self.assertRaises(ConfigError):
                value = configuration()
                value["config"]["ingress"][0]["hostname"] = host
                module.reduce_config(value)
        for url in ("http://" + "user:password@localhost/", "http://localhost/?token=private",
                    "http://localhost/#private", "http://localhost:99999/", "http://localhost:0/"):
            with self.subTest(url=url), self.assertRaises(ConfigError):
                module.origin(url)

    def test_origin_probe_never_dials_nonloopback_or_unknown_regex_paths(self):
        row = module.reduce_config(configuration())["routes"][1]
        row["origin"] = module.origin("http://192.0.2.1:8080")
        with mock.patch.object(module, "probe") as request:
            result = module.route_probes(row, origins=True, public=False)
            self.assertFalse(result["origin"]["checked"])
            request.assert_not_called()
            row = module.reduce_config(configuration())["routes"][0]
            result = module.route_probes(row, origins=True, public=True)
            self.assertEqual(result["reason"], "path-regex-needs-explicit-client-test")
            request.assert_not_called()

    def test_origin_probe_sends_ingress_host_to_proxy_and_public_is_opt_in(self):
        row = module.reduce_config(configuration())["routes"][1]
        with mock.patch.object(module, "probe", return_value={"status": 200}) as request:
            module.route_probes(row, origins=True, public=False)
            request.assert_called_once_with("http://localhost:80/", hostname="deploy.example.test")
            request.reset_mock()
            module.route_probes(row, origins=False, public=True)
            request.assert_called_once_with("https://deploy.example.test/")

    def test_port_correlation_distinguishes_tcp_and_local_bindings(self):
        row = module.reduce_config(configuration())["routes"][1]
        containers = [{"name": "proxy", "service": "proxy", "project": "example",
                       "bindings": [{"host_ip": "0.0.0.0", "host_port": 80,
                                     "container_port": "80/tcp", "all_interfaces": True}]}]
        result = module.correlate(row, containers, {"listeners": []})
        self.assertEqual(result["status"], "matched-port")
        containers[0]["bindings"][0]["container_port"] = "80/udp"
        self.assertEqual(module.correlate(row, containers, {"listeners": []})["status"],
                         "no-observed-listener")

    def test_opener_rejects_redirects_and_ignores_proxy_environment(self):
        opener = module._opener()
        self.assertTrue(any(isinstance(handler, module.NoRedirect) for handler in opener.handlers))
        self.assertFalse(any(isinstance(handler, module.urllib.request.ProxyHandler)
                             and handler.proxies for handler in opener.handlers))
        self.assertIsNone(module.NoRedirect().redirect_request(None, None, 302, "", {},
                                                              "http://127.0.0.1/"))

    def test_probe_drops_cookie_redirect_query_and_body(self):
        response = mock.MagicMock()
        response.headers = {"Location": "https://login.cloudflareaccess.com/?token=DO_NOT_EXPORT",
                            "Set-Cookie": "secret=DO_NOT_EXPORT"}
        with mock.patch.object(module, "_request", return_value=(response, {"status": 302,
                                                                           "tls_verified": True})):
            result = module.probe("https://deploy.example.test/")
        self.assertEqual(result["redirect"], "access-login")
        self.assertNotIn("DO_NOT_EXPORT", json.dumps(result))
        response.read.assert_not_called()

    def test_config_reader_is_bounded_and_uses_only_loopback(self):
        response = mock.MagicMock()
        response.read.return_value = json.dumps(configuration()).encode()
        with mock.patch.object(module, "_request", return_value=(response, {"status": 200})) as request:
            with mock.patch.object(module, "probe", return_value={"status": 200}):
                module.read_tunnel(20241)
        request.assert_called_once_with("http://127.0.0.1:20241/config")
        response.read.assert_called_once_with(module.MAX_CONFIG_BYTES + 1)
        with self.assertRaises(ConfigError):
            module.read_tunnel(True)

    def test_audit_is_nonmutating_and_console_summary_hides_private_identifiers(self):
        native = {"status": "checked", "services": [], "listeners": [], "firewall_profiles": []}
        tunnel = {**module.reduce_config(configuration()), "readiness": {"status": 200}}
        with mock.patch.object(module, "local_runtime", return_value={"context": "fixture"}), \
             mock.patch.object(module, "docker_snapshot", side_effect=[[], []]), \
             mock.patch.object(module, "read_tunnel", return_value=tunnel), \
             mock.patch.object(module, "host_snapshot", return_value=native), \
             mock.patch.object(module, "tailscale_snapshot", return_value={"status": "checked"}), \
             mock.patch.object(module, "probe") as request:
            report = module.audit()
            request.assert_not_called()
        self.assertTrue(report["container_lifecycle_unchanged"])
        self.assertFalse(report["production_ready"])
        result = module.summary(report)
        self.assertEqual(result["route_count"], 2)
        self.assertEqual(result["hostname_count"], 2)
        self.assertNotIn("example.test", json.dumps(result))
        with mock.patch.object(module, "audit", return_value=report), \
             mock.patch("homelab.cli.write_private") as write:
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(main(["remote-access", "audit", "--output", "private.json"]), 0)
            self.assertNotIn("example.test", stdout.getvalue())
            write.assert_called_once()

    def test_snapshot_requests_only_network_and_lifecycle_fields(self):
        fixture = {"name": "/fixture", "state": "running", "started_at": "2026-12-01",
                   "restart_count": 0, "project": "example", "service": "web",
                   "ports": {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "18080"}]}}
        with mock.patch.object(module, "docker", side_effect=["id", json.dumps(fixture)]) as command:
            result = module.docker_snapshot({"context": "fixture"})
        self.assertEqual(command.call_args.args[0][:3], ["inspect", "--format", module.INSPECT])
        self.assertNotIn(".Config.Env", module.INSPECT)
        self.assertFalse(result[0]["bindings"][0]["all_interfaces"])

    def test_absent_tailscale_serve_settings_are_not_treated_as_public_access(self):
        with mock.patch.object(module.shutil, "which", return_value="tailscale"), \
             mock.patch.object(module, "_run", side_effect=[
                 json.dumps({"BackendState": "NeedsLogin", "Self": None}),
                 json.dumps({"Web": None, "AllowFunnel": None})]):
            result = module.tailscale_snapshot()
        self.assertFalse(result["serve_configured"])
        self.assertFalse(result["funnel_enabled"])
        self.assertIsNone(result["self_online"])

    def test_tailscale_routes_do_not_retain_peer_identities_or_file_contents(self):
        status = {"BackendState": "Running", "Self": {"Online": True, "ID": "DO_NOT_EXPORT"},
                  "Peer": {"private-peer": {"ID": "DO_NOT_EXPORT"}}}
        serve = {"TCP": {"443": {"HTTPS": True}}, "AllowFunnel": {}, "Web": {
            "host.example.ts.net:443": {"Handlers": {
                "/": {"Proxy": "http://127.0.0.1:80"},
                "/files": {"Path": "DO_NOT_EXPORT"},
                "/text": {"Text": "DO_NOT_EXPORT"}}}}}
        with mock.patch.object(module.shutil, "which", return_value="tailscale"), \
             mock.patch.object(module, "_run", side_effect=[json.dumps(status), json.dumps(serve)]):
            result = module.tailscale_snapshot()
        self.assertFalse(result["funnel_enabled"])
        self.assertEqual(result["routes"][0]["origin"]["port"], 80)
        self.assertEqual(result["routes"][1]["mode"], "filesystem")
        self.assertNotIn("DO_NOT_EXPORT", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
