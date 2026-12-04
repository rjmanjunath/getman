# GETMAN V1 - Trusted Principal Security Contract
Stage: 5D.3H | Scope: OFFLINE CANDIDATE ONLY
Production deployment: HOLD

## Approved identity policies
- JWT subject is the immutable numeric users.id.
- Canonical ASCII decimal string, range 1..18446744073709551615.
- Reject signs, whitespace, leading zeros and Unicode digits.
- Exactly one recognized role per authenticated account.
- Roles: ADMIN, SUBADMIN, VENDOR, DRIVER, TECHNICIAN.
- Missing, multiple or unknown roles are denied.

## Authentication requirements
- Verify JWT signature, algorithm, issuer, audience and time claims.
- Reject malformed identity claims before repository access.
- Session identifier must be nonempty printable ASCII, max 128.
- Retrieve account, roles, session and revision consistently.
- Bind JWT subject, account ID and session owner exactly.
- Bind JWT sid to the stored session identifier exactly.
- JWT, session and current account revisions must match.
- Only ACTIVE accounts and eligible sessions are accepted.
- Reuse session_is_active and is_principal_eligible.
- Construct the existing validated AuthorizationPrincipal.
- Never derive authority from client-supplied role claims.
- Missing or inconsistent records deny authentication.
- Infrastructure failures must never produce a principal.

## Repository and operational requirements
- Target one indexed identity query, at most two role rows.
- No password hashes, refresh secrets or identity caching.
- Revalidate authorization for sensitive writes in transaction.
- Account and authority changes require atomic revision updates.
- Preserve all accepted files and permanent regression coverage.
- No live SQL, database connections or production deployment.
