# Clean Windows installation and recovery

This guide separates the private CLI bootstrap from a full Windows Docker Desktop recovery. The bootstrap works without a system Python installation. It does not install Docker, enable Windows features, accept third-party licenses, change PATH, stop services or reboot. Use a separate Windows PC or disposable VM for the full exercise. Do not replace working production data with test content.

## 1. Prepare a disposable target

Use Windows amd64 and native 64-bit Windows PowerShell 5.1 or PowerShell 7. Review the current [Docker Desktop requirements](https://docs.docker.com/desktop/setup/install/windows-install/) and [WSL installation instructions](https://learn.microsoft.com/en-us/windows/wsl/install). Docker Desktop is not supported on Windows Server; the hosted Windows Server bootstrap job therefore does not certify Windows desktop application recovery. A VM needs supported nested virtualization and sufficient spare memory/storage; do not assume a hosted runner supplies it.

On the disposable PC, install Git and Docker Desktop from their official distributors, enable the supported WSL 2 backend and Linux containers, and complete any required restart. These are owner operations; the scripts never elevate or perform them on the current server. Keep the source PC running while testing recovery.

Obtain the reviewed release checkout, for example after this prerelease is published:

```powershell
git clone --branch v0.10.0-alpha.2 --depth 1 https://github.com/RahulSinghParmar/HomeLab-SelfHosting.git
Set-Location HomeLab-SelfHosting
git rev-parse HEAD
```

Compare the commit with the release before executing it. If Git is unavailable, extract the release's source archive and review its origin first. The bootstrap itself requires neither Git nor an existing Python installation.

## 2. Prepare the private CLI

Choose an existing local storage parent outside every Git checkout. These example directories belong only to the new test installation:

```powershell
New-Item -ItemType Directory -Path 'C:\HomeLab Private'
.\setup-windows.ps1
.\setup-windows.ps1 -Action Prepare -RuntimeRoot 'C:\HomeLab Private\Python 3.14.10'
.\setup-windows.ps1 -Action Run -RuntimeRoot 'C:\HomeLab Private\Python 3.14.10' --version
.\setup-windows.ps1 -Action Run -RuntimeRoot 'C:\HomeLab Private\Python 3.14.10' doctor --json
```

`Inspect` (the default) only reports command availability. `Prepare` downloads the reviewed [official CPython 3.14.10 amd64 embeddable package](https://www.python.org/downloads/release/python-31410/), checks its exact size/SHA256 and validates every extracted file before running it. [The reviewed pin](../modules/portability/windows-runtime.json) records provenance and archive bounds. A private directory ACL allows its owner, SYSTEM and Administrators. It refuses foreign directories, Git storage, links/junctions, permissive permissions and altered files. No executable is downloaded from a moving `latest` URL.

For offline preparation, transport that exact upstream ZIP separately and add `-Archive 'D:\Trusted Downloads\python-3.14.10-embed-amd64.zip'` to `Prepare`. It must match the same reviewed checksum. Offline Python does not supply container images, application backups or recovery keys. Store those separately using the application-specific recovery guide.

`Run` verifies the cached ZIP and every runtime file on each invocation, then uses Python's isolated mode. Only the reviewed checkout is added to the import path; the caller's working directory remains intact. No pip, user packages, profile or system PATH changes are needed. Keep the original [thin launcher](../bootstrap.ps1) when you already have a suitable system Python. Do not install project packages into this embedded runtime.

New runtime files receive explicit private ownership, including when an elevated account's default file owner would be the Administrators group. Existing files with unexpected owners or broader permissions are refused without automatic repair.

Rerunning `Prepare` reuses verified files. Missing complete extraction entries can resume from the verified ZIP. Partial or modified existing files, incomplete downloads and unknown files are preserved and refused; inspect them and select a new versioned runtime directory instead of deleting ambiguous state. This is not arbitrary power-loss recovery. Runtime updates require a reviewed new pin and separate directory; existing caches are never silently upgraded.

## 3. Select storage and review the plan

```powershell
.\setup-windows.ps1 -Action Run -RuntimeRoot 'C:\HomeLab Private\Python 3.14.10' configure --output 'C:\HomeLab Private\settings.json'
.\setup-windows.ps1 -Action Run -RuntimeRoot 'C:\HomeLab Private\Python 3.14.10' validate --config 'C:\HomeLab Private\settings.json'
.\setup-windows.ps1 -Action Run -RuntimeRoot 'C:\HomeLab Private\Python 3.14.10' plan --config 'C:\HomeLab Private\settings.json' --check-host --json
```

Choose the replacement PC's actual installation, media and backup locations; do not reuse another owner's drive letters blindly. The wizard/planner validates choices and makes no application deployment. Resolve missing drives, memory/port conflicts and Docker readiness first. A path string is not proof of the correct physical disk. Confirm volume identity manually before recovery.

## 4. Recover actual synthetic content first

Start with [Paperless-ngx](paperless-vault.md), whose independent Linux clean-runner recovery already has bounded release evidence. On Windows, follow its existing module/vault commands with the private CLI above in place of `python -m homelab`. Read each module's plan and exact-confirmation gate. Use dedicated new installation/data/backup roots, separate loopback ports, pinned compatible images and a synthetic document backup; never select the production project. Supply the vault password independently of the encrypted repository. Do not include a real key or decrypted content in Git, CI artifacts or public evidence.

Required clean-Windows acceptance is still open:

| Check | Required proof |
| --- | --- |
| New machine | Windows edition/build, amd64, Docker Desktop/WSL versions, reviewed source commit; no copied live Docker VM |
| Installation | Wizard choices, actual local Linux engine, free disk/RAM, collision-free ports and successful dedicated deployment |
| Recovery | Independently supplied key, full encrypted repository check, nonempty original document checksum and metadata after import |
| User experience | Real browser sign-in, search, preview and download of the synthetic PDF |
| Restart | Stop/start, then a separately authorized Windows reboot; same content and healthy application afterward |
| Faults | Wrong key refused without overwrite; missing storage and insufficient budget refused; existing content remains intact |
| Measurements | Snapshot age plus full installation/recovery elapsed time, with provisioning/image pulls included or separately stated |
| Cleanup | Retain evidence/backups, remove only the explicitly owned disposable project; production is unchanged |

Only after the first complete application passes should other modules join the Windows matrix. Public DNS, VPN, Cloudflare enrollment, native services, GPU access and restored account identities have separate prerequisites and do not become valid because the CLI starts.

## Evidence and next gate

The [native bootstrap test](../tests/Test-WindowsBootstrap.ps1) exercises real official runtime files under Windows PowerShell 5.1 and PowerShell 7, with system Python removed from PATH. It covers spaces/relative arguments, exit codes, idempotence, incomplete extraction, tampering, foreign paths and preserved content. The [CI workflow](../.github/workflows/validate.yml) runs it without setup-python on separate Windows Server jobs. Proofs explicitly retain `clean_windows_os_tested: false`, `application_recovery_tested: false` and `phase9_complete: false`.

The next full recovery gate needs an owner-selected fresh PC or VM. On a host where Hyper-V authorization is unavailable, VM creation requires a Windows administrator; sandbox permission does not grant Hyper-V management rights. No local VM is created automatically and no production Docker/WSL shutdown is part of this guide. Keep pending full-OS evidence visible in the [validation record](validation/windows-bootstrap.md).
