# New-user installation and upgrade recovery walkthrough

This route installs one isolated Glance dashboard, verifies the rendered application, exports its configuration and restores it into a different root. The separate update rehearsal uses an operator-managed YAML fixture to test a real Glance 0.8.6 to 0.8.8 image change, a controlled HTTP 503 health-check failure and fresh-root recovery using the old image and pre-upgrade configuration.

Existing services, domains, credentials, WSL settings and Docker resource ceilings are preserved. The catalog planner remains nonexecuting. This selected stateless application cannot certify database migration rollback, a clean operating-system installation or an independent novice user's experience. See [the evidence record](validation/operator-walkthrough.md).

## 1. Prepare reviewed source and private storage

Follow [First run](first-run.md) to verify the source ZIP and open the extracted project. Use Python 3.12 or later and an already working local Linux amd64 Docker engine with Compose. Docker access is powerful; use a trusted account. No command below installs Docker, changes script policy or exposes a public route.

Create a new parent outside Git. This command creates only one owner-restricted directory and refuses an existing directory; it never repairs permissions:

```powershell
python -I -B homelab_cli.py private-dir --path C:\HomelabTrial
```

Linux users can use an absent `$HOME/HomelabTrial` with the same command. Windows users without a supported interpreter should first follow [private Windows setup](windows-clean-install.md). Full macOS/ARM64 Docker application recovery remains outside this walkthrough's verified scope.

## 2. Plan and start one dashboard

Use an unused port and fresh root. These PowerShell commands are the human route; adapt absolute paths on Linux:

```powershell
python -I -B homelab_cli.py glance plan --root C:\HomelabTrial\glance --port 19381 --output C:\HomelabTrial\glance-plan.json
```

Review the returned limits, loopback binding, exact image and plan identity. On native Linux the plan also names the invoking UID/GID so private configuration stays readable without extra capabilities. Download only the pinned candidate image:

```powershell
docker pull --platform linux/amd64 glanceapp/glance@sha256:4d7445bc7971836858ffddee5d7501f1efbabb6e694a45b1dde1a789bb1943bb
$planId = (Get-Content -Raw C:\HomelabTrial\glance-plan.json | ConvertFrom-Json).plan_id
python -I -B homelab_cli.py glance up --plan C:\HomelabTrial\glance-plan.json --confirm $planId
python -I -B homelab_cli.py glance status --plan C:\HomelabTrial\glance-plan.json
```

The dashboard is limited to 128 MiB RAM, 0.5 CPU and 100 processes. It receives no Docker socket or credentials. Open `http://127.0.0.1:19381/home` on the host. Verify the visible **Visibility starts here** heading, **OK** for Dashboard self-check and **ERROR** for Expected unavailable fixture. That error is intentional synthetic content, not a broken server. Open **Operations**, verify **Deliberate operations**, and reload.

## 3. Check persistence and restore to another root

```powershell
python -I -B homelab_cli.py glance stop --plan C:\HomelabTrial\glance-plan.json --confirm $planId
python -I -B homelab_cli.py glance up --plan C:\HomelabTrial\glance-plan.json --confirm $planId
python -I -B homelab_cli.py glance export --plan C:\HomelabTrial\glance-plan.json --output C:\HomelabTrial\glance-export.json
python -I -B homelab_cli.py glance plan --root C:\HomelabTrial\restored --port 19382 --restore-config C:\HomelabTrial\glance-export.json --output C:\HomelabTrial\restore-plan.json
$restoreId = (Get-Content -Raw C:\HomelabTrial\restore-plan.json | ConvertFrom-Json).plan_id
python -I -B homelab_cli.py glance up --plan C:\HomelabTrial\restore-plan.json --confirm $restoreId
```

Repeat the page/status/navigation checks at `http://127.0.0.1:19382/home`. The export supports the certified starter configuration; it does not contain custom layouts, credentials, assets, databases or arbitrary production settings. A modified hash or unsupported template is refused.

For cleanup, stop each trial with its matching source/plan and then run `glance remove --plan PATH --confirm FULL_PLAN_ID`. Removal retains the private configuration, export and ownership state. Reusing a removed root is refused; recovery uses a new root.

## 4. Keep toolkit updates separate from application upgrades

Retain the previous reviewed source, private settings, plans and backups. Validate a copy of the same settings with the candidate source before using a new adapter; existing settings must not be rewritten as a side effect. The automated rehearsal executes old/candidate/old settings validation against the SHA256-locked `v1.0.0-alpha.2` source kit.

A module-owned starter has strict image/template/Compose checks. Do not edit its `compose.json` or pass it to the generic image updater. Use its export and a new reviewed module plan. An in-place ownership handoff needs a separate supported procedure.

## 5. Understand the application upgrade and failure rehearsal

The automated rehearsal creates a different disposable YAML Compose project, enables only that exact project/service in a private update policy and runs:

```powershell
python -I -B homelab_cli.py docker-updates audit --policy PRIVATE_POLICY --project EXACT_PROJECT --output NEW_PRIVATE_AUDIT.json
python -I -B homelab_cli.py docker-updates plan --policy PRIVATE_POLICY --audit NEW_PRIVATE_AUDIT.json --project EXACT_PROJECT --service dashboard --target-image EXACT_PINNED_TARGET --output NEW_PRIVATE_PLAN.json
python -I -B homelab_cli.py docker-updates apply --plan NEW_PRIVATE_PLAN.json --confirm FULL_PLAN_ID
```

The updater stops only the selected service, copies and hashes the reviewed configuration into private, disjoint recovery storage, changes one image field and validates the new service. The rehearsal checks actual binary versions and image IDs and repeats browser checks. A second candidate recreation uses a deliberately failing loopback HTTP 503 health probe. Its recovery journal must say `manual-recovery-required`; the tool must retain the failed target without automatically downgrading.

Recovery stops that write path, preserves its journal, copies the **first pre-upgrade backup** into another fresh root and launches the original pinned 0.8.6 image under a new project identity. It verifies exact configuration hashes, rendered content and restart persistence before removing only its own trial containers/networks. Private journals and files remain for review.

This failure is an injected health-gate failure. It is not an interrupted database migration, physical power loss or proof that an arbitrary application can safely downgrade. Application databases require their own consistent backup and same-version content recovery. See [upgrade/rollback policy](upgrade-rollback.md).

## Maintainer rehearsal

The [hosted workflow](../.github/workflows/operator-walkthrough.yml) runs the same CLI steps from a generated source ZIP on disposable Linux. It downloads only locked public source/recovery inputs; application/provider credentials are not injected. Browser requests are restricted to the synthetic dashboard. Only reduced JSON and three synthetic screenshots are uploaded; private CLI logs, Docker inventory and backup paths remain excluded.

The reference Windows rehearsal requires a clean reviewed Git checkout, an absent private work root, the published baseline ZIP and the locked Phase 9 readiness JSON. It briefly adds one bounded browser container. Check available capacity first; the tested local reference is not a clean Windows installation.

```powershell
python -I -B tools/operator_walkthrough_trial.py --execute --local-windows --work-root C:\HomelabTrial\automated --baseline-zip C:\HomelabTrial\HomeLab-SelfHosting-1.0.0-alpha.2.zip --recovery-review C:\HomelabTrial\phase9-readiness.json --output C:\HomelabTrial\operator-walkthrough.json
```

Verify a downloaded reduced proof with its exact release commit:

```powershell
python -I -B homelab_cli.py release verify-walkthrough --report C:\HomelabTrial\operator-walkthrough.json --controller-sha EXACT_COMMIT --output C:\HomelabTrial\walkthrough-review.json
```

Exit 0 confirms the 20 selected checks and explicit scope only. Stable release, independent human acceptance and database migration gates remain false. A separate new person must still follow the human instructions and record their platform, confusing steps and actual results before the independent-user gate can close.
