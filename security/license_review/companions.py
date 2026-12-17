"""Pin and verify notices in three companion images without using a Docker engine."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import tomllib

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from security.license_review.verify import ROOT, download, lookup, registry_access, require, sha

REPORT = ROOT / "docs/validation/companion-notices.json"
PIN = "eaef591efaee022c5f20c7712e1f2b2368c8e4780404ef908ab461edf1fff361"
ROLES = {"nextcloud": "cache", "affine": "cache", "karakeep": "search"}
MEILI = "https://raw.githubusercontent.com/meilisearch/meilisearch/"
PROVENANCE = "https://slsa.dev/provenance/v1"
NOTICE = re.compile(r"licen[sc]e|copyright|copying|notice", re.I)
PROGRAM = re.compile(r"usr/local/bin/redis-[^/]+|usr/local/lib/redis/modules/[^/]+|bin/meili(?:search|tool)")


def verify_record(data):
    require(data["production_approved"] is False and data["redistribution_cleared"] is False
            and data["redis_license_selected"] is None, "License decision changed")
    require(set(data["images"]) == set(ROLES), "Missing companion")
    for name, role in ROLES.items():
        reference = lookup(ROOT / "security/personal_data/policy.json", f"profiles.{name}.after.{role}")
        trial = lookup(ROOT / "docs/validation/personal-data-security.json",
                       f"profiles.{name}.image_inputs.after-{role}")
        row = data["images"][name]
        require(row["image"] == reference == trial["reference"] and row["image_id"] == trial["image_id"],
                "Companion digest no longer matches evidence")
    require(sha(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()) == PIN,
            "Unreviewed companion evidence")


def build_inputs(index, platform, obj):
    matches = [entry["digest"] for entry in index["manifests"]
               if entry.get("annotations", {}).get("vnd.docker.reference.type") == "attestation-manifest"
               and entry["annotations"]["vnd.docker.reference.digest"] == platform]
    require(len(matches) == 1, "Expected one attestation")
    manifest = obj("manifests", matches[0])
    claims = [layer["digest"] for layer in manifest["layers"]
              if layer.get("annotations", {}).get("in-toto.io/predicate-type") == PROVENANCE]
    require(len(claims) == 1, "Unexpected provenance descriptors")
    statement = obj("blobs", claims[0])
    require(statement["predicateType"] == PROVENANCE and any(
        "sha256:" + item["digest"]["sha256"] == platform for item in statement["subject"]
    ), "Build statement is for another platform")
    args = statement["predicate"]["buildDefinition"]["externalParameters"]["request"]["args"]
    require(args["build-arg:EXTRA_ARGS"] == "" and args["build-arg:GIT_TAG"] == "v1.60.1",
            "Reassess requested build features")
    revision = args["build-arg:COMMIT_SHA"]
    require(re.fullmatch("[0-9a-f]{40}", revision), "Missing commit")
    return {"attestation_manifest": matches[0], "statement_digest": claims[0],
            "revision": revision, "extra_args": "", "tag": args["build-arg:GIT_TAG"]}


def scan_layer(stream):
    """Record regular files without claiming a merged filesystem."""
    results = {}
    with tarfile.open(fileobj=stream, mode="r|gz") as archive:
        for member in archive:
            if member.isfile() and (NOTICE.search(member.name) or PROGRAM.fullmatch(member.name)):
                require(member.name not in results and member.size <= 512_000_000, "Unexpected member")
                with archive.extractfile(member) as content:
                    results[member.name] = hashlib.file_digest(content, "sha256").hexdigest()
    return results


def inspect(reference, fetch):
    def obj(kind, digest):
        raw = fetch(kind, digest)
        require("sha256:" + sha(raw) == digest, "Companion document hash mismatch")
        return json.loads(raw)

    index = obj("manifests", reference.split("@")[1])
    entries = [e["digest"] for e in index["manifests"]
               if e["platform"]["os"] == "linux" and e["platform"]["architecture"] == "amd64"]
    require(len(entries) == 1, "Ambiguous platform")
    platform = entries[0]
    image = obj("manifests", platform)
    cfg = obj("blobs", image["config"]["digest"])
    require(cfg["os"] == "linux" and cfg["architecture"] == "amd64", "Config platform mismatch")
    record = {"image": reference, "platform_manifest": platform, "image_id": image["config"]["digest"]}
    if "/redis:" in reference:
        versions = [s.split("=", 1)[1] for s in cfg["config"]["Env"] if s.startswith("REDIS_VERSION=")]
        require(len(versions) == 1, "Expected one Redis version")
        record["version"] = versions[0]
    else:
        record["build"] = build_inputs(index, platform, obj)
        require(cfg["config"]["Labels"]["org.opencontainers.image.revision"] == record["build"]["revision"],
                "Publisher revision mismatch")
    record["layers"] = []
    require(sum(l["size"] for l in image["layers"]) <= 120_000_000, "Unexpected layer volume")
    for layer in image["layers"]:
        with tempfile.TemporaryFile() as stream:
            fetch("blobs", layer["digest"], output=stream, limit=layer["size"])
            require(stream.tell() == layer["size"], "Layer size mismatch")
            stream.seek(0)
            require("sha256:" + hashlib.file_digest(stream, "sha256").hexdigest() == layer["digest"],
                    "Layer bytes changed")
            stream.seek(0)
            record["layers"].append({"digest": layer["digest"], "size": layer["size"],
                                     "selected_files": scan_layer(stream)})
    return record


def source_checks(review, fetch):
    raw = {}
    for url, digest in review["publisher_files"].items():
        raw[url] = fetch(url)
        require(sha(raw[url]) == digest, "Publisher input changed")
    base = MEILI + review["images"]["karakeep"]["build"]["revision"] + "/"
    features = tomllib.loads(raw[base + "crates/meilisearch/Cargo.toml"].decode())["features"]
    require("enterprise" in features and features["default"] == review["default_features"]
            and "enterprise" not in features["default"], "Recheck enterprise feature")
    require(b"cargo build --release -p meilisearch -p meilitool $" + b"{EXTRA_ARGS}" in raw[base + "Dockerfile"],
            "Build recipe changed")


def remote_fetch(reference):
    base, headers = registry_access(reference)

    def fetch(kind, digest, **kwargs):
        return download(base + kind + "/" + digest, headers=headers, **kwargs)
    return fetch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recheck", action="store_true", help="Fetch about 184 MB of public layers over HTTPS")
    args = parser.parse_args()
    review = json.loads(REPORT.read_bytes())
    verify_record(review)
    if args.recheck:
        source_checks(review, download)
        for row in review["images"].values():
            require(inspect(row["image"], remote_fetch(row["image"])) == row, "Companion record changed")
    print(json.dumps({"companion_images": len(ROLES), "remote_recheck": args.recheck,
                      "production_approved": False, "redistribution_cleared": False}))


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        raise SystemExit("Companion verification failed (" + type(err).__name__ + ")") from None
