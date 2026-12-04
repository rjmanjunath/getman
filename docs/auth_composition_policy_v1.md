# GETMAN V1 - Authorization Composition Policy

## Approved Option A - Controlled ADMIN Authority
- Require an active account, valid session and current revision.
- ADMIN has implicit authority for supported operations.
- Explicit permission, device and field grants are not required for ADMIN.
- Resources must be registered and requested fields supported.
- Unknown operations and invalid resources must be denied.
- Credentials, secrets and private keys remain protected.
- DATA_LOGGER access remains strictly read-only.

## Other Roles
- SUBADMIN requires applicable explicit delegated grants.
- VENDOR requires applicable grants and verified ownership.
- DRIVER requires applicable grants and assigned gas-task scope.
- TECHNICIAN requires applicable grants and assigned service-task scope.
- Enforce operational eligibility and approved continuity rules.
- No forced or automatic driver assignment.

## Trusted Authorization Composition
- Derive authorization decisions from trusted server-side evidence.
- Never trust caller-supplied permission or assignment flags.
- All applicable security and business requirements must pass.
- Missing, invalid or inconsistent evidence must deny access.
- Preserve accepted baseline artifacts and authorization history.

## Delivery Boundary
- Offline candidate development and testing only.
- No database changes or production deployment.
