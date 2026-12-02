"""Strict provenance, protocol, privacy and attributed-client acceptance gates."""
import base64
import copy
import hashlib
import io
import json
import struct
import unittest
import uuid
import zipfile
from unittest import mock

from homelab import access_validation as module
from homelab.config import ROOT, ConfigError, canonical, load_json

SHA = "a" * 40
CHALLENGE = "12345678-1234-4234-8234-123456789abc"


def settings():
    return load_json(ROOT / "modules/remote-access/validation.settings.example.json")


def packet(opcode, body):
    body = body if isinstance(body, bytes) else body.encode()
    return bytes([128 | opcode, len(body)]) + body


class Wire:
    def __init__(self, incoming=b"", *, greeting=False, bad_accept=False, wrong_pong=False, extra=""):
        self.incoming = bytearray(incoming)
        self.sent = []
        self.greeting = greeting
        self.bad_accept = bad_accept
        self.wrong_pong = wrong_pong
        self.extra = extra

    def recv(self, length):
        value = bytes(self.incoming[:length])
        del self.incoming[:length]
        return value

    def sendall(self, value):
        self.sent.append(value)
        if value.startswith(b"GET "):
            key = value.decode().split("Sec-WebSocket-Key: ")[1].split("\r\n")[0]
            accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
            if self.bad_accept:
                accept = "incorrect"
            head = ("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: keep-alive, Upgrade\r\n"
                    + "Sec-WebSocket-Accept: " + accept + "\r\n" + self.extra + "\r\n")
            self.incoming.extend(head.encode())
            if self.greeting:
                self.incoming.extend(packet(1, '0{"sid":"private-session"}'))
        elif value[0] & 15 == 9:
            length, mask = value[1] & 127, value[2:6]
            payload = bytes(c ^ mask[i % 4] for i, c in enumerate(value[6:6 + length]))
            self.incoming.extend(packet(10, b"wrong" if self.wrong_pong else payload))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def evidence():
    plan = module.make_plan(settings())
    samples = [{"id": row["id"], "https_verified": True, "root_status": 200, "auth_status": 401,
                "anonymous_boundary_passed": True, "local_origin_responded": True,
                "websocket_upgrade_ping_reconnect": True if row["socket_io"] else None,
                "authenticated_session_automated": False} for row in plan["settings"]["applications"]]
    local = {"kind": "homelab-access-probe", "contract": module.CONTRACT, "plan_id": plan["plan_id"],
             "challenge": CHALLENGE, "source_sha": SHA, "vantage": "server-network", "provenance": None,
             "observed_at": module.dt.datetime.now(module.dt.timezone.utc).isoformat(), "samples": samples,
             "credentials_read": False, "application_configuration_changed": False, "authenticated_session_automated": False}
    external = copy.deepcopy(local)
    external.update(vantage="github-hosted", provenance={"repository": plan["settings"]["repository"],
                    "run_id": 123, "runner_environment": "github-hosted"})
    for row in external["samples"]:
        row["local_origin_responded"] = None
    owner = {"kind": "homelab-owner-client-evidence", "plan_id": plan["plan_id"], "challenge": CHALLENGE,
             "observed_at": local["observed_at"], "provenance": "owner-reported", "device": "Test phone",
             "browser_version": "not-recorded", "network": "mobile-data",
             "results": {row["id"]: {check: True for check in row["client_checks"]}
                         for row in plan["settings"]["applications"] if row["client_checks"]}}
    metadata = {"id": 123, "head_sha": SHA, "status": "completed", "conclusion": "success", "event": "workflow_dispatch",
                "path": ".github/workflows/remote-access-acceptance.yml", "repository": {"full_name": plan["settings"]["repository"]},
                "verified_artifact": {"report_digest": hashlib.sha256(canonical(external).encode()).hexdigest()}}
    return plan, local, external, owner, metadata


class AccessValidationTests(unittest.TestCase):
    def test_plans_are_deterministic_and_do_not_activate_or_read_credentials(self):
        value = settings()
        before = copy.deepcopy(value)
        self.assertEqual(module.make_plan(value), module.make_plan(value))
        self.assertEqual(value, before)
        plan = module.make_plan(value)
        self.assertFalse(plan["application_writes_allowed"])
        plan["credential_reads_allowed"] = True
        with self.assertRaises(ConfigError):
            module.validate_plan(plan)

    def test_unknown_inline_secrets_paths_and_noncanonical_roots_are_rejected(self):
        for change in ({"password": "NEVER_EXPORT"}, {"public_url": "http://notes.example.com"},
                       {"public_url": "https://notes.example.com/path"}, {"local_url": "http://192.0.2.1:80"},
                       {"auth_path": "/api/profile?token=private"}, {"auth_path": "/%2e%2e/admin"}):
            value = settings()
            value["applications"][0].update(change)
            with self.assertRaises(ConfigError):
                module.make_plan(value)
        value = settings()
        value["repository"] = "../other"
        with self.assertRaises(ConfigError):
            module.make_plan(value)

    def test_acceptance_requires_socket_authenticated_and_logout_trials(self):
        for field in ("socket_io", "client_checks"):
            value = settings()
            for row in value["applications"]:
                row[field] = False if field == "socket_io" else []
            with self.assertRaises(ConfigError):
                module.make_plan(value)

    def test_status_denial_rejects_html_success_and_gateway_forbidden(self):
        row = settings()["applications"][1]
        self.assertTrue(module._boundary(row, 401, "", b""))
        for status in (200, 302, 403, 404, 503):
            self.assertFalse(module._boundary(row, status, "", b""))

    def test_login_redirect_requires_the_exact_same_https_application_login(self):
        row = settings()["applications"][2]
        self.assertTrue(module._boundary(row, 302, "/login?to=/", b""))
        for location in ("https://other.example.com/login", "http://code.example.com/login", "/", "/login-other"):
            self.assertFalse(module._boundary(row, 302, location, b""))

    def test_identity_and_filtered_collections_must_contain_no_user_records(self):
        row = settings()["applications"][0]
        self.assertTrue(module._boundary(row, 200, "", b'{"data":{"currentUser":null}}'))
        for body in (b'{"data":{"currentUser":{"id":"private"}}}', b'{"errors":[{}]}', b'{}'):
            self.assertFalse(module._boundary(row, 200, "", body))
        row = {**row, "auth_mode": "empty-filter"}
        self.assertTrue(module._boundary(row, 200, "", b'{"items":[],"totalItems":0}'))
        for body in (b'{"items":[{}],"totalItems":1}', b'{"items":[],"totalItems":false}', b'{"items":[]}'):
            self.assertFalse(module._boundary(row, 200, "", body))

    def test_private_dns_answers_are_refused_before_connecting(self):
        addresses = [(2, 1, 6, "", ("127.0.0.1", 443)), (2, 1, 6, "", ("8.8.8.8", 443))]
        with mock.patch.object(module.socket, "getaddrinfo", return_value=addresses), mock.patch.object(module.socket, "socket") as connect:
            with self.assertRaises(ConfigError):
                module._tls_socket("notes.example.com")
            connect.assert_not_called()

    def test_client_frames_are_masked_and_restore_the_exact_payload(self):
        wire = Wire()
        module._send(wire, 9, b"probe-nonce")
        value = wire.sent[0]
        self.assertTrue(value[1] & 128)
        mask = value[2:6]
        self.assertEqual(bytes(c ^ mask[i % 4] for i, c in enumerate(value[6:])), b"probe-nonce")

    def test_server_frames_reject_masking_fragmentation_reserved_bits_and_oversize(self):
        for value in (b"\x81\x80", b"\x01\x00", b"\xc1\x00", b"\x89\x7e\x00\x7e",
                      b"\x81\x7f" + struct.pack("!Q", module.MAX_BODY + 1), b"\x88\x01x", b"\x81\x02x"):
            with self.assertRaises(ConfigError):
                module._frame(Wire(value))

    def test_upgrade_requires_nonce_accept_and_refuses_unrequested_extensions(self):
        module._upgrade(Wire(), "notes.example.com")
        module._upgrade(Wire(extra="Set-Cookie: synthetic=one\r\nSet-Cookie: synthetic-two=two\r\n"), "notes.example.com")
        for wire in (Wire(bad_accept=True), Wire(extra="Sec-WebSocket-Extensions: permessage-deflate\r\n"),
                     Wire(extra="Upgrade: websocket\r\n")):
            with self.assertRaises(ConfigError):
                module._upgrade(wire, "notes.example.com")

    def test_real_framing_engine_greeting_and_nonce_matched_pong(self):
        wire = Wire(greeting=True)
        with mock.patch.object(module, "_tls_socket", return_value=wire):
            self.assertEqual(module._engine_session("notes.example.com"), "private-session")
        # The probe never sends an application namespace, credential or document event.
        self.assertEqual([value[0] & 15 for value in wire.sent[1:]], [9, 8])
        with mock.patch.object(module, "_tls_socket", return_value=Wire(greeting=True, wrong_pong=True)):
            with self.assertRaises(ConfigError):
                module._engine_session("notes.example.com")

    def test_reconnect_requires_a_fresh_engine_session_and_never_claims_login(self):
        row = settings()["applications"][0]
        with mock.patch.object(module, "_http", side_effect=[(200, "", b""), (200, "", b'{"data":{"currentUser":null}}')]), \
             mock.patch.object(module, "_engine_session", side_effect=["same", "same"]):
            result = module._probe_application(row, False)
        self.assertFalse(result["websocket_upgrade_ping_reconnect"])
        self.assertFalse(result["authenticated_session_automated"])
        self.assertIsNone(result["local_origin_responded"])

    def test_localhost_runs_cannot_label_themselves_hosted_external_evidence(self):
        with mock.patch.dict(module.os.environ, {}, clear=True):
            with self.assertRaises(ConfigError):
                module.run_probes(module.make_plan(settings()), vantage="github-hosted", challenge=CHALLENGE, source_sha=SHA)

    def test_complete_selected_evidence_keeps_owner_attribution_and_version_gap(self):
        result = module.assess(*evidence(), source_sha=SHA)
        self.assertTrue(result["selected_scope_accepted"])
        self.assertEqual(result["owner_client_provenance"], "owner-reported")
        self.assertFalse(result["client_version_recorded"])
        self.assertFalse(result["all_catalog_applications_certified"])

    def test_source_network_scope_time_and_failed_checks_are_not_promoted(self):
        for kind in ("source", "coverage", "stale", "network", "owner", "challenge", "failed-run", "artifact"):
            plan, local, external, owner, metadata = evidence()
            if kind == "source": local["source_sha"] = "b" * 40
            elif kind == "coverage": local["samples"].pop()
            elif kind == "stale": local["observed_at"] = "2020-01-01T00:00:00+00:00"
            elif kind == "network": owner["network"] = "home-wifi"
            elif kind == "owner": owner["results"]["notes"]["login"] = "pass"
            elif kind == "challenge": owner["challenge"] = str(uuid.uuid4())
            elif kind == "failed-run": metadata["conclusion"] = "failure"
            else: external["samples"][0]["root_status"] = 201
            with self.assertRaises(ConfigError, msg=kind):
                module.assess(plan, local, external, owner, metadata, source_sha=SHA)
        plan, local, external, owner, metadata = evidence()
        owner["results"]["notes"]["login"] = False
        self.assertFalse(module.assess(plan, local, external, owner, metadata, source_sha=SHA)["selected_scope_accepted"])

    def test_missing_socket_proof_and_failed_local_origin_block_acceptance(self):
        for kind in ("socket", "origin"):
            plan, local, external, owner, metadata = evidence()
            local["samples"][0]["websocket_upgrade_ping_reconnect" if kind == "socket" else "local_origin_responded"] = False
            self.assertFalse(module.assess(plan, local, external, owner, metadata, source_sha=SHA)["selected_scope_accepted"])

    def test_external_download_is_bound_to_api_digest_and_exact_archive_contents(self):
        plan, _, report, _, metadata = evidence()
        for kind in ("good", "digest", "path", "source"):
            archive = io.BytesIO()
            with zipfile.ZipFile(archive, "w") as package:
                package.writestr("../report.json" if kind == "path" else "report.json", canonical(report))
            raw = archive.getvalue()
            artifact = {"id": 456, "name": "remote-access-evidence", "expired": False,
                        "digest": "sha256:" + hashlib.sha256(raw).hexdigest()}
            if kind == "digest": artifact["digest"] = "sha256:" + "0" * 64
            record = copy.deepcopy(metadata)
            if kind == "source": record["head_sha"] = "b" * 40
            with mock.patch.object(module, "_github", side_effect=[record, {"artifacts": [artifact]}, raw]):
                if kind == "good":
                    downloaded, receipt = module.fetch_external(plan, 123, source_sha=SHA)
                    self.assertEqual(downloaded, report)
                    self.assertEqual(receipt["verified_artifact"]["archive_digest"], artifact["digest"])
                else:
                    with self.assertRaises(ConfigError):
                        module.fetch_external(plan, 123, source_sha=SHA)

    def test_workflow_uses_private_settings_and_uploads_only_reduced_evidence(self):
        workflow = (ROOT / ".github/workflows/remote-access-acceptance.yml").read_text()
        self.assertIn("secrets.HOMELAB_REMOTE_ACCESS_SETTINGS", workflow)
        self.assertIn("access-validation/report.json", workflow)
        self.assertIn("contents: read", workflow)
        self.assertNotIn("pull_request_target", workflow)


if __name__ == "__main__":
    unittest.main()
