# Linux ARM64 publisher inventory

On 18 December 2026 in India, the [hosted inventory](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/50131109978/job/154578378894) checked two Linux ARM64 images using their registry layer contents. Both have unresolved findings. [Verified scan record](arm-publisher-security.json) · [Production acceptance](../production-acceptance.md)

| Publisher input | Packages | Critical | High | Medium | Low | Unknown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AFFiNE 0.27.4 | 732 | 9 | 116 | 198 | 123 | 25 |
| Uptime Kuma 2.5.13-slim | 981 | 14 | 264 | 442 | 243 | 30 |

Each count represents package findings. The same advisory can affect more than one package or installation path. The ARM64 inventory stands apart from the [Linux amd64 comparison](../../security/reconcile/README.md). It covers the upstream releases before the experimental patches. It does not measure the running server or add any new amd64 image roles.

## How to verify

The [read-only workflow](../../.github/workflows/arm-publisher-security.yml) ran at commit `3789ab8d61ea38707cec0f6bf165a8c4078a71a5` on a hosted x64 scanner. The [inventory checker](../../security/node_updates/arm_inventory.py) followed each pinned index to one Linux ARM64 child manifest, verified configuration bytes, and required Trivy 0.77.0 to report the same configuration ID, OS and architecture. The scanner used the same frozen vulnerability databases for both images. The retained JSON includes the database hashes, licenses and the complete reduced findings.

The ZIP matched GitHub’s SHA-256 `fb7a6a379ed6ef38ab498b00eae1e715716ea6de10fdfe07b0256e1b5385d257`. The only member matched `03e25846c441f70502e08c860d19efe7cdd7e927c37149c8c79f65db9bbdcca2`. The offline tests pin those member bytes and validate the selected roles. To verify the retained record and optionally start a new scan, run the commands below separately.

```sh
python -B -m unittest discover -s tests -p test_arm_inventory.py
gh workflow run arm-publisher-security.yml --ref main
```

## Remaining work

The scanner found the targeted Perl and Node packages in the ARM64 inputs. Each architecture needs a separate review of the actual rebuilt outputs. Run the applications on native ARM64, check real synthetic content, take encrypted backups, restore them independently, then verify restart persistence. This inventory ran neither application and makes no claim about ARM64 recovery, licensing or production suitability.
