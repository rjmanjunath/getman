# GETMAN V1 - TLS Remediation and Rollback Design

## Status

H.3 offline design only.
No certificate remediation or live activation authorized.
Evidence date: 2026-11-24.

## Existing evidence

MySQL is configured for TCP at 127.0.0.1:3306.
TLSv1.2 and TLSv1.3 are enabled.
Global require_secure_transport is OFF.

Configured public certificate locations:

- /var/lib/mysql/ca.pem
- /var/lib/mysql/server-cert.pem

Observed CA SHA256 fingerprint:
09:3A:56:C4:F8:A8:C7:7D:77:D0:D9:DB:8C:D4:7E:72:BC:A7:83:30:D1:C6:07:E3:6E:20:9A:D7:62:15:C9:0B

Observed server certificate SHA256 fingerprint:
A5:D5:BF:75:D8:37:83:AB:20:72:0D:27:4F:0D:AD:E1:39:3E:D8:3A:87:41:94:B0:F0:76:BD:1A:E3:2E:D8:70

The configured chain and SSL server purpose checks passed.

IP verification for 127.0.0.1 failed with error 64.
Hostname verification for localhost failed with error 62.

The inspected SSH identity could not read the configured CA.
Future GETMAN runtime identity remains unconfirmed.

On-disk certificate evidence does not establish the exact
certificate currently presented by the running server.
Independent trust approval remains pending.

## Remediation alternatives

Option A: retain loopback TCP and obtain an approved server
certificate containing IP SAN 127.0.0.1.

Option B: adopt an approved DNS endpoint and matching DNS SAN.
Requires endpoint, resolution and account matching review.

Option C: redesign for Unix socket transport.
Requires separate architecture and security approval.

Option A is recommended, not operationally approved.

## Required certificate policy

- Approved and independently verified CA trust.
- Server certificate valid for the selected endpoint.
- Appropriate server authentication certificate usage.
- Valid certificate chain and validity period.
- TLS 1.2 minimum.
- Mandatory certificate and endpoint identity verification.
- No certificate verification bypass.
- No opportunistic plaintext fallback.
- No automatic trust of an unverified server certificate.
- No unencrypted RSA authentication fallback.

Exact CA ownership, certificate lifetime, renewal policy and
revocation strategy require separate approval.

## GETMAN public CA access

Prefer an explicitly approved GETMAN-specific public CA copy
outside the application repository.

The future runtime identity must have read access.
Untrusted identities must not have write access.

Validate ownership, path integrity and approved fingerprint.
Do not weaken permissions on the MySQL data directory.
Do not copy private keys into GETMAN.

Exact CA path, owner and deployment mechanism remain pending.

## Shared service impact

MySQL certificate changes may affect GASMAN, DATA_LOGGER and
other existing clients.

Before any operational change:

1. Identify affected clients within approved scope.
2. Establish existing trust and connection requirements.
3. Assess new certificate and CA compatibility.
4. Approve maintenance timing and recovery procedures.
5. Define service availability acceptance criteria.
6. Confirm rollback material and authorized operators.

No shared service changes are permitted during H.3.

## Future controlled remediation

Separate operational authorization is mandatory.

Prepare and validate the replacement certificate and approved
trust chain before activation.

Verify certificate chain, validity, server purpose, endpoint
identity and compatibility with the selected strict SSLContext.

Determine the supported activation mechanism for the installed
server and assess its effect on existing and new connections.

Do not assume a reload is disruption-free.
Do not restart MySQL without explicit approval.

After separately approved activation, verify affected services
and the actual certificate presented by the running server.

GETMAN authentication requires separate authorization.
Certificate remediation alone does not authorize provisioning.

## Rollback design

Before activation, preserve approved recovery material,
configuration references, permissions and trust information.

Recovery material handling must be separately authorized and
performed by approved operators.

Rollback triggers include:

- Certificate chain or identity verification failure.
- Unexpected certificate presented by the server.
- Existing client connection or trust failures.
- Service availability degradation.
- Incorrect certificate permissions or configuration.
- Failure to meet agreed acceptance criteria.

Stop further changes when a rollback trigger occurs.

Restore the previously approved certificate and trust
configuration using the approved recovery procedure.

Validate existing services after restoration.

GETMAN must remain disabled if the restored certificate
does not satisfy its strict TLS identity requirements.

Never restore GETMAN connectivity by disabling certificate
verification or permitting plaintext fallback.

## Offline candidate acceptance

H.4 may implement a strict SSLContext using synthetic tests
and public test fixtures only.

No private key generation or access.
No real certificate replacement.
No real TLS handshake or database connection.

Synthetic tests must verify required certificate checks,
explicit trust configuration and rejection of unsafe options.

Offline acceptance does not prove live certificate compatibility.

## Authorization boundary

This document is a design, not an executable remediation plan.

No database connections, real credentials, private key access,
certificate changes, canonical overwrites, package modifications,
account creation, privilege changes, service reloads, restarts
or production modifications are authorized.
