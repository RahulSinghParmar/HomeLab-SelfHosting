"""Offline checks for the companion evidence and provenance scope."""
import io
import json
import tarfile
import unittest

from security.license_review import companions as c


class CompanionNotices(unittest.TestCase):
    def test_pins_and_decisions(self):
        data = json.loads(c.REPORT.read_bytes())
        c.verify_record(data)
        self.assertEqual(sum(len(v["layers"]) for v in data["images"].values()), 20)
        for key, value in (("production_approved", True), ("redistribution_cleared", True),
                           ("redis_license_selected", "AGPL")):
            with self.assertRaises(ValueError):
                c.verify_record({**data, key: value})
        data["images"]["karakeep"]["build"]["extra_args"] = "--features enterprise"
        with self.assertRaises(ValueError):
            c.verify_record(data)

    def test_subject_and_build_arguments_must_match(self):
        index = {"manifests": [{"digest": "attestation", "annotations": {
            "vnd.docker.reference.type": "attestation-manifest", "vnd.docker.reference.digest": "sha256:abcdef"}}]}
        args = {"build-arg:GIT_TAG": "v1.60.1", "build-arg:EXTRA_ARGS": "", "build-arg:COMMIT_SHA": "1" * 40}
        statement = {"predicateType": c.PROVENANCE, "subject": [{"digest": {"sha256": "abcdef"}}],
                     "predicate": {"buildDefinition": {"externalParameters": {"request": {"args": args}}}}}
        manifest = {"layers": [{"digest": "statement", "annotations": {"in-toto.io/predicate-type": c.PROVENANCE}}]}

        def read():
            return c.build_inputs(index, "sha256:abcdef", lambda kind, _: manifest if kind == "manifests" else statement)

        self.assertEqual(read()["extra_args"], "")
        args["build-arg:EXTRA_ARGS"] = "--features enterprise"
        with self.assertRaises(ValueError):
            read()
        args["build-arg:EXTRA_ARGS"] = ""
        statement["subject"][0]["digest"]["sha256"] = "other"
        with self.assertRaises(ValueError):
            read()

    def test_layer_separates_notice_from_program(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as archive:
            for path in ("bin/meilisearch", "usr/share/LICENSE", "other"):
                item = tarfile.TarInfo(path)
                item.size = 1
                archive.addfile(item, io.BytesIO(b"a"))
        stream.seek(0)
        self.assertEqual(c.scan_layer(stream), {"bin/meilisearch": c.sha(b"a"), "usr/share/LICENSE": c.sha(b"a")})

    def test_no_unchecked_documents(self):
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            c.inspect("redis@sha256:invalid", lambda *_: b"{}")
        with self.assertRaisesRegex(ValueError, "Publisher input changed"):
            c.source_checks(json.loads(c.REPORT.read_bytes()), lambda _: b"changed")
