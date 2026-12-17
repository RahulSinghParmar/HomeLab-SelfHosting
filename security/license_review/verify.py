"""Verify reviewed license evidence without invoking Docker or executing package code."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "docs/validation/artifact-licenses.json"
REVIEW_SHA256 = "b1faa0e9e4218c1a364d9d53e2872e23ffc72e7fccfb1e8a3f8589b51db3bf83"
# Each input is pinned by the relevant security policy and matched to its prior trial.
BINDINGS = {
    "affine": ("personal_data", "profiles.affine.after.affine", "personal-data-security",
               "profiles.affine.image_inputs.after-affine.publisher_base_image_id"),
    "paperless": ("personal_data", "profiles.paperless.after.paperless", "personal-data-security",
                  "profiles.paperless.image_inputs.after-paperless.publisher_base_image_id"),
    "stirling": ("control_images", "profiles.stirling.after.stirling", "control-image-security",
                 "profiles.stirling.images.after-stirling.image.image_id"),
    "bazarr": ("media_images", "components.bazarr.after.image", "media-image-security",
               "verified_profiles.media-video.images.after-bazarr.image.image_id"),
    "code": ("custom_images", "code-server.after.base", "custom-image-security",
             "modules.code-server.base_inputs.after.platform_digest"),
}
REGISTRY_MEDIA = ", ".join(("application/vnd.oci.image.index.v1+json",
    "application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.docker.distribution.manifest.v2+json"))


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lookup(path, key):
    value = json.loads(path.read_bytes())
    for part in key.split("."):
        value = value[part]
    return value


def verify_record(review):
    """One intake decision for these artifacts only. Changes require an explicit new review."""
    require(review["production_approved"] is False and review["redistribution_cleared"] is False,
            "Unapproved license decision")
    require(set(review["images"]) == set(BINDINGS), "Incomplete image evidence")
    for name, (profile, key, record, field) in BINDINGS.items():
        row = review["images"][name]
        reference = lookup(ROOT / "security" / profile / "policy.json", key)
        prior = lookup(ROOT / "docs/validation" / (record + ".json"), field)
        require(row["image"] == reference, "Candidate policy changed")
        identity = row["platform_manifest"] if name == "code" else row["image_id"]
        require(prior == identity, "Trial input differs from evidence")
    extensions = lookup(ROOT / "security/custom_images/policy.json", "code-server.extensions")
    require(review["extension"]["pin"] in extensions, "Extension pin changed")
    canonical = json.dumps(review, sort_keys=True, separators=(",", ":")).encode()
    require(sha(canonical) == REVIEW_SHA256, "Unreviewed artifact evidence")


def verify_source_kit(path):
    """Require byte-for-byte agreement with the existing clean-source prerelease exporter."""
    sys.path.insert(0, str(ROOT))
    from homelab import __version__, releases

    commit, files, modes = releases.source_files()
    releases.scan_source(files)
    require(not any(Path(name).suffix.lower() in {
        ".jar", ".vsix", ".tar", ".tgz", ".zip", ".oci", ".whl", ".gz", ".exe", ".deb"
    } for name in files), "Unexpected packaged artifact in tracked source")
    expected = releases.archive_bytes(files, modes, commit, __version__)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == len(expected)
            and path.read_bytes() == expected, "Source kit differs from reviewed export")
    return {"source_commit": commit, "source_sha256": sha(expected), "tracked_files": len(files)}


class HTTPSOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require(urllib.parse.urlsplit(newurl).scheme == "https", "Non-HTTPS redirect refused")
        result = super().redirect_request(req, fp, code, msg, headers, newurl)
        if result:
            result.remove_header("Authorization")
        return result


def download(url, *, limit=4_000_000, headers=None, output=None):
    require(urllib.parse.urlsplit(url).scheme == "https", "HTTPS required")
    request = urllib.request.Request(url, headers=headers or {})
    dest = io.BytesIO() if output is None else output
    with urllib.request.build_opener(HTTPSOnly).open(request, timeout=90) as response:
        while chunk := response.read(1024 * 1024):
            require(dest.tell() + len(chunk) <= limit, "Unexpected download size")
            dest.write(chunk)
    if output is None:
        return dest.getvalue()


def registry_access(reference):
    name = reference.split(":")[0]
    ghcr = name.startswith(("ghcr.io/", "lscr.io/"))
    repo = name.split("/", 1)[1] if ghcr else name.removeprefix("docker.io/")
    registry = "ghcr.io" if ghcr else "registry-1.docker.io"
    auth = "ghcr.io" if ghcr else "auth.docker.io"
    service = "ghcr.io" if ghcr else "registry.docker.io"
    token = json.loads(download(f"https://{auth}/token?service={service}&scope=repository:{repo}:pull"))["token"]
    return (f"https://{registry}/v2/{repo}/",
            {"Accept": REGISTRY_MEDIA, "Authorization": "Bearer " + token})


def verify_member_set(stream, expected):
    seen = set()
    with tarfile.open(fileobj=stream, mode="r|gz", errorlevel=2) as archive:
        for item in archive:
            if item.name not in expected:
                continue
            require(item.isfile() and item.name not in seen and item.size <= 5_000_000,
                    "Expected a single bounded regular member")
            require(sha(archive.extractfile(item).read()) == expected[item.name], "Packaged content changed")
            seen.add(item.name)
    require(seen == set(expected), "A reviewed layer member is missing")


def verify_image(row, fetch):
    def manifest(digest, kind="manifests"):
        data = fetch(kind, digest)
        require("sha256:" + sha(data) == digest, "Registry identity mismatch")
        return json.loads(data)

    index = manifest(row["image"].split("@")[1])
    selected = [entry["digest"] for entry in index["manifests"]
                if entry["platform"]["os"] == "linux" and entry["platform"]["architecture"] == "amd64"]
    require(selected == [row["platform_manifest"]], "Linux amd64 manifest changed")
    image = manifest(selected[0])
    require(image["config"]["digest"] == row["image_id"], "Image configuration changed")
    cfg = manifest(row["image_id"], "blobs")
    require((cfg["os"], cfg["architecture"]) == ("linux", "amd64"), "Unexpected platform")
    layer = image["layers"][row["layer_index"]]
    require(layer["digest"] == row["layer_digest"] and layer["size"] == row["compressed_size"],
            "Unexpected application layer")
    with tempfile.TemporaryFile() as stream:
        fetch("blobs", layer["digest"], output=stream, limit=layer["size"])
        require(stream.tell() == layer["size"], "Incomplete layer")
        stream.seek(0)
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
        require("sha256:" + actual == layer["digest"], "Untrusted layer bytes")
        stream.seek(0)
        verify_member_set(stream, row["files"])


def verify_vsix(row, fetch):
    raw = fetch(row["download_url"], limit=2_000_000)
    expected = row["vsix_sha256"]
    require(sha(raw) == expected and fetch(row["checksum_url"]).decode().strip() == expected,
            "Open VSX checksum mismatch")
    license_text = fetch(row["license_url"])
    require(sha(license_text) == row["license_sha256"], "Open VSX notice changed")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for key in ("extension/LICENSE.txt", "extension/package.json"):
            require(z.namelist().count(key) == 1 and z.getinfo(key).file_size <= 1_000_000,
                    "Unexpected VSIX member")
        require(z.read("extension/LICENSE.txt") == license_text, "Bundled VSIX license mismatch")
        package = json.loads(z.read("extension/package.json"))
        require(f"{package['publisher']}.{package['name']}".lower() == row["pin"]["id"]
                and package["version"] == row["pin"]["version"], "VSIX identity changed")


def recheck(review):
    for url, expected in review["upstream_texts"].items():
        require(sha(download(url)) == expected, "Publisher text changed")
    verify_vsix(review["extension"], download)
    for name, row in review["images"].items():
        print("Checking", name, flush=True)
        base, headers = registry_access(row["image"])
        verify_image(row, lambda kind, digest, **kwargs: download(
            f"{base}{kind}/{digest}", headers=headers, **kwargs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-kit", type=Path)
    parser.add_argument("--recheck", action="store_true", help="Read pinned public layers and notices over HTTPS")
    args = parser.parse_args()
    record = json.loads(LEDGER.read_bytes())
    verify_record(record)
    summary = {"pinned_layer_records": len(BINDINGS), "redistribution_cleared": False,
               "production_approved": False, "remote_recheck": args.recheck}
    if args.source_kit:
        summary["source_kit"] = verify_source_kit(args.source_kit)
    if args.recheck:
        recheck(record)
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Registry redirects may carry signed query strings. Keep URLs and response data out of logs.
        raise SystemExit("Artifact verification failed (" + type(error).__name__ + ")") from None
