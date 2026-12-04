# GETMAN V1 - MySQL Security Findings

## Status

Phase B2.5 metadata inspection completed.
Phase B2.5H offline hardening authorized.
Live provisioning and activation remain blocked.
Evidence date: 2026-11-24.

## Server metadata

- MySQL 8.0.46-0ubuntu0.24.04.5 Ubuntu.
- Configured bind address: 127.0.0.1.
- Configured TCP port: 3306.
- TCP networking enabled.
- skip_name_resolve OFF.
- TLS versions: TLSv1.2 and TLSv1.3.
- Global require_secure_transport OFF.
- caching_sha2_password active and default.
- Inspection used authenticated local root socket access.
- Root is not an approved GETMAN runtime identity.

## Dedicated account findings

Proposed identity: getman_reader@127.0.0.1.

At inspection time:

- Account variants across all hosts: 0.
- Database privilege entries: 0.
- Table privilege entries: 0.
- Column privilege entries: 0.
- Routine privilege entries: 0.
- Dynamic global privilege entries: 0.
- Matching default roles, role edges and proxy entries: none.
- Anonymous accounts: 0.
- Mandatory roles: empty.
- activate_all_roles_on_login OFF.
- partial_revokes OFF.

Account availability must be rechecked before provisioning.
Absence of an account is not proof of future effective privileges.

## TLS findings

TLS-01: BLOCKING.
The configured server certificate failed IP identity verification
for 127.0.0.1 and hostname verification for localhost.

TLS-02: UNRESOLVED.
The configured public CA was not readable by the inspected SSH
identity. Future runtime identity and approved CA location remain
unconfirmed.

TLS-03: BLOCKING.
The canonical adapter does not explicitly enforce verified TLS.
Global require_secure_transport is OFF.
A dedicated account TLS requirement must be included in the
revised provisioning draft.

TLS-04: UNVERIFIED.
No live GETMAN TCP or TLS handshake has been performed.
On-disk certificate validation does not prove the identity of
the certificate currently presented by the running server.

The configured certificate chain and SSL server purpose checks
passed against the configured CA. Independent trust approval
remains pending.

No certificate changes or private key access are authorized.

## Installed driver findings

PyMySQL version: 1.2.4.

connections.py SHA256:
7dfa59d8aef7f66b7cac8d1fcab115964124e3dd7f24f13640ec358c7ed19634

_auth.py SHA256:
aa7aa220f4a8a16f782b5543d7bcd96819a3f492b881318b4cf5257bc5e66613

Static source inspection established:

- Explicit SSLContext enables mandatory TLS.
- Missing server TLS capability is rejected before authentication.
- Socket TLS wrapping precedes password authentication response.
- Explicit SSLContext is preserved by the driver.
- Initial authentication plugin is server-selected.
- Alternative authentication plugins and switches are supported.
- caching_sha2_password supports fast and full authentication.
- Non-TLS RSA fallback exists in the general driver.
- Driver debugging defaults are False.
- Explicit reconnect can initiate another connection.

Required candidate policy:

- Explicit approved CA and mandatory endpoint verification.
- TLS 1.2 minimum.
- No opportunistic or unencrypted fallback.
- Only caching_sha2_password authentication.
- Reject unexpected initial plugins and plugin switches.
- Reject unsafe driver debugging.
- Apply security checks to every physical connection.
- No installed package modification.

Source fingerprints establish consistency, not package authenticity.
Synthetic execution tests and dialect compatibility checks remain
pending.

## Connection capacity

Observed B2.5E metadata:

- max_connections: 151.
- max_user_connections: 0.
- Threads_connected: 87.
- Threads_running: 2.
- Max_used_connections: 106.
- Max_used_connections_time: 2026-11-24 10:50:27.
- Connection_errors_max_connections: 0.
- Uptime: 370667 seconds.

Proposed initial single-engine budget:

- pool_size: 2.
- max_overflow: 2.
- Maximum application connections: 4.
- Proposed dedicated account limit: 5.
- One additional intended diagnostic connection.

These are aggregate point-in-time and historical observations.
No capacity is reserved. Multiple engines and workers require
separate connection budget review.

## Remaining security gates

- Approved certificate identity remediation.
- Approved runtime identity and public CA trust location.
- Protected credential loading and synthetic capture validation.
- Strict TLS and authentication candidate implementation.
- Consolidated offline security regression.
- Revised locked-account provisioning and rollback drafts.
- Separate authorization for account creation and grants.
- Effective privilege and exact account identity verification.
- Source timestamp semantics confirmation.
- Application-level device row authorization.
- Bounded live retrieval and performance validation.
- Explicit live activation approval.

## Integrity and scope

H.1 completed all seven preparation checkpoints.
Protected canonical and security baseline: 35/35 verified.
Inspected driver fingerprints: 2/2 verified.
Proposed candidate paths: 16/16 available at H.1C.3.

Previous 307 passing tests are historical evidence, not new
security regression results.

Inspection included anonymous account counts, aggregate server
connection counters and configured private key filename metadata.
No private key contents, password hashes or device records were
requested.

B2.5H is isolated offline preparation only.
No database connections, real credentials, private key access,
certificate changes, canonical overwrites, account creation,
privilege changes or production modifications are authorized.
