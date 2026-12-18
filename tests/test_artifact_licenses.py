"""Offline checks for the exact scope of the license review."""
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import urllib.request
import zipfile

from homelab import releases
from security.license_review import verify as v


class ArtifactLicenses(unittest.TestCase):
    def test_intake_matches_all_policies_and_historical_artifacts(self):
        record = json.loads(v.LEDGER.read_bytes())
        v.verify_record(record)
        self.assertEqual(len(record["images"]), 5)
        self.assertFalse(record["redistribution_cleared"])
        for change in ("production_approved", "redistribution_cleared"):
            with self.assertRaises(ValueError):
                v.verify_record({**record, change: True})

    def test_refuses_relabeling_and_missing_images(self):
        for prop in ("image", "image_id", "observation", "layer_digest", "files"):
            record = json.loads(v.LEDGER.read_bytes())
            record["images"]["affine"][prop] = "changed"
            with self.assertRaises(ValueError):
                v.verify_record(record)
        record = json.loads(v.LEDGER.read_bytes())
        del record["images"]["stirling"]
        with self.assertRaises(ValueError):
            v.verify_record(record)

    def test_registry_redirect_strips_token_and_requires_tls(self):
        handler = v.HTTPSOnly()
        req = urllib.request.Request("https://registry.invalid/", headers={"Authorization": "Bearer synthetic"})
        clean = handler.redirect_request(req, None, 302, "", {}, "https://cdn.invalid/blob")
        self.assertFalse(clean.has_header("Authorization"))
        with self.assertRaises(ValueError):
            handler.redirect_request(req, None, 302, "", {}, "http://cdn.invalid/blob")

    def test_layer_reads_only_a_single_regular_entry(self):
        def fixture(entries):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as archive:
                for kind in entries:
                    item = tarfile.TarInfo("LICENSE")
                    item.type, item.size = kind, 6
                    archive.addfile(item, io.BytesIO(b"notice"))
            buf.seek(0)
            return buf

        expected = {"LICENSE": v.sha(b"notice")}
        v.verify_member_set(fixture([tarfile.REGTYPE]), expected)
        for entries in ([], [tarfile.SYMTYPE], [tarfile.REGTYPE, tarfile.REGTYPE]):
            with self.assertRaises(ValueError):
                v.verify_member_set(fixture(entries), expected)
        with self.assertRaises(ValueError):
            v.verify_member_set(fixture([tarfile.REGTYPE]), {"LICENSE": "changed"})

    def test_invalid_registry_content_rejected_before_tar(self):
        row = json.loads(v.LEDGER.read_bytes())["images"]["code"]
        with self.assertRaisesRegex(ValueError, "Registry identity mismatch"):
            v.verify_image(row, lambda *_: b"{}")

    def test_vsix_package_matches_hash_notice_and_identity(self):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as z:
            z.writestr("extension/LICENSE.txt", b"license")
            z.writestr("extension/package.json", '{"name":"tool","publisher":"org","version":"1.0.0"}')
        checksum = v.sha(raw.getvalue())
        urls = {"download": raw.getvalue(), "checksum": checksum.encode(), "notice": b"license"}
        row = {"download_url": "download", "license_url": "notice", "checksum_url": "checksum",
               "license_sha256": v.sha(b"license"), "vsix_sha256": checksum,
               "pin": {"id": "org.tool", "version": "1.0.0"}}

        def fetch(url, **kwargs):
            return urls[url]

        v.verify_vsix(row, fetch)
        with self.assertRaisesRegex(ValueError, "identity"):
            v.verify_vsix({**row, "pin": {"id": "org.test", "version": "1.0.0"}}, fetch)
        urls["notice"] = b"replaced"
        with self.assertRaisesRegex(ValueError, "Bundled VSIX license mismatch"):
            v.verify_vsix({**row, "license_sha256": v.sha(b"replaced")}, fetch)
        urls["checksum"] = b"different"
        with self.assertRaisesRegex(ValueError, "checksum"):
            v.verify_vsix(row, fetch)

    def test_kit_checks_every_exported_byte_and_declines_binaries(self):
        commit = "0" * 40
        files = {"LICENSE": b"MIT License"}
        modes = {"LICENSE": 0o100644}
        # Exercise the historical prerelease format on a minimal synthetic input.
        with tempfile.TemporaryDirectory() as temp, patch('homelab.__version__', '1.0.0-rc.2'), patch.object(
            releases, "source_files", return_value=(commit, files, modes)
        ):
            archive = Path(temp) / "source.zip"
            archive.write_bytes(releases.archive_bytes(files, modes, commit, '1.0.0-rc.2'))
            self.assertEqual(v.verify_source_kit(archive)["source_commit"], commit)
            archive.write_bytes(archive.read_bytes() + b"extra")
            with self.assertRaisesRegex(ValueError, "differs"):
                v.verify_source_kit(archive)
            files["extension.vsix"] = b"artifact"
            with self.assertRaisesRegex(ValueError, "Unexpected packaged artifact"):
                v.verify_source_kit(archive)
