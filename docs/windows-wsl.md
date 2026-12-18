# Run HomeLab in Ubuntu on Windows

Use this route on a fresh x64 Windows machine with Ubuntu 24.04 in WSL 2. Windows opens the launcher and your web browser. Ubuntu runs Python, Docker Engine, Compose and the applications. You can still use [Start-HomeLab.cmd with Docker Desktop](local-install.md) on a separate native installation.

Choose **one engine** for a given installation. Use a dedicated distribution with no Docker Desktop or Rancher Desktop integration. If a desktop engine already serves other apps, leave it alone and use a separate test machine. WSL distributions can share Windows ports and system resources. A new distribution alone cannot guarantee isolation from existing work.

## Prepare a fresh machine once

1. In an administrator PowerShell window, install Ubuntu using [Microsoft's WSL instructions](https://learn.microsoft.com/en-us/windows/wsl/basic-commands). Restart Windows if prompted.

   ```powershell
   wsl.exe --install -d Ubuntu-24.04
   wsl.exe --list --verbose
   ```

2. Check that the distribution reports version **2**. Open Ubuntu and create an ordinary Linux account when prompted. Use a new distribution if that name is already occupied. Do not overwrite an existing installation.

3. In Ubuntu, check that [systemd](https://learn.microsoft.com/en-us/windows/wsl/systemd) is running as process 1. If it is, install Ubuntu's packages and grant Docker access only to the trusted owner of this test machine. Membership in the [Docker group grants root-level privileges](https://docs.docker.com/engine/install/linux-postinstall/).

   ```bash
   ps -p 1 -o comm=
   sudo apt-get update
   sudo apt-get install docker.io docker-compose-v2 python3 ca-certificates
   sudo systemctl enable --now docker
   sudo usermod -aG docker "$USER"
   exit
   ```

4. Open a new Ubuntu session. Check the engine as your ordinary user, without `sudo`. Keep the session open during the trial.

   ```bash
   id -nG
   docker context show
   docker info --format '{{.OSType}} {{.Architecture}} {{.MemoryLimit}} {{.SwapLimit}}'
   docker compose version
   docker ps -a
   ```

   Expect the `docker` group, the `default` context, `linux x86_64 true true` or `linux amd64 true true`, Compose v2 or newer and an empty container list. If other projects appear, confirm the engine and distribution before proceeding. The launcher installs nothing and never switches Docker contexts.

## Launch from Windows

**Keep one Ubuntu terminal open while you use the apps.** You can minimize it. Closing the last session can let WSL shut down even while Docker services are running, as [Microsoft explains](https://devblogs.microsoft.com/commandline/systemd-support-is-now-available-in-wsl/). If a working page becomes unavailable after you close Ubuntu, open the same distribution, wait for the engine and check the existing project before starting a new install.

Use a kit that contains both **Start-HomeLab-WSL.cmd** and **Start-HomeLab-WSL.ps1**. The original v1.0.0 ZIP predates these two launchers. Verify the checksum of the matching download and extract it to a local Windows drive. Open PowerShell in the extracted folder. If Windows marks the PowerShell file as downloaded, review it before using `Unblock-File -LiteralPath .\Start-HomeLab-WSL.ps1`. Follow any organization policy that requires signed scripts.

```powershell
.\Start-HomeLab-WSL.ps1 -Check
.\Start-HomeLab-WSL.ps1 -Version
.\Start-HomeLab-WSL.ps1 -Catalog
```

Double-click **Start-HomeLab-WSL.cmd** for the interactive menu. It uses the default user of `Ubuntu-24.04`. Select Glance first, review the local port and read the saved JSON plan. Paste the full plan ID to approve its image downloads and startup. Press Enter to skip it. Open the printed URL in Windows, usually [http://127.0.0.1:18081](http://127.0.0.1:18081). Check that the dashboard loads. Use sample data and keep these trials private.

The launcher places plans and bind-mounted data under `~/HomeLabLocal` on the [Linux filesystem](https://learn.microsoft.com/en-us/windows/wsl/filesystems). Only the kit is read from the Windows drive. Docker named volumes and images live in the Ubuntu engine's storage. Keep the kit, distribution, user and plan files together for future maintenance.

### Plan first or select a different user

The command file is interactive only. The PowerShell script accepts named options. Replace `alex` and the distribution with your actual values. The first command writes plans without downloading images. The second asks for confirmation separately for each unused plan.

```powershell
$target = @{ Distro = 'Ubuntu-24.04'; User = 'alex'; RootName = 'Trial A'; Apps = 'glance,uptime-kuma' }
.\Start-HomeLab-WSL.ps1 @target -PlanOnly
.\Start-HomeLab-WSL.ps1 @target -Resume
```

Use a new folder name each time you create fresh plans. `-RootName` accepts one folder directly under the Linux home directory. `-Resume` requires the same engine, toolkit, user and folder and only applies to apps whose project directory has not yet been created. With `-Apps`, the wizard uses default ports. Omit it for interactive port selection.

## Check, stop and restart

Run other [CLI maintenance commands](local-install.md#after-setup) in Ubuntu as the same user. Change into the original extracted kit first. Keep it at the same path because AFFiNE checks the absolute path of a mounted fixture. Replace the example path and folder name as needed.

```bash
cd '/mnt/c/HomeLab/kit'
plan="$HOME/HomeLabLocal/glance.json"
python3 -I -B homelab_cli.py glance status --plan "$plan"
python3 -I -B homelab_cli.py glance stop --plan "$plan" --confirm FULL_PLAN_ID
python3 -I -B homelab_cli.py glance up --plan "$plan" --confirm FULL_PLAN_ID
```

Replace `FULL_PLAN_ID` with the reviewed ID. Check Windows browser access again after restart. Keep backups outside the distribution before any reset or removal. Enabling Docker with systemd starts it when Ubuntu boots. This launcher does not arrange Windows startup or keep WSL running indefinitely.

## Troubleshooting

- **Check fails** — Confirm the chosen distribution and user. Check `systemctl status docker`, the default local socket and group membership in Ubuntu. A remote context, Docker environment override, root login or missing memory or swap enforcement blocks setup. Leave resource protections enabled.
- **The page does not open** — Check app status and try the printed loopback address from Ubuntu and Windows. If only Windows fails, check WSL localhost forwarding and port conflicts. Keep the binding on `127.0.0.1`. Avoid firewall exceptions, public tunnels and wildcard bindings.
- **Restart after stopping** — Allow up to 70 seconds for a stopped project to release its previous port. A remaining conflict stops the restart. Leave other listeners alone.
- **Startup was interrupted** — Keep the plan and any created project directory. Follow the [troubleshooting guide](troubleshooting.md) before trying again. See [platform support](release-support.md) for the scope of validation.
