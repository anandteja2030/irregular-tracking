# Stage 11 — Authentication, authorization and privacy

Authentication is on by default (`NEURAL_AUTH_MODE=on`). The backend checks
every protected request; the console only hides surfaces it knows the role
cannot use.

## Accounts and passwords

* Accounts live in the `users` table: username, display name, role, active
  flag, timestamps and a password hash.
* Passwords use PBKDF2-HMAC-SHA256 with 600,000 iterations and a random
  16-byte salt. The stored value is `pbkdf2_sha256$iterations$salt$hash`.
* No plaintext password is stored, returned by the API, written to the audit
  log or printed. Password policy: at least 10 characters, at most 256, no
  leading/trailing spaces, not a common default.
* A password change or reset revokes that account's sessions.

### First start

At startup, if no account exists, one administrator is created:

* `NEURAL_ADMIN_USERNAME` (default `admin`);
* `NEURAL_ADMIN_PASSWORD` (required to choose the password yourself).

If `NEURAL_ADMIN_PASSWORD` is not set, a random password is generated and
written to `data/admin_bootstrap.txt` with owner-only permissions. The server
log names the file, never the password. Sign in, change the password, then
delete the file. The file is gitignored.

## Sessions and cookies

* Login creates a random 256-bit token. Only its SHA-256 hash is stored in
  `auth_sessions`, with the CSRF token, expiry, client address and user agent.
* The console receives an HttpOnly, SameSite=Lax cookie `nc_session`. The
  readable `nc_csrf` cookie carries the double-submit token.
* `NEURAL_COOKIE_SECURE=1` (or `NEURAL_ENV=production`) marks cookies Secure.
  Use HTTPS in production; the API also sends HSTS when it sees HTTPS or
  `NEURAL_HTTPS_ONLY=1`.
* Session lifetime: `NEURAL_SESSION_HOURS` (default 12, range 0.25–168).
* API clients can request a Bearer token with `"issue_token": true` on login.
  Bearer clients do not need CSRF; cookie clients must send
  `X-CSRF-Token` equal to the `nc_csrf` cookie on every write.
* Logout revokes the session and clears both cookies.

## Roles and permissions

| Permission | Administrator | Security operator | Viewer | Auditor |
|---|---|---|---|---|
| `footage:read` | yes | yes | yes | yes |
| `footage:delete` | yes | no | no | no |
| `videos:upload` | yes | yes | no | no |
| `jobs:run` | yes | yes | no | no |
| `alerts:review` | yes | yes | no | no |
| `zones:manage` | yes | yes | no | no |
| `cameras:manage` | yes | no | no | no |
| `scenes:manage` | yes | no | no | no |
| `evaluation:write` | yes | yes | no | no |
| `users:manage` | yes | no | no | no |
| `audit:read` | yes | no | no | yes |
| `system:read` | yes | yes | yes | yes |
| `system:manage` | yes | no | no | no |

The matrix is in `src/auth/permissions.py`. Unknown writes require
`system:manage`; unknown reads still require an authenticated account.
Camera credentials are never readable through any permission: the database
stores only an alias, and the API rejects a URL, user name or password.

## Protected surfaces

* Camera management and scene profiles: writes need `cameras:manage` /
  `scenes:manage`.
* Video uploads: `videos:upload`.
* Historical footage, tracks, alerts, media and reports: `footage:read`.
* Alert review: `alerts:review`.
* Zone configuration: `zones:manage`.
* User administration: `users:manage`.
* Evaluation labels and benchmark runs: `evaluation:write`.
* Audit log: `audit:read`.
* Configuration, retention, purge and database maintenance: `system:manage`.

## Rate limits and upload validation

* General API limit: `NEURAL_RATE_LIMIT_PER_MIN` (default 300 per client per
  minute). Uploads: `NEURAL_UPLOAD_RATE_PER_MIN` (default 30).
* Login failures: `NEURAL_LOGIN_MAX_FAILURES` (default 5) inside
  `NEURAL_LOGIN_WINDOW_SECONDS` (default 300). A limited login returns 429 with
  `retry_after_s`; the correct password is also refused until the window
  passes.
* Uploads keep the existing layered validation: extension allowlist, declared
  MIME allowlist, magic-byte container check, extension/container agreement,
  real decode, streaming size cap and server-generated filenames.

## Audit log

Every mutation and every sign-in attempt is written to `audit_log` with:
timestamp, method, path, status, client address, actor, actor role and action
(for example `users:create`, `auth.login`, `denied`, `csrf_failed`). Request
bodies and passwords are never stored. Read it at `GET /api/v1/audit`
(`audit:read`) or on the Access & Audit page.

## Privacy and retention

* Accounts store only a username and an optional display name. No email,
  phone, address or biometric data is collected.
* No face recognition or biometric identity matching exists in the project.
* Expired sessions are deleted by retention. Audit rows follow
  `NEURAL_AUDIT_RETENTION_DAYS` (default 365; 0 keeps them).
* Session footage and uploads keep their existing retention controls.
* Deleting an account removes its sessions; audit rows keep the actor name as
  a historical record.

## Deployment notes

* Set `NEURAL_ADMIN_PASSWORD` (or read the bootstrap file), then change it.
* Set `NEURAL_COOKIE_SECURE=1` and serve over HTTPS.
* Keep `NEURAL_AUTH_MODE=on`. `off` exists only for an explicitly open,
  network-isolated deployment; it returns a local administrator to the console
  and keeps the optional `NEURAL_API_TOKEN` gate for writes.
* The in-memory rate limiter is per process. Multiple API instances need a
  shared limiter (for example at the reverse proxy).

## Hosted deployments

* On Render, set `NEURAL_ADMIN_PASSWORD` as a secret in the dashboard. The
  Free plan's filesystem is ephemeral, so the bootstrap file and accounts would
  be lost on restart; a persistent disk mounted at `/app/data` (or the secret
  password) keeps them. `render.yaml` already marks the password `sync: false`.
* Behind a TLS-terminating proxy set `NEURAL_COOKIE_SECURE=1`. The API sends
  HSTS when the forwarded protocol is HTTPS.

## Limits

* No multi-factor authentication, SSO, email invitations or self-service
  password reset. An administrator resets a password.
* No per-camera or per-session ACLs; permissions are role-wide.
* The audit log is append-only through the API but a database administrator
  can edit it directly.
