# Control, monitoring, chat and utility image security

Phase 10 batch 3 reviews Portainer, Uptime Kuma, Beszel, Matrix and Stirling-PDF. The experiment compares the current repository pins with reviewed publisher releases and builds a separate signed OS refresh for Kuma. GitHub-hosted Linux amd64 runners use disposable projects, generated credentials and synthetic content. The toolkit's module pins and running server deployments stay as they were.

| Profile | Selected image change | Compatibility boundary |
| --- | --- | --- |
| Portainer | CE 2.39.8 → 2.45.5 LTS and Docker 29.9.0 → 29.10.2 | Loopback HTTPS, exact leaf-certificate pin, authenticated access to an isolated nested engine |
| Uptime Kuma | 2.5.13-slim → same release with a Debian OS refresh | SQLite, authenticated WebSocket monitor management, HTTP heartbeats and selected public status data |
| Beszel | Hub and agent 0.21.0 → 0.21.2 | Private account, paired container agent and historical telemetry, without a host Docker socket |
| Matrix | Synapse 1.164.2 → 1.167.0, Element 1.12.35 → 1.12.36 and PostgreSQL 15.19 → 15.20 | Local account, room/event/media recovery, signing key identity and Element homeserver configuration |
| Stirling-PDF | 2.14.2 → 3.5.0 | Loopback trial with API authentication, bounded PDF processing and five preserved storage areas |

The [initial registry comparison](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48905614216) scanned all nine published image pairs. Each shard used its own frozen CVE database. These registry observations guide selection. The full profile scans and SBOMs attach to the actual container image IDs, including the rebuilt Kuma output. Advisory counts measure package occurrences and can repeat across images.

## Verified results

All five profiles passed **45 checks**. The retained evidence records image IDs, SBOM hashes, artifact digests, original producer commits and all remaining high/critical rows. [Machine-readable evidence](control-image-security.json)

Read-only snapshots matched all 59 live container identities, images, running or paused states, start times and restart counts. The experiment ran on GitHub's disposable Docker engines.

| Profile | Baseline critical / high | Candidate critical / high | Accepted checks |
| --- | ---: | ---: | ---: |
| Portainer and nested engine | 4 / 81 | 0 / 16 | 9 |
| Uptime Kuma | 14 / 245 | 14 / 228 | 9 |
| Matrix, Element and PostgreSQL | 4 / 270 | 3 / 130 | 9 |
| Beszel hub and agent | 0 / 14 | 0 / 0 | 9 |
| Stirling-PDF | 10 / 110 | 0 / 12 | 9 |

Portainer's app accounts for 0/6 of its remaining findings and the nested engine for 0/10. Matrix's Synapse, Element and PostgreSQL results are 2/98, 0/7 and 1/25. CI success is tracked by each profile job because the first matrix run had an independently successful Portainer job alongside failed sibling profiles. [Portainer job](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48906247254/job/150409805089) · [Kuma run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48906632964) · [Matrix run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48906629749)

Both Beszel roles dropped from seven high findings to zero in the frozen comparison. The paired Linux agent checks do not extend to the separate patched Windows native agent. [Beszel run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48908207961)

Stirling passed after the old launcher received explicit settings and the restored file was read as its application user. Both old and candidate restore paths authenticated, rotated the synthetic PDF and verified the persistent marker. [Stirling run](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48909636567)

Kuma's published slim tag resolved to the same digest as the module baseline. The candidate applies a signed Debian snapshot refresh with the publisher's Node and Cloudflare helper binaries checked byte for byte. The Cloudflare APT origin is retained in the image and excluded during the frozen Debian transaction. The signing keys, snapshot timestamp and reviewed origin checks are part of the recipe. This preserves Kuma functionality while leaving Node, bundled JavaScript and `cloudflared` findings visible. [Kuma 2.5.13 base recipe](https://github.com/louislam/uptime-kuma/blob/2.5.13/docker/debian-base.dockerfile)

Open Kuma findings include bundled JavaScript dependencies such as `cross-spawn`, `jsonata`, `protobufjs` and `tar`, as well as system packages and Go standard-library findings. The Debian transaction reduces high findings with the same application version. Matrix retains findings in Synapse and PostgreSQL after the publisher refreshes. Future dependency changes need matching compatibility evidence and a rescan of the final output.

## Recovery and authentication

The full trials seed nonempty state and take a verified pre-upgrade backup before switching images under the same Compose restrictions. They check the original content through an upgrade and restart, restore the original backup into a separate original-version project, and restore a second backup created by a fresh candidate installation. Cleanup checks cover the containers, volumes and networks owned by each trial.

The initial Linux restores exposed a file-ownership mismatch. The Beszel hub could not open SQLite after its private database and key were copied with the runner's UID. The isolated trial reuses Kuma's checked tar writer to assign container-root ownership as files enter the exact, verified, never-started container. The original snapshot stays owner-private and passes its checksum check again after the copy. This recovery path is in the Batch 3 trial. Existing module backup formats and deployment commands retain their prior behavior.

Stirling's older launcher also reads LibreOffice worker settings after assigning the configuration to the application user. Its restricted startup process can fail to read a restored private file at that point. The trial passes the publisher defaults explicitly through the supported environment variables, with one local worker and a 30-minute conversion timeout. The persistence check reads the restored marker as the same UID/GID that owns it. Both changes keep the original runtime restrictions and private backup modes. [Stirling 2.14.2 startup script](https://github.com/Stirling-Tools/Stirling-PDF/blob/v2.14.2/scripts/init-without-ocr.sh)

Portainer exercises control of a disposable nested engine and checks the recovered endpoint through the pinned HTTPS API. Its nested engine needs an existing privileged sidecar contract, with an internal bridge and no published engine port or host Docker socket. The engine's ephemeral workloads are outside the Portainer data backup.

Kuma probes password rejection and authenticated WebSocket calls, then checks two monitors and their successful heartbeats with only the selected monitor on the synthetic status page. Beszel signs in to the hub, verifies an earlier metric record and checks bad-password rejection. Linux container telemetry has separate coverage from native Windows services, GPU counters and the Windows host adapter.

Matrix checks the original room and text event, exact uploaded media and server signing-key fingerprint. It makes new authenticated sessions after restore and checks Element's rendered-server configuration endpoint. PostgreSQL stays in family 15. Federation, optional TURN, bridges, Element browser login and recovery of client-held encryption keys require separate evidence.

Stirling sends an invalid API key and requires rejection before submitting the same synthetic PDF with the generated test key. It verifies the returned 90-degree rotation and a persistent custom-files marker. The isolated trial enables API authentication with a generated key kept in runner-private state. Browser sign-in, external identity providers, OCR and other document converters have separate compatibility requirements. [Stirling REST API authentication](https://docs.stirlingpdf.com/API/)

## Reproduce

Dispatch the [disposable workflow](../../.github/workflows/control-image-security.yml) from a reviewed branch.

```sh
gh workflow run control-image-security.yml --ref main --field profile=all
```

Choose `portainer`, `kuma`, `beszel`, `matrix` or `stirling` to repeat one profile. The optional `functional_only` mode is useful for diagnosing a lifecycle failure. Full acceptance requires both the application checks and actual-image scans.

Download the successful profile job's artifact, verify the GitHub ZIP digest and preserve its exact producer SHA. From the repository, run the independent evidence check with a new private output path.

```sh
python -I -B security/control_images/verify.py --profile matrix --producer-sha ORIGINAL_PRODUCER_SHA --reports /absolute/private/control-image-matrix --output /absolute/private/matrix-review.json
```

Artifacts expire after 30 days. Keep the reduced report, SBOM envelopes and their hashes when you need historical evidence. Candidate adoption needs a new review of the rebuilt images, remaining findings, licenses, the selected module's backup format and representative restored data. The [production acceptance review](../production-acceptance.md) and [maintenance guide](../maintenance-guide.md) describe the broader gate and operating procedure.

The source and release-kit scan on `d3f71bfee689ceca8c951056e04f54861800174b` reported zero unreviewed secret findings and zero vulnerabilities in the two tracked browser locks. The lock review excludes dependencies bundled in application images, whose findings are retained separately. [Implementation source scan](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48909665301)
