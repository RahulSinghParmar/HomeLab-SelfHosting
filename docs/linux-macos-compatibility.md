# Linux and macOS compatibility

The Phase 9 POSIX milestone tests the exact candidate commit on native Linux amd64/ARM64 and macOS Intel/Apple Silicon, using CPython 3.12 and 3.14. These eight cases complement the earlier [tagged-source rehearsal](portability.md), which independently restores Paperless on Linux amd64. They do not certify every application, Docker Desktop on macOS, GPU access or whole-machine recovery.

## Start with an existing interpreter

Install a supported CPython through your operating system's supported distribution or the [official Python downloads](https://www.python.org/downloads/). The launcher does not install packages, replace system Python, elevate, change profiles, start daemons or change the caller's working directory.

From the reviewed checkout:

```sh
sh ./bootstrap.sh --version
sh ./bootstrap.sh doctor --json
sh ./bootstrap.sh configure --output /absolute/private/settings.json
sh ./bootstrap.sh plan --config /absolute/private/settings.json --json
```

Create a suitable private output parent outside Git first. Choose actual local installation, database, media and backup paths in the wizard; example paths are not storage reservations. Missing storage and unsupported optional application targets remain blocked.

The launcher checks `python3`, `python`, then `python3.14`, `python3.13` and `python3.12`. This handles a valid versioned installation alongside an older default interpreter. To choose a virtual environment or another existing executable explicitly:

```sh
HOMELAB_PYTHON='/absolute/path with spaces/venv/bin/python' sh ./bootstrap.sh --version
```

`HOMELAB_PYTHON` names one executable, not a shell command or a string of arguments. An empty, invalid or too-old explicit selection exits with code 2 instead of falling back silently. Both the version probe and CLI use [Python isolated mode](https://docs.python.org/3/using/cmdline.html#cmdoption-I) and suppress bytecode writes. `PYTHONHOME`, `PYTHONPATH`, the current directory and user site packages do not provide startup imports. The selected interpreter and reviewed checkout remain trusted inputs; this is not an operating-system sandbox.

The original `python -m homelab` entry point remains available inside the checkout. The explicit interpreter option applies to the POSIX launcher; [the private Windows runtime](windows-clean-install.md) has its own workflow.

## Native test coverage

The [manual workflow](../.github/workflows/phase9-posix-compatibility.yml) selects actual amd64 and ARM64 hosts using the [GitHub runner specifications](https://docs.github.com/en/actions/reference/runners/github-hosted-runners). It checks kernel and interpreter architecture rather than substituting emulation. Each case runs 28 checks:

The declared hosts are Ubuntu 24.04 and macOS 15. Results do not certify every Linux distribution or macOS release.

- Native shell startup, explicit paths with spaces, versioned fallback and real Python 3.11 rejection.
- Missing/invalid/empty interpreter refusals and isolation from poisoned Python import variables.
- Relative settings, configuration-file wizard input, preserved exit codes, offline planning and partial supported selection.
- Actual 0700/0600 ownership/mode checks, atomic no-overwrite publication, symlink/hardlink refusal and preserved broad-permission failures.
- Cross-process nonblocking locking/release and a real process exit after the committed content journal boundary, followed by resume with identical secret/content.
- Missing-parent and low-memory-budget refusals, actual host memory, loopback TCP/UDP discovery, local Docker readiness and refusal to contact an overridden Docker endpoint.

The workload creates synthetic files only in a new private runner directory. The Docker probe uses a separate empty client configuration and performs read-only local checks. An actual loopback trap confirms the override guard does not connect. No application container is launched by this workflow. No passwords, recovery keys, hostnames, addresses, port numbers or document contents enter its reduced proof.

Case sensitivity and available-memory facts remain observations. macOS available RAM stays unknown until a separate accounting adapter is validated. Actual temporary-filesystem behavior is evidence for that tested filesystem only; external disks, SMB/NFS, exFAT, extended ACLs, ownership mappings, backup media and physical failures need separate validation.

## Run and inspect evidence

```sh
gh workflow run phase9-posix-compatibility.yml --ref REVIEWED_BRANCH_OR_TAG
python -m homelab portability verify-posix \
  --reports /absolute/private/downloaded-reports \
  --controller-sha EXACT_COMMIT \
  --output /absolute/private/posix-summary.json
```

Download the eight `posix-proof-*` artifacts into separate subdirectories; each contains `posix-proof.json`. Verify with the same source checkout that produced them. The validator rejects missing/duplicate targets, mixed source hashes, incorrect interpreter versions, missing checks, content differences and application/production overclaims. Native proofs last fourteen days in Actions, and the summary lasts thirty. Release evidence provides the durable sanitized result; confirm its exact run/commit identity and artifact digests.

## Remaining application and machine tests

Linux amd64 retains the separately keyed, independent-host [Paperless recovery workflow](portability.md). Native Linux ARM64 CLI/host probes do not certify ARM64 application images or the encrypted recovery toolchain. macOS requires an owner-operated Mac with an actual compatible local Linux-container runtime for application installation/restart/restore testing. A Linux or macOS VM containing only the CLI is not full application recovery.

Fresh Windows desktop recovery, broader application/platform coverage, actual missing drives, uncached registry recovery, interrupted database upgrades, physical power loss and operator end-to-end recovery time remain open. The [validation record](validation/posix-compatibility.md) keeps these boundaries separate; Phase 9 remains incomplete.
