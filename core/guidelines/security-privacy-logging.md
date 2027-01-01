# Security, Privacy & Logging

Read for anything touching auth, secrets, user data, or logs. Security is a primary shipping requirement, not an afterthought.

## Security baseline

- Validate and sanitize all user input against injection (XSS, SQL/NoSQL, command, path, template, regex). Validate on **both** client and server; never trust client input. Show a clear, user-friendly message on every validation failure.
- Enforce input constraints: length limits (`maxlength` on the frontend **and** validation on the backend), allowed characters, numeric ranges. Sensible field caps (name 100, description 500, notes 2000, etc.) protect memory and the DB.
- Least privilege everywhere. **No secrets in code, logs, or output.** Centralize and validate config; never scatter raw env reads.
- Parameterized queries / safe ORM-ODM APIs only. Never pass user input to `eval`, dynamic `Function`, shell, filesystem paths, or raw queries without strict allowlisting.
- Security headers by default: CSP where practical, HSTS on HTTPS, `X-Content-Type-Options`, frame protection, referrer policy, tight CORS allowlist (never wildcard CORS with credentials).
- Rate-limit endpoints (sensible defaults; stricter for auth/write).
- Request body size limits; validate content type, file type/size, pagination, and sort/filter fields before processing.
- File uploads: server-generated names, content sniffing, size limits, non-webroot storage, deny executable/scriptable types.

## Audit baseline (references, not a second checklist)

Use these to make a security review evidence-based; the controls themselves are above.

- **Baseline:** OWASP ASVS 5.0 (level 2 for anything with accounts or user data, level 1 for internal tools), OWASP Top 10 and OWASP API Security Top 10:2023.
- **Citations:** cite an ASVS requirement or CWE id only when you can name it accurately; otherwise name the control category. A finding still needs its attack path (who sends what, where, and what they gain); real but unreachable is `disputed`.
- **Mappings:** access control (CWE-639, CWE-862), SSRF (CWE-918), XSS (CWE-79), SQL/NoSQL injection (CWE-89), command injection (CWE-78), path traversal (CWE-22).
- **Android:** verify against OWASP MASVS categories STORAGE, CRYPTO, AUTH, NETWORK, PLATFORM, CODE, RESILIENCE and PRIVACY; Android specifics in [kotlin-android](languages/kotlin-android.md#android-security-masvs).
- **Electron (only when used):** `contextIsolation`, `sandbox`, no `nodeIntegration`, validated IPC and a CSP.
- **Tauri (only when used):** least-privilege capabilities and permissions, scoped filesystem and shell access, validated command inputs.
- **One concept, one place:** identity, tenant, scope and permission are decided in one place and enforced server-side; framework protections must be enabled, not left optional.

## No remote/CDN dependencies at runtime

- Never load scripts, workers, fonts, or any resource from CDNs or remote URLs at runtime (cdnjs, unpkg, jsdelivr, Google Fonts CDN). Bundle locally via npm and serve from the app — supply-chain safety, privacy, and offline support. Override libraries that fetch remote workers/resources to use the local bundle.

## Authentication, authorization & sessions

- Prefer passkeys/WebAuthn, OIDC, or established identity providers. With passwords: strong minimum length, allow password managers and paste, block breached/common passwords, no forced periodic rotation.
- **Authorization is server-side and object-level.** Never rely on hidden UI, CSS, routes, or client checks. Check ownership/tenant/role on every protected read and write.
- Hash passwords with Argon2id or bcrypt. Never store plaintext passwords, recovery tokens, API keys, or refresh tokens; hash or tokenize lookup-only values.
- Secure cookies for browser sessions: `HttpOnly`, `Secure`, `SameSite=Lax` or stricter, scoped path/domain, idle + absolute timeout, rotation after privilege change.
- Protect auth, password-reset, email-change, MFA, and admin flows against enumeration, brute force, CSRF, replay, and session fixation. Require re-auth or MFA for sensitive actions (payment/role/security changes, exports, destructive ops, key creation).
- **Fail closed.** When a required check can't pass (e.g. 2FA required but not enrolled), issue no session. Return only a short-lived, limited-purpose ticket (e.g. for enrollment), never a full session that the client is trusted to restrict.
- **Purpose tokens** (invite, enrollment, reset, verify) are high-entropy, single-use, short-TTL, stored hashed, and namespaced per purpose, so one kind can't be replayed as another.
- **Protected by default.** Routes require auth unless explicitly marked public (global guard + a public opt-out), so a forgotten decorator can't expose an endpoint. Admin routes are never public.
- **Trust an organisation only via verified identity claims** (e.g. Microsoft `tid`, Google `hd`), never by matching email-domain strings. Revoke sessions immediately when a user loses access.
- Admin panels must never allow deleting the last remaining admin or the currently logged-in user — enforce a backend guard **and** a disabled/hidden frontend control.

## Credentials & passwords (never logged)

- Never log, persist, or store passwords, tokens, or keys to any log, DB, activity log, console, or analytics. Keep them in memory only as long as needed, then clear. Log the **action** ("sudo activated"), never the credential.

## Privacy & GDPR

- Privacy by design. Collect the minimum PII needed; define purpose before storing; avoid special-category data unless required and approved.
- Treat PII as restricted: encrypt sensitive PII at rest, TLS in transit, role-restricted access, and log access/export/delete operations **without** logging the PII itself.
- Field-level encryption for highly sensitive fields (national IDs, health, financial identifiers, tokens, private notes); keep keys in a secrets manager/KMS, separate from the data, with rotation.
- Define retention + deletion for user data, logs, exports, backups, and temp files.
- Support GDPR-style rights where in scope: export, rectification, deletion, consent withdrawal, audit trail.
- Never expose sensitive data in URLs, analytics, `localStorage`, logs, crash reports, screenshots, fixtures, or seed files. Use realistic fake data for demos/tests; never copy production PII into dev/test unless approved, minimized, and masked.

## Logging & debugging

- Structured logging (timestamp, level, service/app, environment, request/correlation ID, concise context). Use the stack's standard logger (e.g. Winston or pino for Node) unless the project already has one.
- Never log secrets, passwords, tokens, `Authorization` headers, cookies, session IDs, keys, payment data, or raw PII — redact before writing.
- Log errors with a stable code, a safe message, a stack trace in secured/non-production logs, and a correlation ID. User-facing errors stay safe and actionable.
- Audit-log security-relevant writes: login/authorization failures, admin actions, data export/delete, key/secret/role changes, destructive operations.
- Logs are rotation/retention-aware; exclude them from git (except a documented `logs/.gitkeep`). Check existing logs early when debugging runtime issues.

## Diagnostic logging

Logs are a diagnostic tool for the developers who maintain and test the app, not only for agents. Write code a developer can diagnose, not only code that works when everything goes right. For significant features, API integrations, sync and background jobs, persistence changes and hard bug fixes, proportional logging is part of implementation quality and is added without being asked. Trivial changes (a resource rename) may need none. Never add a log just to satisfy this rule.

- **Answer a developer's questions:** which operation and subsystem, what triggered it, the relevant state or condition, how much data, success or failure and why (where known), duration, and what happens next.
- **Where it pays:**
  - *API and network:* operation or endpoint name, outcome, HTTP status and safe error category, duration, retries and their outcome, timeouts and connectivity failures, unexpected responses.
  - *Sync and background work:* start and trigger, scope selected, batch progress, received / inserted / updated / skipped / rejected counts, completion, total duration, failed stage and retry behavior.
  - *Persistence:* transaction and migration outcomes, diagnostically significant empty results, consistency failures, recovery and fallback paths, critical state transitions.
  - *Lifecycle and state:* important transitions, initialization failures, relevant config changes, job start and completion, cancellation and retry, unexpected navigation or state inconsistencies.
- **Not logged:** every line, recomposition, Flow emission or UI event; whole payloads in your own diagnostic logs (the HTTP client's Debug body log below is the exception); every database row or catalog item (log aggregates and batch progress); high-frequency sensor values without a specific need; anything in the never-log list above.
- **Levels:** DEBUG for detailed development diagnostics, disabled or gated outside development builds; INFO for operational milestones; WARN for unexpected but recoverable conditions; ERROR for failed operations that need investigation. Normal events are not warnings.
- **Format:** a consistent tag, a phase and `key=value` context, e.g. `OFFLINE_SYNC | COMPLETE | uploaded=11 | failed=1 | durationMs=940`. Never `here`, `test`, `reached this method` or `something failed`. Use a safe correlation ID only when it traces one operation across layers; never invent identifiers. Log each event once, in the layer that has the context, not again in every layer it passes.
- **Reuse the project's mechanism:** its logger or wrapper and its existing tags and categories; keep tags and event names centralized per project convention. Add a logging library only when the project has none and the need is real. Framework-independent domain code logs through an existing port or abstraction, never a platform API.
- **Cost:** no expensive formatting or large serialization for a log line; build messages lazily or behind a level check; throttle or sample hot paths.
- **Policy:** respect the project's production logging, consent, retention, privacy and telemetry rules. Never enable crash reporting, telemetry or remote log upload without authorization.
- **Truth:** never invent counts, timings or outcomes in examples, logs or reports. Logs complement tests and verification; they never replace them.
- **Failures:** log an important failure once, where it is handled: stage, exception category, safe context, retryable or not, recovery taken, final outcome, with the stack trace at that boundary. Logging never replaces handling ([error handling](error-handling-and-resilience.md#logging-failures)).
- **Investigation logs** are temporary and removed after diagnosis (see [debugging](debugging.md)). Keep only logs with lasting diagnostic value, rewritten to the project's tag and level.

## HTTP logging

A permanent requirement of the user: developers must always see the real HTTP traffic in Debug builds.

- **What stays visible:** every request actually sent (GET, POST, PUT, PATCH, DELETE) with its full URL and query, request and response JSON bodies, HTTP status, duration, backend error bodies, and connection failures and timeouts.
- **Mechanism:** the HTTP client's standard logging (Android: OkHttp `HttpLoggingInterceptor` at `BODY` with its default logger), installed once on the shared client so every current and future endpoint inherits it. Reuse the project's existing interceptor; no custom logging framework, per-call summary lines or diagnostic layer that repeats or replaces it.
- **Security:** body logging only in Debug builds (Release `NONE` or the project's equivalent). Redact credentials, not the traffic: `Authorization`, API-key and cookie headers, sensitive query parameter values and password/token/secret/key values in bodies (a minimal redaction on the default logger is enough).
- **Calls refused locally:** a request never dispatched gets one concise log line where it is refused; never fabricate an HTTP response or status for it.
- **Never without explicit approval:** removing it, lowering its level (e.g. `BODY` → `HEADERS`), replacing it with summaries, or bypassing it with another client — including during migrations, refactors and client consolidation. Reviews treat such a change as a blocker. Project docs that describe the network layer record this rule.

## Scripts against real databases

- Default to read-only credentials and bounded queries with a hard limit. Select only required columns or aggregate counts. Mask sensitive results before display or storage. Obtain explicit write approval for the confirmed target and operation.

- **Connect through the project's own connection helper/CLI**; never open `.env*` or config files to extract credentials, URIs, or DB names.
- **Confirm the target before every run, dry runs included:** print/read which database, server, and environment the script will hit. The same command can reach a different DB depending on machine and active project config — never assume.
- **Dry run first**; apply only after the user reviews the dry-run output and gives a go. Treat anything named or configured as production as off-limits unless the user names it explicitly.

## Frontend security

- No secrets, session/refresh tokens, or sensitive PII in `localStorage`; prefer secure cookies; encrypt local-only data if browser storage is genuinely required.
- Avoid `[innerHTML]`; if required, sanitize explicitly and document why. Don't bypass the framework's security APIs casually.
- Validate `postMessage` origins exactly (never `*` for sensitive messages); treat payloads as untrusted.
- External links opening new tabs use `rel="noopener noreferrer"`.
- CSS is not access control — don't ship admin-only feature names or controls to users who shouldn't see them.

## Reliable enforcement

- For anything that must be blocked reliably, prefer runtime permissions, hooks, sandboxing, devcontainers, or VMs **in addition** to written rules. Use deny rules/hooks for dangerous commands, protected files, secrets, and unsafe network access where the tool supports them.
