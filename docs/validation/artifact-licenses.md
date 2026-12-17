# Packaged license evidence

Reviewed 18 December 2026 for five pinned Linux amd64 publisher layers and one public extension archive. [Machine-readable ledger](artifact-licenses.json) · [Original triage](candidate-security-license-triage.md) · [Production acceptance](../production-acceptance.md)

**Hold image redistribution and production approval.** The intended release distributes the project's own source and documentation under its [MIT license](../../LICENSE). References to applications, image digests and build instructions retain their own upstream terms. Neither the source license nor this review grants rights to redistribute third-party images, extensions or modified binaries.

## What was found

The reviewer fetched anonymous registry manifests by the digests in the checked-in security policies, selected Linux amd64, and verified the manifest, config, compressed layer and individual file hashes. The verifier binds each input to a previous trial record. Layer numbers start at zero. The ledger contains hashes and observations only. No image was loaded or executed. A file's presence in one layer does not establish its presence in every later overlay, or the full composition of the installed application.

| Candidate input | Layer and finding | Release decision |
| --- | --- | --- |
| [Stirling-PDF 3.5.0](control-image-security.md) | Layer 25 contains `app/lib/proprietary-3.5.0-plain.jar`. The manifest's license label gives no determination. | Review the [root exclusions](https://github.com/Stirling-Tools/Stirling-PDF/blob/v3.5.0/LICENSE) and [proprietary module terms](https://github.com/Stirling-Tools/Stirling-PDF/blob/v3.5.0/app/proprietary/LICENSE) before production use. The publisher distinguishes limited evaluation or minimal use from production, and restricts redistribution. Confirm rights for the intended deployment or independently validate a suitable alternative build. |
| [AFFiNE 0.27.4](personal-data-security.md) | Layer 6 contains `@affine/server` 0.27.4. Its `app/LICENSE` matches the tagged [backend license](https://github.com/toeverything/AFFiNE/blob/v0.27.4/packages/backend/server/LICENSE) byte for byte. | The [root license](https://github.com/toeverything/AFFiNE/blob/v0.27.4/LICENSE) separates backend and native code. The bundled notice covers both Community and Enterprise terms. Obtain evidence identifying the actual edition and covered files. This notice alone does not determine the edition. |
| [code-server 4.150.0](custom-image-security.md) | Layer 6 contains the code-server MIT text. The bundled GitHub Copilot Chat 0.78.0 manifest points to a local `LICENSE.txt`, which contains the MIT license. | Preserve both notices. Check all other installed extensions, bundled SDKs, gallery origin and applicable service terms separately. See the [code-server FAQ](https://coder.com/docs/code-server/FAQ/). |
| [Paperless-ngx 3.6.0](personal-data-security.md) | Layer 11 contains `qrcode` 8.2. Metadata declares BSD. Its notice matches the [upstream text](https://github.com/lincolnloop/python-qrcode/blob/v8.2/LICENSE) byte for byte. | Retain the whole notice, including the inherited MIT attribution. Keep the scanner's original generic label in historical reports. |
| [Bazarr 1.6.2-ls376](media-image-security.md) | Layer 7 contains `ga4mp` 2.0.4. Metadata declares BSD and the packaged license explicitly identifies BSD 3-Clause. | Preserve the copyright, conditions and disclaimer. [Publisher metadata](https://pypi.org/project/ga4mp/2.0.4/) supplements the exact file hash. |

The [Open VSX Makefile Tools 0.12.17 archive](https://open-vsx.org/api/ms-vscode/makefile-tools/0.12.17) matched its [published SHA-256](https://open-vsx.org/api/ms-vscode/makefile-tools/0.12.17/file/ms-vscode.makefile-tools-0.12.17.sha256). Its extension ID and version match the candidate policy. The bundled MIT notice matched the [registry notice](https://open-vsx.org/api/ms-vscode/makefile-tools/0.12.17/file/LICENSE.txt). The [historical installer](../../modules/code-server/image/install-extensions.sh) records versions without preserving the downloaded VSIX hashes. This is evidence for the observed public archive only. Future builds should capture digests and notices from the actual inputs.

## Reproduce the checks

From the repository root, verify the ledger against the reviewed policy pins, evidence identities and approved hash without network access.

```sh
python -I -B security/license_review/verify.py
python -B -m unittest discover -s tests -p test_artifact_licenses.py
```

To repeat the publisher checks, allow about 1.1 GB of HTTPS transfers and 500 MB of temporary storage. The command uses anonymous pull access, validates compressed bytes before inspecting selected files in memory, and closes each temporary layer before reading the next. It has no Docker dependency.

```sh
python -I -B security/license_review/verify.py --recheck
```

To inspect a newly prepared source ZIP, run this command in the exact clean checkout that produced it. Supply the path of the local kit produced by the [source packager](../production-release.md).

```sh
python -I -B security/license_review/verify.py --source-kit /absolute/path/to/candidate.zip
```

This repeats the publication checks, rejects common packaged artifact types and compares every ZIP byte against the project's reproducible source export. It cannot certify the origin or licensing of every text file. The existing prerelease-only rule stays in force. A successful verification grants no production or redistribution clearance.

## Application dependency archives

The isolated AFFiNE and Uptime Kuma trials reviewed five signed npm tarballs across two designs. The [current package lock](../../security/node_updates/lock.json) and [file receipt](../../security/node_updates/package-files.json) record four selected archives and five individual notices. The [earlier receipt](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/blob/dda752286f9d569132712c9e43357a7c515b8404/security/node_updates/package-files.json) also records the notice from the rejected npm tar update. All six notice hashes were verified.

| Trial | Package | Declared license | Notice files in the package |
| --- | --- | --- | --- |
| AFFiNE | `piscina@5.4.0` | MIT | `LICENSE` |
| AFFiNE | `proxy-addr@2.0.8` | MIT | `LICENSE` |
| AFFiNE, rejected npm update only | `tar@7.5.24` | BlueOak-1.0.0 | `LICENSE.md` |
| Uptime Kuma | `jsonata@2.3.3` | MIT | `LICENSE` |
| Uptime Kuma | `protobufjs@7.6.6` | BSD-3-Clause | `LICENSE` and `google/LICENSE` |

The protobufjs top-level notice excludes files with separate terms. Retain both files during any future packaging review. The trial checks the package manifests and notice presence again after installation. These files cover the reviewed archives, leaving the rest of each application and its transitive dependencies subject to separate review.

## Still open

The [Redis and Meilisearch review](companion-notices.md) adds digest checks for the cache and search images, including the Meilisearch build statement. The [application dependency trial guide](../../security/node_updates/README.md) covers separate npm package changes and notice hashes.

Review the final rebuilt images and all their dependency notices, including Redis license selection, Meilisearch edition and OpenLDAP notices, applicable copyleft source obligations, Chromium dependencies, codecs and models. Repeat the checks for other supported architectures and any changed digest. Treat the local deployment and any operator-specific rights as a separate assessment. No service migration or publisher entitlement check was performed.
