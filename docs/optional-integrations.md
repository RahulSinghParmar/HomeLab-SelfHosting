# Optional VPN, SMTP and OAuth configuration

These three integrations are independently optional and disabled in the [settings example](../modules/optional-integrations/settings.example.json). The coordinator validates settings, creates private plans and renders an owner handoff. Diagnostics check an existing Tailscale route, SMTP TLS or public identity metadata. Application settings and provider accounts remain owner-operated.

The [validation record](validation/optional-integrations.md) separates transport and metadata checks from actual private access, email delivery and sign-in. This module does not install a mail server or identity gateway.

## Prepare a private plan

Save an edited copy of the example in a protected directory outside Git. Use absolute paths to separate credential files; do not paste passwords or client secrets into settings. On Windows use an owner-restricted directory. On Linux/macOS use an owner-only directory such as mode `0700` and credential files such as `0600`.

```powershell
python -m homelab optional-integrations validate --settings D:\HomelabPrivate\integration-settings.json
python -m homelab optional-integrations plan --settings D:\HomelabPrivate\integration-settings.json --output D:\HomelabPrivate\integration-plan.json
python -m homelab optional-integrations render-handoff --plan D:\HomelabPrivate\integration-plan.json --output D:\HomelabPrivate\integration-handoff.json
```

Use suitable absolute paths on other platforms. Output requires an existing protected parent and a new `.json` filename; Git, link/junction and overwrite guards apply. The handoff contains enabled sections only. Console summaries omit hostnames, mailbox addresses and credential paths. Files remain private because plans contain installation topology.

Set only the sections you intend to configure to `enabled: true`. Unknown fields and inline credentials are rejected. Credential references are checked for path safety but their contents, existence and file permissions are not certified or read by these diagnostics. Recreate the plan after edits; edited plans fail fingerprint validation. A disabled feature cannot run its diagnostic.

## Private access with native Tailscale

Keep the existing native service as lifecycle owner. New machines enroll with their own identity through the upstream client; never clone another node's keys. This handoff supports one HTTPS Serve root forwarding to an HTTP `127.0.0.1` application root. It cannot enable Funnel, an exit node or subnet advertisements. It does not attest that pre-existing tailnet policy or routing preferences are safe.

Enter the actual lowercase `.ts.net` device hostname and a verified local origin. A shared reverse proxy may require a different Host header than the tailnet hostname. Audit that boundary before choosing it:

```powershell
python -m homelab optional-integrations vpn-audit --plan D:\HomelabPrivate\integration-plan.json --output D:\HomelabPrivate\vpn-audit.json
```

The audit reduces native status/Serve metadata and probes the origin with the tailnet Host header, without following redirects. A matching route plus HTTP 2xx/3xx/401/403 passes only the local response check. It does not prove certificates, remote reachability, application login or authorization. Missing state, Funnel enabled, route mismatch or an unavailable/404/5xx origin returns exit code `2` while retaining the diagnostic file.

The handoff provides reviewed command arguments, never executes them. For a new or deliberately replaced root, the equivalent owner command is:

```powershell
tailscale serve --bg --https=443 http://127.0.0.1:8081
```

The port is illustrative; use the selected application's verified port. Review `tailscale serve status --json` privately first: this command can replace an existing root. Record the old target and restore only that selected route if validation fails. Avoid a global Serve reset on a shared node. The upstream [Serve reference](https://tailscale.com/docs/reference/tailscale-cli/serve) explains background persistence and scoped removal.

Review the owner-managed [tailnet policy](https://tailscale.com/docs/reference/syntax/policy-file): select the intended users/devices and destination TCP 443, account for existing broad grants and test both allowed and denied identities. The module does not export or change ACLs/grants. From another device/network, test the actual HTTPS URL, application authentication, selected workflows and reconnect. Keep `acl_verified` and `remote_device_verified` false until those independent checks exist.

The reference host's existing root returns 404 for the tailnet hostname. A direct dashboard origin responded locally and a candidate handoff is ready privately; no Serve change was applied. Choosing a dashboard root also does not publish every application through that root: browser links still need their own reachable URLs.

## Outbound application email

Configure an existing provider in each supported application's installed-version UI or documented settings. Typical Gmail choices are `smtp.gmail.com:587` with mandatory STARTTLS or port `465` with implicit TLS. Use the mode your provider documents; never disable certificate checks or fall back to plaintext. See Google's [SMTP protocol guide](https://developers.google.com/workspace/gmail/imap/imap-smtp).

For accounts supporting app passwords, Google requires 2-Step Verification and documents availability constraints in its [app-password guide](https://support.google.com/accounts/answer/185833). An app password, an OAuth client secret and an AI API key are separate credentials. Use a dedicated credential and keep local account recovery available. Some providers require OAuth-based SMTP; this password-reference handoff does not implement that authentication.

```powershell
python -m homelab optional-integrations smtp-probe --plan D:\HomelabPrivate\integration-plan.json --output D:\HomelabPrivate\smtp-transport.json
```

The probe performs EHLO, certificate-verified TLS with a TLS 1.2 minimum, EHLO after STARTTLS, and QUIT. It uses no username/password and sends no AUTH, MAIL, RCPT or DATA. Missing STARTTLS or failed transport returns exit code `2`; success proves transport only. Credential authentication, provider limits, sender authorization, spam placement and delivery remain unverified.

Copy the selected host/port/TLS/sender into the application's documented fields and supply its private credential separately. Do not assume arbitrary applications implement `_FILE` variables or consume this handoff directly. An actual test email requires a chosen recipient and an explicit owner action in the application. Verify receipt and application logs without publishing addresses or provider banners. Do not repurpose this diagnostic as a recurring mail job.

## Optional application sign-in

Choose native application support first. A reverse-proxy identity gateway is a separate deployment with its own session, callback and client-compatibility requirements. Unsupported applications stay on their existing authentication; code-server settings sync and Coolify repository access are separate integrations from application sign-in.

Each profile records the application ID, canonical HTTPS root, exact callback, credential-file references and identity scopes. The example callback paths are illustrative and are not certified AFFiNE, Coolify or other application endpoints. Confirm the callback from the installed application's documentation/UI before setting `callback_confirmed: true`. Register that exact URI in the owner account; the validator requires a callback on the same HTTPS origin and refuses query strings, fragments and embedded credentials.

Use authorization code flow, state validation and PKCE S256. OIDC additionally requires nonce and normal issuer/audience/signature/token validation by the application's maintained authentication library. The handoff records requirements; it implements no browser login, token validation or gateway. Retain a tested local administrator/break-glass login before changing sign-in methods.

| Provider | Profile and allowed scope | Diagnostic boundary |
| --- | --- | --- |
| OIDC, including Google | Exact issuer; `openid`, optionally `profile` and `email` | One bounded HTTPS discovery GET; exact issuer, HTTPS endpoint and code/PKCE metadata checks |
| GitHub user OAuth | No OIDC issuer; selected `read:user` / `user:email` scopes | Offline documented endpoint handoff only; no account or token request |

GitHub user OAuth is distinct from GitHub Actions workload OIDC. Repository/admin scopes are outside this identity-only workflow. Follow the [GitHub authorization guide](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps) and [Google OIDC guide](https://developers.google.com/identity/openid-connect/openid-connect) for provider-specific registration and application behavior.

```powershell
python -m homelab optional-integrations oauth-check --plan D:\HomelabPrivate\integration-plan.json --profile notes-oidc --output D:\HomelabPrivate\identity-check.json
```

OIDC discovery follows no redirects, sends no client ID/secret and does not fetch returned authorization/token/JWKS URLs. Missing S256 metadata keeps the CLI gate open with exit code `2`, even if discovery otherwise passes; it does not prove the provider lacks support. GitHub's result is explicitly offline. Neither result certifies a registered callback or authenticated login.

After owner configuration, use a separate browser session for a successful sign-in, sign-out and expired-session test. Check denied users, account linking, callback behavior through public/private access and recovery login. Email claims alone do not implement an allowlist; verify provider/app policy actually restricts the intended identities.

## Recovery and acceptance

Keep private plans, previous application settings and callback/provider records in the encrypted recovery kit. Store provider/account recovery codes offline under owner custody. Re-enroll replacement Tailscale nodes and separately review any restored node identity. Rotate lost SMTP or OAuth secrets in the provider and selected application; do not place them in release artifacts.

This milestone is complete as a configuration and diagnostic toolkit. Production acceptance remains per application: reviewed VPN policy plus a second device, an explicitly sent and received application email, or an independently authenticated sign-in with denied-user and recovery checks. See [public access](public-access.md) and [platform limits](platform-support.md).
