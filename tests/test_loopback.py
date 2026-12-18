"""Offline regression checks for local application HTTP transports."""

import http.client
import io
import unittest
import urllib.error
import urllib.request
from unittest.mock import MagicMock, patch

from homelab import firefly, immich, loopback, nextcloud
from homelab.config import ConfigError


class LoopbackTests(unittest.TestCase):
    plan = {"port": 18060}
    credentials = {"admin_password": "dummy-secret"}

    def test_retries_dropped_reads_only_with_a_finite_budget(self):
        response = MagicMock(status=200)
        response.read.return_value = b"ok"
        with patch.object(loopback.time, "sleep") as sleep, \
                patch.object(urllib.request.OpenerDirector, "open", side_effect=[
                    urllib.error.URLError(ConnectionResetError("private")),
                    http.client.RemoteDisconnected("private"), response]) as opened:
            result = firefly._api_request(self.plan, "token", "GET", "/api/v1/accounts")
            self.assertEqual(result, (200, b"ok"))
            self.assertEqual(opened.call_count, 3)
            self.assertEqual(sleep.call_count, 2)
        response.read.side_effect = ConnectionResetError("private")
        with patch.object(loopback.time, "sleep"), \
                patch.object(urllib.request.OpenerDirector, "open", return_value=response) as opened:
            with self.assertRaisesRegex(ConfigError, "^Immich API GET loopback connection reset$"):
                immich._request(self.plan, "GET", "/assets/private/original", token="private")
            self.assertEqual(opened.call_count, 3)

    def test_never_replays_writes_or_reports_secret_values(self):
        calls = (
            ("Nextcloud WebDAV PUT", lambda: nextcloud.webdav_request(
                self.plan, self.credentials, "PUT", body=nextcloud.FIXTURE_BODY)),
            ("Immich API POST", lambda: immich._request(
                self.plan, "POST", "/auth/login", body=self.credentials)),
            ("Firefly API POST", lambda: firefly._api_request(
                self.plan, "token", "POST", "/api/v1/transactions", payload={})),
        )
        for action, send in calls:
            with self.subTest(action=action), patch.object(
                    urllib.request.OpenerDirector, "open",
                    side_effect=ConnectionResetError("private")) as opened:
                with self.assertRaisesRegex(ConfigError, f"^{action} loopback connection reset$"):
                    send()
                opened.assert_called_once()
                if action.endswith("PUT"):
                    self.assertEqual(opened.call_args.args[0].get_header("If-none-match"), "*")

    def test_webdav_404_is_expected_but_authentication_errors_are_distinct(self):
        for code in (404, 401, 403, 503):
            body = io.BytesIO(b"private")
            error = urllib.error.HTTPError("http://127.0.0.1/private", code, "private", {}, body)
            with self.subTest(code=code), patch.object(
                    urllib.request.OpenerDirector, "open", side_effect=error) as opened:
                if code == 404:
                    result = nextcloud.webdav_request(self.plan, self.credentials, "GET",
                                                       expected=(200, 404))
                    self.assertEqual(result[0], 404)
                else:
                    with self.assertRaisesRegex(ConfigError, f"^Nextcloud WebDAV GET returned HTTP {code}$"):
                        nextcloud.webdav_request(self.plan, self.credentials, "GET", expected=(200, 404))
                opened.assert_called_once()
                self.assertTrue(body.closed)

    def test_no_proxy_or_redirect_for_authenticated_requests(self):
        response = MagicMock(code=302, status=302, closed=False,
                             headers={"location": "http://elsewhere.invalid/"})
        with patch.object(urllib.request, "getproxies", side_effect=AssertionError("no proxies")), \
                patch.object(urllib.request.HTTPHandler, "http_open", return_value=response) as opened:
            with self.assertRaisesRegex(ConfigError, "HTTP 302"):
                immich._request(self.plan, "GET", "/assets/private/original", token="private")
            opened.assert_called_once()
        with self.assertRaisesRegex(ConfigError, "Invalid loopback"):
            loopback.request_bytes(urllib.request.Request("http://" + "127.0.0.1:8080" + "@elsewhere.invalid"),
                                   service="test", expected=(200,), timeout=1)
