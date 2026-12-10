# Security candidate comparison

Observed 2026-12-11. These are public Linux amd64 image candidates, not upgrades to the running homelab. Counts are critical/high package-advisory occurrences; they do not establish reachable exploitation. Every pair uses the same frozen database within its shard. Candidate images remain unpromoted until their scoped application and recovery checks pass.

| Image / candidate | Before C/H | Candidate C/H | Decision |
| --- | ---: | ---: | --- |
| `cloudflare/cloudflared:2026.12.0` | 0/4 | 0/3 | Compatibility/recovery not promoted |
| `postgres:18-alpine` | 2/62 | 1/25 | Compatibility/recovery not promoted |
| `docker:29-dind` | 4/60 | 0/12 | Compatibility/recovery not promoted |
| `ghcr.io/immich-app/immich-machine-learning:v3.4.2` | 7/97 | 2/73 | Compatibility/recovery not promoted |
| `ghcr.io/seerr-team/seerr:v3.5.2` | 14/206 | 2/71 | Compatibility/recovery not promoted |
| `henrygd/beszel:0.21.2` | 0/6 | 0/0 | Compatibility/recovery not promoted |
| `lscr.io/linuxserver/radarr:latest` | 10/203 | 0/57 | Compatibility/recovery not promoted |
| `postgres:15-alpine` | 1/58 | 1/25 | Compatibility/recovery not promoted |
| `fireflyiii/core:version-6.7.15` | 36/1066 | 4/371 | Selected prerelease pin; final-source tests required |
| `postgres:18` | 2/163 | 2/102 | Selected prerelease pin; final-source tests required |
| `getmeili/meilisearch:v1.60.1` | 2/37 | 0/3 | Compatibility/recovery not promoted |
| `ghcr.io/immich-app/immich-server:v3.4.2` | 9/272 | 3/265 | Compatibility/recovery not promoted |
| `ghcr.io/toeverything/affine:0.27.4` | 9/113 | 9/113 | No changed official image; findings retained |
| `louislam/uptime-kuma:2.5.13-slim` | 283/3864 | 14/247 | Selected prerelease pin; final-source tests required |
| `lscr.io/linuxserver/sonarr:latest` | 0/75 | 0/40 | Compatibility/recovery not promoted |
| `python:3.14-alpine` | 1/27 | 0/1 | Compatibility/recovery not promoted |
| `jellyfin/jellyfin:12.4` | 1/138 | 1/138 | No changed official image; findings retained |
| `redis:8.2-alpine` | 0/10 | 0/3 | Compatibility/recovery not promoted |
| `ghcr.io/coder/code-server:4.150.0` | 4/226 | 3/139 | Compatibility/recovery not promoted |
| `ghcr.io/immich-app/postgres:14-vectorchord0.4.3-pgvectors0.2.0` | 23/222 | 23/222 | No changed official image; findings retained |
| `glanceapp/glance:v0.8.8` | 0/7 | 0/7 | No changed official image; findings retained |
| `lscr.io/linuxserver/bazarr:latest` | 4/51 | 1/13 | Compatibility/recovery not promoted |
| `mcr.microsoft.com/dotnet/sdk:10.0-alpine` | 3/92 | 0/4 | Compatibility/recovery not promoted |
| `redis:8-alpine` | 0/10 | 0/3 | Compatibility/recovery not promoted |
| `alpine:3.22` | 0/12 | 0/7 | Selected prerelease pin; final-source tests required |
| `valkey/valkey:9-alpine` | 0/12 | 0/0 | Selected prerelease pin; final-source tests required |
| `ghcr.io/element-hq/element-web:v1.12.36` | 0/10 | 0/7 | Compatibility/recovery not promoted |
| `ghcr.io/karakeep-app/karakeep-chrome:latest` | 2/153 | 1/97 | Compatibility/recovery not promoted |
| `glanceapp/glance:v0.8.8` | 0/18 | 0/7 | Compatibility/recovery not promoted |
| `lscr.io/linuxserver/lidarr:latest` | 16/271 | 10/165 | Compatibility/recovery not promoted |
| `mcr.microsoft.com/playwright:v1.65.2-noble` | 0/42 | 0/33 | Compatibility/recovery not promoted |
| `stirlingtools/stirling-pdf:3.5.0` | 10/110 | 0/12 | Compatibility/recovery not promoted |
| `mariadb:10.11` | 1/31 | 1/27 | Selected prerelease pin; final-source tests required |
| `valkey/valkey:9` | 3/69 | 0/49 | Compatibility/recovery not promoted |
| `ghcr.io/element-hq/synapse:v1.167.0` | 3/202 | 2/98 | Compatibility/recovery not promoted |
| `ghcr.io/karakeep-app/karakeep:0.36.0` | 23/729 | 18/588 | Compatibility/recovery not promoted |
| `golang:1.26-alpine` | 0/20 | 0/0 | Compatibility/recovery not promoted |
| `lscr.io/linuxserver/prowlarr:latest` | 10/184 | 0/26 | Compatibility/recovery not promoted |
| `pgvector/pgvector:pg16` | 16/148 | 2/96 | Compatibility/recovery not promoted |
| `nextcloud:34-apache` | 13/682 | 4/361 | Compatibility/recovery not promoted |
| `vaultwarden/server:1.37.5-alpine` | 8/250 | 0/9 | Selected prerelease pin; final-source tests required |
| `ghcr.io/flaresolverr/flaresolverr:v3.5.2` | 43/2991 | 43/2991 | No changed official image; findings retained |
| `ghcr.io/paperless-ngx/paperless-ngx:3.5.1` | 26/748 | 16/503 | Selected prerelease pin; final-source tests required |
| `henrygd/beszel-agent:0.21.2` | 0/6 | 0/0 | Compatibility/recovery not promoted |
| `lscr.io/linuxserver/qbittorrent:latest` | 0/20 | 0/7 | Compatibility/recovery not promoted |
| `portainer/portainer-ce:2.45.5` | 0/16 | 0/6 | Compatibility/recovery not promoted |
| `louislam/uptime-kuma:2.5.13` | 283/3864 | 22/939 | Compatibility/recovery not promoted |

The older Meilisearch v1.31.0 candidate worsened the result (2/37 to 2/41) and was rejected. The current v1.60.1 candidate reports 0/3 but still requires Karakeep index/migration tests. The initial three Immich scan errors were retained and retried individually with a longer timeout; the retry completed. No error was converted to zero.

Provenance: [initial 47-pair comparison](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48622846746) and [five-pair retry/variant review](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/actions/runs/48626332811). Each reduced artifact binds its executing source, image digests, scanner version, database timestamp/hash and every advisory. GitHub artifact ZIP digests were independently checked during collection.

The current installed toolchains/custom builds, licensing, other architectures and wider production acceptance remain separate gates. Historical rollback references retain their vulnerabilities and are not presented as current recommendations. See [remediation policy](../security-remediation.md).
