# Install applications locally

Use the matching 1.0.1 checkout or [verify](first-run.md) and extract its installation ZIP. Start with Glance and sample data. Each selected application uses a new Compose project. Keep any existing deployment on its original engine, kit and plans.

**Fresh Windows machine** — For the Ubuntu 24.04 route, follow [Windows with WSL 2](windows-wsl.md) first and run `Start-HomeLab-WSL.cmd`. It uses a dedicated engine inside Ubuntu. The native Windows menu described below uses Windows Python and Docker Desktop. Choose one route for each project.

## Before you begin

- Use Python 3.12 or newer. Windows users can also follow [private Python setup](windows-clean-install.md) and run the command with that interpreter.
- Start Docker Desktop in Linux container mode or use a local Linux Docker Engine with Compose v2. These profiles require a Linux amd64 engine. On ARM or an unsupported host, use [offline planning](first-run.md).
- Run as the owner of the new projects. Select a new absolute folder under an existing local directory outside source control. Check free disk space in the Docker data location and on the chosen drive. Each project can download several images.
- Keep local ports private. Some trials use synthetic accounts or disabled signups. Stirling-PDF has no login in this profile. Do not attach a tunnel, reuse existing app data or import personal secrets into a trial.

## Start

On Windows with Python on PATH, double-click **Start-HomeLab.cmd**. From a terminal in the project directory use the same menu with one command.

```sh
python -I -B homelab_cli.py start
```

Use `python3` on Linux if needed. Enter numbers or names separated by commas. Choose ports and a new private folder. The default is Glance on port 18081. Review each saved JSON, including image references, storage, limits and networking. Paste the matching full plan ID to start that app or press Enter to skip it. Each confirmation allows the listed image downloads and the selected local project. Download and startup time depends on the connection and app.

| App and guide | Menu name | Command for status or maintenance | Port |
| --- | --- | --- | ---: |
| [Glance](glance-module.md) | glance | glance | 18081 |
| [Uptime Kuma](kuma-module.md) | uptime-kuma | kuma | 13001 |
| [Beszel](beszel-module.md) | beszel | beszel | 18090 |
| [Stirling-PDF](stirling-pdf-module.md) | stirling-pdf | stirling | 19000 |
| [Paperless-ngx](paperless-ngx-module.md) | paperless-ngx | paperless | 18010 |
| [AFFiNE](affine-module.md) | affine | affine | 18020 |
| [Nextcloud](nextcloud-module.md) | nextcloud | nextcloud | 18030 |
| [Firefly III](firefly-iii-module.md) | firefly-iii | firefly | 18040 |
| [Vaultwarden](vaultwarden-module.md) | vaultwarden | vaultwarden | 18050 |
| [Karakeep](karakeep-module.md) | karakeep | karakeep | 18060 |
| [Immich](immich-module.md) | immich | immich | 18070 |

The printed local URL opens the application. Wait for initialization, then verify the page and follow the app guide for accounts, backup and recovery. The Glance demonstration includes a deliberately unavailable monitor. Kuma includes a sample monitoring target. Container startup alone cannot establish that login, storage or backup works.

## Plan now and start later

These examples use two apps and change Glance to port 19381. The first command reads local Docker information and saves plans. The second uses those exact unused plans and asks for confirmation.

```powershell
python -I -B homelab_cli.py start --apps glance,kuma --root "C:\HomeLabTrial" --port glance=19381 --plan-only
python -I -B homelab_cli.py start --apps glance,kuma --root "C:\HomeLabTrial" --resume
```

On Linux substitute `"$HOME/HomeLabTrial"` for the Windows folder. To start just a skipped app, specify only that app with `--resume`. Use a new folder for different settings. Plans are tied to this toolkit, local engine and storage path.

## After setup

Keep the private folder and matching toolkit. Plans are named after the menu entry, such as `uptime-kuma.json`. Docker named volumes live in Docker's storage location. Choosing a folder changes bind-mounted paths and project files. It does not move named volumes or apply a separate catalog settings file.

```powershell
python -I -B homelab_cli.py glance status --plan "C:\HomeLabTrial\glance.json"
python -I -B homelab_cli.py glance stop --plan "C:\HomeLabTrial\glance.json" --confirm FULL_PLAN_ID
python -I -B homelab_cli.py glance up --plan "C:\HomeLabTrial\glance.json" --confirm FULL_PLAN_ID
```

Replace `FULL_PLAN_ID` with the reviewed `plan_id`. A failure stops subsequent launches. Already started projects remain in place. If the project directory exists, keep it and use the status command and [troubleshooting guide](troubleshooting.md). Never delete a database volume to retry. If an image download failed before the app directory was created, fix connectivity or disk space and resume just that app.

[Platform limitations](release-support.md) · [All modules](README.md) · [Backup and recovery](maintenance-guide.md) · [Release status](production-acceptance.md)

## When a project does not open

- **Memory or swap check fails** — Vaultwarden and Karakeep need both limits enforced. Check `docker info --format '{{.MemoryLimit}} {{.SwapLimit}}'` in the engine running the kit. If either value is false, choose a compatible engine or omit these two apps. This check runs before creating new plans or pulling images.
- **The container starts but the URL times out** — Keep the plan. Check the app’s status and port in its original engine. Use `docker ps --format "table {{.Names}}\t{{.Ports}}\t{{.Status}}"` and open the listed 127.0.0.1 URL from Windows. Verify the distribution is running and the port is free on Windows. Use the recorded plan to stop or restart existing projects. The menu’s resume option only starts unused plans.
- **Vaultwarden or Karakeep** — Guided setup adds a small TCP listener called `web`. Only its loopback port is published. It runs Node from the same pinned browser image already used by the profile, with a 96 MiB memory limit, no capabilities and no mounted application files. The app and its dependencies remain on an internal bridge. The separate recovery fixtures retain their original network layout.
- **Using WSL** — The startup HTTP probe runs inside Ubuntu. Confirm the printed address in Windows as well. A route through a desktop engine may behave differently on Windows Server. Keep all ports private.
