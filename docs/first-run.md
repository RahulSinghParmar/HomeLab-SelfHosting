# First run

For the current checkout, use [guided local installation](local-install.md) to launch selected applications. This page covers offline planning and verification of the previously published RC1 kit.

Start with a reviewed prerelease and offline planning. The general planner does not deploy the catalog. Individual application adapters have separate permissions, supported environments and recovery procedures. Keep your existing server running while learning the workflow.

## 1. Choose your environment

Read the [support matrix and module boundaries](release-support.md). Windows amd64 has a private CLI bootstrap; Linux/macOS need an existing Python 3.12 or later (tested lines: 3.12 and 3.14). Full macOS/ARM64 application recovery and fresh Windows desktop recovery remain unverified.

On Windows without Python, follow [private Windows setup](windows-clean-install.md). It does not install Docker or reboot. If script policy prevents a launcher from running, use an available Python interpreter; do not weaken the policy to follow this guide.

Obtain the reviewed source ZIP and `SHA256SUMS` from [the releases page](https://github.com/RahulSinghParmar/HomeLab-SelfHosting/releases). Verify the ZIP before extraction:

```powershell
Get-FileHash -Algorithm SHA256 .\HomeLab-SelfHosting-1.0.0-rc.1.zip
```

```sh
sha256sum HomeLab-SelfHosting-1.0.0-rc.1.zip
# macOS: shasum -a 256 HomeLab-SelfHosting-1.0.0-rc.1.zip
```

Compare the result with the matching `SHA256SUMS` line from the same trusted release. A checksum detects changed bytes; it does not establish the publisher's identity by itself. The ZIP contains a per-file `RELEASE-MANIFEST.json`. Source archives exclude your server settings, data, container images and recovery keys.

## 2. Open the extracted directory

Run these commands from the extracted project directory. Use `python3` or your selected interpreter's absolute path if that is the supported executable on your device. The isolated entry point does not require Python packages or an administrator terminal:

```sh
python -I -B homelab_cli.py --version
python -I -B homelab_cli.py catalog --json
```

The catalog lists selectable planning modules. It does not mean every module is production-supported on your machine.

## 3. Save private settings

Create a new private parent outside Git. On Windows, choose a location whose access permissions you have reviewed:

```powershell
python -I -B homelab_cli.py private-dir --path C:\HomelabPrivate
python -I -B homelab_cli.py configure --from examples/windows.settings.example.json --output C:\HomelabPrivate\settings.json
```

On Linux/macOS, choose an unused canonical directory:

```sh
python -I -B homelab_cli.py private-dir --path "$HOME/HomelabPrivate"
python -I -B homelab_cli.py configure --from examples/linux.settings.example.json --output "$HOME/HomelabPrivate/settings.json"
```

Use `examples/macos.settings.example.json` on macOS. These examples contain illustrative storage choices. Edit the saved settings for your actual service selection, drives, budgets and unused ports. `configure --output ABSOLUTE_NEW_JSON` without `--from` starts the interactive wizard. Settings contain paths and installation identity; keep them private and do not enter passwords or API tokens. Existing output files are refused.

## 4. Validate and review

```powershell
python -I -B homelab_cli.py validate --config C:\HomelabPrivate\settings.json
python -I -B homelab_cli.py plan --config C:\HomelabPrivate\settings.json --json
python -I -B homelab_cli.py doctor --config C:\HomelabPrivate\settings.json
```

Use the equivalent absolute settings path on Linux/macOS. The first two commands work offline. Doctor probes local prerequisites read-only and can return blocked when Docker, storage or a selected port is unavailable. Do not treat offline validation as a drive or application health check.

The plan retains `execution_allowed: false` and no deployment operations. Exit 0 confirms only the requested command's declared scope. Exit 2 means invalid input or detected blockers; read the report. Existing applications are not adopted or changed.

## 5. Choose one application

Open [the documentation hub](README.md) and read the selected module's guide, validation record and restore procedure. Begin with new isolated storage and synthetic content. Review the complete plan ID before a module-specific apply. Do not point a trial at production data or replace an existing Compose project.

Follow [daily operations](operations.md), [troubleshooting](troubleshooting.md) and [controlled updates/rollback](upgrade-rollback.md). Public routing is a separate opt-in step in [public access](public-access.md). The [production release checklist](production-release.md) explains why stable `1.0.0` remains blocked.

For an actual selected application install, rendered browser checks and controlled recovery, continue with [the new-user application walkthrough](new-user-walkthrough.md).

The automated [first-run rehearsal](../tools/release_user_trial.py) packages the exact clean commit twice, verifies the extracted bytes and runs version, catalog, private parent creation/refusal, configure, validation, deterministic planning, no-overwrite and blocked-release checks on Windows/Linux/macOS. It does not install Docker applications, test a GUI, reboot or replace the required independent new-user installation exercise.
