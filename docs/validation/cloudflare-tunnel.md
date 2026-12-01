# Public-access documentation and optional tunnel validation

Observed on the reference Windows Docker Desktop host on 2026-12-01. This covers route handoff, offline connector compatibility and read-only existing-route checks. It does not certify a new authenticated tunnel deployment.

## Passed evidence

- The official release was 2026.11.2. Registry inspection resolved the locked multiarchitecture digest and Linux amd64/arm64 entries; manifest presence is not ARM64 runtime evidence.
- Both examples were disabled by default. Focused tests rejected unknown secret fields, unsafe origins, implicit admin exposure, duplicate/shadowed selections and plan/image/TLS drift.
- Installed Windows binary 2026.7.3 accepted synthetic ingress JSON and matched its specific status path. Its native readiness command succeeded against the existing connector.
- Pinned Linux-amd64 container 2026.11.2 accepted the same fixture and matched the specific path, hostname root and unmatched-host 404 rule. Each disposable invocation used `--network none`, read-only storage, UID/GID 65532, dropped capabilities and bounded resources. No credential or enrollment command was used.
- The optional Compose graph passed `docker compose config --quiet` with its explicit profile and a synthetic noncredential secret file. The image exposed `--token-file`; the template requested no host port or Docker socket.
- A private native plan selected three existing application routes: notes, documents and development. Their loopback roots responded, and fresh selected-rule verification matched 3/3 with correct origin options, relative order, final fallback and connector readiness.
- All 57 original container records retained their state, start time, bindings and restart count. The trial changed no service registration, credential, DNS record, Access policy, application setting or route.

Actual identities, fixtures, plans and results remain outside Git. Console output contained fingerprints/counts/booleans rather than hostnames, network names or credential paths. Synthetic token JSON is deliberately not a valid connector credential or installation example.

## Remaining boundaries

Fresh local checks still failed for Glances and the legacy office origin. They were excluded from the selected healthy-route plan and were not restarted or republished.

The new Compose connector was rendered and validated offline only. No dedicated account tunnel/token was supplied or activated. Real token-file readability, authenticated edge enrollment, service-alias reachability, restart recovery, throughput and resource sizing remain fresh-deployment gates.

Provider DNS/Access policy, every real request path and independent clients remain unverified. Configuration correspondence keeps `public_access_accepted` false. Authentication, actual socket upgrades/reconnect, uploads, native clients and TURN need their own tests.

Linux/macOS/ARM64 runtime certification, fresh native registration, inline-token migration, automatic provider writes, VPN setup, SMTP and OAuth provisioning are outside this milestone.

## Regression gate

Focused tests cover disabled defaults, deterministic plans, secret references, no provider control, administration policy, TLS/Host drift, origin scope, missing/5xx/regex gates and private console output. The Phase 8 validator checks these artifacts, both examples and the immutable image reference. Publishing additionally requires the full six-job regression matrix and publication scan on the exact commit.
