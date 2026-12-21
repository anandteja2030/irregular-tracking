# NEURAL COMMAND — Security and Privacy

## 1. Authentication

Authentication is on by default (`NEURAL_AUTH_MODE=on`). On first start one
administrator is created from `NEURAL_ADMIN_USERNAME` / `NEURAL_ADMIN_PASSWORD`;
without a password a random one is written to `data/admin_bootstrap.txt`
(owner-only, gitignored) and the server log names the file. Sign in at
`/login`, change the password on the Access & Audit page, then delete the
file.

Sessions are opaque random tokens stored as SHA-256 hashes in SQLite. There
is no JWT and no `SECRET_KEY` / `JWT_SECRET`; those variables are not read.
Cookies are HttpOnly and SameSite; set `NEURAL_COOKIE_SECURE=1` behind HTTPS.

Roles: administrator, security operator, viewer, auditor. Permissions are
checked by the API on every request. Camera credentials stay server-side
aliases.

`NEURAL_AUTH_MODE=off` is an explicit open mode for an isolated deployment;
the historical optional `NEURAL_API_TOKEN` write gate still applies there.

## 2. HTTPS and headers (Stage 16)

- `NEURAL_HTTPS_ONLY=1` redirects reads and refuses writes over plain HTTP.
- HSTS, CSP, `X-Content-Type-Options`, `X-Frame-Options: DENY`,
  `Referrer-Policy` and `Permissions-Policy` are set in production.
- Rate limiting returns HTTP 429 with `Retry-After`.
- Error responses are sanitized: no tracebacks, paths or secrets are
  returned; errors are recorded in the operator error monitor.

## 3. Cross-origin cookies

The Vercel console and Render API are different sites, so CORS uses the
exact `CORS_ALLOWED_ORIGINS` list with credentials. Cookies are Secure,
SameSite=None in production. Cross-origin JavaScript cannot read the API
host's `nc_csrf` cookie, so login and auth-status responses also return the
CSRF token in the body; the console keeps it in memory and sends it as
`X-CSRF-Token`. The WebSocket authenticates during the handshake.

## 4. Privacy

- No face recognition, biometric matching or identity labelling is
  performed or stored.
- Camera credentials stay server-side aliases; RTSP URLs are redacted in
  responses and logs.
- Uploaded videos and artifacts are stored on the persistent disk, not in
  the image or the frontend bundle.
- No secrets are stored in the repository or image.
- Audit log records mutating requests (`GET /api/v1/admin/audit`).
- Retention (`VIDEO_RETENTION_DAYS`, `NEURAL_AUDIT_RETENTION_DAYS`) bounds
  stored data; sessions older than the retention window are purged by
  maintenance.

## 5. Data handling notes

- SQLite database file mode is set to owner-only (0600) after startup.
- Backups use the SQLite backup API and write a SHA-256 sidecar; copy
  backups off the disk.
- Ground-truth labels are per track, not per observation; there is no
  per-frame or per-box relabelling.
- Jobs and preview artifacts are lost on restart; persisted sessions,
  tracks, events and exports remain readable.
- Live captures are process-local until stopped.

## 6. Reporting security issues

Report vulnerabilities to the project maintainers. Do not include real
footage, credentials or personal data in issue reports.
