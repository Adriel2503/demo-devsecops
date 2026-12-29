# Security Penetration Test Report

**Generated:** 2026-12-23 20:57:07 UTC

# Executive Summary

# Executive Summary

A combined source-assisted (white-box) and dynamic (grey-box) security assessment of the **OWASP Juice Shop** application v20.5.0 was performed against the running instance at `http://host.docker.internal:3000`, using the application source as ground truth. The engagement combined static analysis, secret scanning and dependency review with hands-on exploitation of every candidate.

**Overall risk posture: Critical.**

The application is a deliberately vulnerable training target, which lowers the *business* sensitivity of the data at rest, but the assessment still converged on numerous **independently working, end-to-end exploits**, including several unauthenticated paths to full administrative control. 40 dynamic vulnerabilities were confirmed with proof-of-concept exploitation, backed by 17 known-CVE dependency findings; the majority carry an inline, review-ready fix.

**Highest-impact findings**
- Unauthenticated remote attacker can obtain an **administrator session** through multiple independent routes: a raw-SQL tautology in the login endpoint, a mass-assignment flaw in registration (self-register with `role: "admin"`), and full **JWT forgery** because the RSA signing private key ships inside the application and the token-algorithm allow-list is not pinned.
- **Anonymous disclosure of password hashes and session secrets**: the photo-wall endpoint returned unsalted MD5 password hashes, deluxe tokens and live TOTP secrets for multiple accounts, including an administrator; the hashes were cracked and used to authenticate.
- A **passkey account-takeover chain** allows any user to hijack another user's WebAuthn credential and sign in as them.
- **Server-side template injection plus arbitrary file read** (revealing application key material) via the data-erasure route; **SSRF** with server-side egress and loopback access; and a broad set of **object-level authorization (BOLA/IDOR)** failures exposing other users' baskets, addresses, complaints, recycle records and feedback.

**Business impact:** loss of confidentiality and integrity of all account data (credentials, sessions, PII, order/financial records), full administrative compromise, and the ability to abuse the shop's financial logic (forgeable coupons, free deluxe upgrades, double-spend). In a production context this would constitute a complete application breach.

**Overarching remediation theme:** security controls are applied inconsistently and in the wrong layer — authorization is expressed as presence-of-a-valid-JWT rather than role/ownership checks, secrets are committed to source, and identity/role is bound from client input rather than the session. Fixing the authentication core (key management, algorithm pinning, session integrity) and introducing centralized, deny-by-default authorization with per-object ownership checks would eliminate the majority of findings at once.

# Methodology

# Methodology

**Engagement type:** Combined white-box + dynamic (grey-box) assessment. Source code and a live deployment of the same application were both in scope and used together: source findings were treated as hypotheses and confirmed against the running instance, and dynamic anomalies were traced back to their root cause in code.

**Framework:** Testing followed the **OWASP Web Security Testing Guide (WSTG)** and **OWASP Top 10** categories, with source-aware static triage layered on top.

**Scope:** `http://host.docker.internal:3000` (live application) and its source tree (Node.js/Express + TypeScript backend, Angular 22 single-page frontend, SQLite/Sequelize and MarsDB data stores). Infrastructure-as-code and Terraform assets in the tree were treated as out of scope for the runtime service.

**Activities performed**
1. **Reconnaissance and attack-surface mapping** — reachability/technology fingerprinting, full REST/API route enumeration, frontend route/JS-bundle analysis, live authentication-model mapping (registration, login, JWT claim structure, role flows), and seeded-account enumeration.
2. **Source-aware static analysis** — Semgrep (default/JavaScript/secrets rulesets), AST-structural mapping (ast-grep), secret scanning (Gitleaks, TruffleHog) and dependency scanning (Trivy FS), producing a ranked sink list that drove dynamic testing.
3. **Targeted vulnerability testing and validation**, by specialization: authentication/JWT, access control (IDOR/BFLA/mass assignment), injection (SQL/NoSQL), XSS/CSRF, SSRF/path traversal/file upload, RCE/XXE/deserialization, information disclosure, and business logic/race conditions. Each candidate was reproduced with a working proof of concept, and high-impact findings were re-verified by an independent validator with fresh accounts and alternate payloads.
4. **Dependency/supply-chain review** — vulnerable pinned package versions mapped to published advisories.

**Constraints and notes:** The deployment runs with the Docker "safety mode" active, which disables a set of intentionally dangerous, challenge-gated code paths (see the RCE/XXE section). Those dormant paths were identified in source and confirmed unreachable on this instance rather than assumed. No installed build toolchain was available against the checked-out source, so inline fixes were validated by re-tracing the patched source-to-sink flow and, where feasible, by isolated reproductions, rather than by running the project's own test suite; this gap is stated explicitly in the affected reports.

# Technical Analysis

# Technical Analysis

Findings are grouped by class. All are dynamically confirmed against the live instance unless noted as source-only/latent. Severity reflects the consequence demonstrated by the proof of concept.

## Authentication and session management (critical)
- **JWT signing key committed to source (CWE-321):** the RSA private key that signs every session token is embedded in the application source and the matching public key is downloadable; anyone with the source can mint a valid `RS256` administrator token that the server accepts (and even registers as a server-side session).
- **JWT algorithm not pinned (CWE-347):** the verifier accepts `HS256` tokens HMAC-signed **with the public key**, enabling full administrator sessions without the private key. (Confirmed by negative control: a random HMAC secret is rejected.)
- **Passkey authentication bypass (CWE-287):** `/rest/passkey/login-verify` issues a session whenever an assertion resolves to a stored credential, regardless of the signature-verification result.
- **Passkey credential hijack (CWE-639):** `/rest/passkey/register-verify` looks up a credential by ID only and overwrites its public key without an ownership check — chained with the above it yields full account takeover of any passkey user.
- **2FA bypass (CWE-287):** the pre-2FA `tmpToken` is a fully valid session JWT accepted by every `isAuthorized()`-only route, so the second factor protects nothing at the API layer.
- **Password change without current password (CWE-620):** omitting the `current` parameter changes the password with only a valid session token, converting any leaked token into permanent takeover.
- **Session token contents (CWE-522):** tokens embed the MD5 password hash and, for 2FA accounts, the plaintext TOTP secret; `whoami?fields=` exposes both on demand; tokens also carry no `exp` and cannot be revoked. No login rate-limit or lockout exists, and the existing limiters key on client-controlled `X-Forwarded-For`.
- **Weak default administrator password** (`admin123`, no 2FA) and **empty-credential registration/authentication** were also confirmed.

## Broken access control (critical/high/medium)
- **Mass assignment → privilege escalation (CWE-915):** public registration binds the whole body into the user model, so an unauthenticated attacker self-registers with `role: "admin"`. The same pattern lets users forge the `UserId` on complaints and privacy requests.
- **Function-level authorization (CWE-863/862):** user directory, product creation, feedback deletion and the accounting inventory collection are gated only by "has a valid token" (or not at all), so any customer — or an anonymous caller — reaches administrative/accounting functions.
- **Object-level authorization / IDOR (CWE-639):** baskets (`/rest/basket/:id` read + checkout), basket items (`PUT`/`DELETE /api/BasketItems/:id`), addresses (`PUT /api/Addresss/{id}`), complaints (`GET /api/Complaints`), recycle records (`GET /api/Recycles/:id`, unauthenticated), and a duplicate-key authorization bypass in `POST /api/BasketItems` all lack ownership checks.

## Injection (high/medium)
- **SQL injection (CWE-89):** `GET /rest/products/search?q=` allows UNION-based extraction of the entire `Users` table (emails + hashes, unauthenticated); `POST /rest/user/login` is injectable for a full authentication bypass. Both are string-concatenated queries.
- **NoSQL operator injection (CWE-943):** review endpoints pass a client-supplied `id` into a MongoDB-style selector, so `{"$ne": -1}` mass-modifies all reviews.

## Server-side and file handling (high/medium)
- **SSRF (CWE-918):** `/profile/image/url` fetches a fully user-controlled URL server-side, proven by an out-of-band callback and a loopback fetch whose response was stored back as the profile image.
- **Server-side template injection + arbitrary file read (CWE-1336):** the data-erasure route merges the JSON body into the view-engine options, so a caller-supplied `layout` is resolved as a filesystem path and compiled as a Handlebars template — reading application key material and rendering attacker-controlled templates.
- **Path/filter bypass (CWE-22):** the `/ftp/:file` extension allow-list is checked before a non-standard null-byte strip, allowing download of disallowed file types.
- **Information disclosure (CWE-522/284/548):** anonymous directory listings on `/ftp`, `/encryptionkeys` and `/support/logs`; unauthenticated access to the HTTP access log and audit manifest; and the photo-wall endpoint leaking unsalted MD5 password hashes, deluxe tokens and TOTP secrets (hashes cracked and used to log in as admin and a deluxe user).

## XSS, CSRF (medium/low)
- **DOM XSS (CWE-79):** the search page passes the `q` parameter through `bypassSecurityTrustHtml()` into `[innerHTML]`, executing script in the app origin and able to read the victim's token from storage.
- **Missing CSRF protection (CWE-352):** cookie-authenticated state-changing endpoints (`POST /profile`, `POST /dataerasure`) accept cross-site form posts with no token and no origin validation; the session cookie lacks `SameSite`.

## Business logic and race conditions (medium)
- Negative basket quantities mint wallet credit; coupons are reversible/forgeable and campaign discounts trust client-supplied data; the deluxe upgrade skips payment when `paymentMode` is omitted; a TOCTOU race in wallet checkout enables double-spend; and `/redirect` bypasses its allow-list via substring matching (open redirect).

## Dependency / supply chain (critical→info)
17 verified pinned-package CVEs were reported, concentrated in the JWT stack (`express-jwt`, `jsonwebtoken`, `jws` — algorithm/verification bypasses), template and parsing libraries (`handlebars`/`hbs`, `sanitize-html`, `js-yaml`, `notevil`, `lodash`), and body/upload/WebSocket handling (`body-parser`, `multer`, `ws`), plus lower-severity items (`crypto-js`, `tar`).

## Dormant (latent) risks — not exploitable on this deployment
Docker safety mode disables several challenge-gated code paths that are genuinely vulnerable in source: XXE in the XML upload handler, unsafe `yaml.load` deserialization on upload, Zip-Slip extraction, the `notevil` expression sandbox in the B2B order flow, and username `eval`/Pug template compilation in profile rendering. These were confirmed unreachable on the running instance (feature-flagged off) but would become exploitable immediately if the application were run with safety mode disabled or outside a Docker context; they should be remediated at source regardless.

## Systemic root causes
1. **Authorization is "valid token" rather than "authorized action/object"** — role and ownership checks are missing or misplaced across route families.
2. **Secrets and identity material are trusted from the wrong place** — the signing key is committed, passwords are unsalted MD5, and role/`UserId` are bound from request bodies.
3. **Input is assembled into interpreters** (SQL strings, Mongo selectors, template/layout paths, filesystem paths) instead of being parameterized or validated.
4. **Sensitive user data is over-serialized** in API responses (associated models, JWT payloads).

## Attack chains demonstrated
- **Registration/mass-assignment → admin:** self-register with `role: "admin"` and obtain an administrator session that reaches admin-only surfaces (e.g. `GET /api/Users`).
- **Data-leak → credential reuse → admin:** `GET /rest/memories` leaks the administrator's MD5 hash; cracked offline (unsalted MD5) and used to authenticate as admin. The SQL-injection dump reaches the same result from an unauthenticated path.
- **Key-forgery → admin:** the committed RSA key (or public-key HMAC confusion) mints an administrator token without any credential.
- **Passkey register-overwrite → login-verify bypass:** full takeover of any passkey-protected account.
- **Stored DOM XSS → token theft → password change:** script on the search page reads a victim's (non-expiring) token, which the change-password flaw converts into permanent account takeover.

# Recommendations

# Recommendations

## Immediate (critical — do first)
1. **Remove the JWT signing key from source and rotate it.** Generate keys at deploy time from a secrets manager, publish only the public key, and pin the accepted signing algorithm (`algorithms: ['RS256']`) on every verification (`express-jwt`/`jsonwebtoken`) so no client-selected or HMAC-over-public-key token can be accepted.
2. **Fix the authentication primitives:** make passkey verification **fail closed** (only issue a session when `verified === true`) and enforce credential ownership on registration/assertion lookup; make the 2FA temporary token a distinct, single-purpose, short-lived token that no normal route accepts; require the current password on change-password; add login rate-limiting/lockout that is not keyed on client-supplied headers.
3. **Stop credential and secret exposure:** restrict `GET /rest/memories` (and any endpoint eager-loading associated models) to a minimal field projection (username only); remove password hashes and TOTP secrets from JWT payloads and from `whoami` field selection; replace unsalted MD5 with an adaptive password hash (bcrypt/scrypt/Argon2) and re-hash on next login; rotate the seeded administrator password and require a strong, non-default value.
4. **Close the unauthenticated database injection paths:** parameterize the two raw queries (`products/search`, `user/login`) using bound replacements/ORM methods, and validate that NoSQL `id` inputs are strings before building selectors.
5. **Apply the parameterized-query and input-type guards** across the upload/parsing handlers, and remediate the dormant source paths (XXE, `yaml.load`, Zip-Slip containment, `notevil`, username `eval`/Pug) even though they are currently feature-gated, since they re-activate outside the Docker safety-mode configuration.

## Short-term
6. **Centralize authorization with deny-by-default.** Introduce explicit role guards (`isAdmin`/`isAccounting`) on administrative/accounting routes and per-object ownership checks (compare the request's object owner to the session user) on every resource identified by a numeric id — baskets, basket items, addresses, cards, complaints, recycle records, feedback, privacy requests. Reject client-supplied `role`, `UserId` and other identity fields at the model-binding layer (allow-list bindable fields).
7. **Enforce the security boundary on filesystem and outbound requests:** validate `Upload`/URL inputs against strict allow-lists, resolve and confirm canonical paths stay within the intended directory (single, standard null-byte/encoding normalization applied **before** any allow-list check), authenticate the log directory and remove directory listings, and add an SSRF egress filter (deny loopback/link-local/internal ranges, restrict schemes) on the profile-image fetch.
8. **Eliminate the template/file-read flaw** by not merging request bodies into view-engine options; render only the fields the template actually uses.
9. **Add CSRF defenses and harden cookies:** require an anti-CSRF token (or strict `Origin`/`Referer` validation) on cookie-authenticated state-changing endpoints and set `SameSite=Lax/Strict`, `Secure` and `HttpOnly` on the token cookie. Keep authentication tokens in `Authorization` headers rather than cookies where possible.
10. **Fix the output-encoding flaw:** replace `bypassSecurityTrustHtml`/`[innerHTML]` on the search page with proper interpolation/contextual encoding; keep the server-side sanitizer as defense-in-depth.
11. **Correct business-logic validation:** reject non-positive quantities and negative order totals, cryptographically sign coupons (or store them server-side) and stop trusting client-supplied discount data, gate the deluxe upgrade on a completed payment, and make the wallet/checkout balance check atomic (conditional debit / transaction) to remove the double-spend race; replace the redirect substring check with exact parsed-origin comparison.
12. **Upgrade vulnerable dependencies** (`express-jwt`, `jsonwebtoken`, `jws`, `sanitize-html`, `js-yaml`, `lodash`, `notevil`, `handlebars`/`hbs`, `body-parser`, `multer`, `ws`, and the lower-severity `crypto-js`/`tar`) to the first non-vulnerable releases and add automated SCA gating in CI.

## Medium-term
13. **Rebuild the session model:** issue short-lived, revocable tokens with an explicit `exp`, maintain a server-side revocation list, and invalidate sessions on logout and password change.
14. **Adopt secure defaults and regression tests:** add automated tests asserting that sensitive fields (password, totpSecret, deluxeToken) never appear in API responses or tokens, that registration cannot set privileged fields, and that BOLA/IDOR access returns 403 — mirroring the endpoint tests already present in the project where possible.

## Retest and validation guidance
Re-test the immediate items first (JWT forgery/algorithm pinning, passkey and 2FA bypass, the credential-leak endpoints, the two SQLi sinks) by replaying the recorded proofs of concept to confirm they now fail while legitimate authentication still succeeds (negative and positive controls). Then re-test the authorization matrix with two distinct low-privilege accounts and one admin account to confirm every per-object route enforces ownership, and re-run the dependency scan to confirm the CVE set clears. Because this target is intentionally vulnerable by design, remediation should be validated against a hardenable configuration (safety mode enabled) so the fixes hold in the shipped default.

