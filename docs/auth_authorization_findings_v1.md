# GETMAN Authorization Findings Register V1

Stage: 5D.3H
Production deployment: HOLD

## Findings
- AUTH-01 OPEN: Canonical operation-code allowlist required.
- AUTH-02 OPEN: Derive permission and assignment flags from trusted evidence.
- AUTH-03 OPEN: Runtime snapshot structural revalidation required.
- AUTH-04 CONFIRMED: Resource evaluators lack task assignment enforcement.
- AUTH-05 CONFIRMED: ADMIN grant enforcement differs between policies.
- AUTH-06 OPEN: Maximum authorization snapshot age undefined.
- AUTH-07 OPEN: Principal attribute access outside validation boundary.
- AUTH-08 CLARIFIED: Grants use revocation; expiry policy not approved.
- AUTH-09 OPEN: Authoritative current revision retrieval required.
- AUTH-10 OPEN: Task-specific vendor ownership and scope required.
- AUTH-11 CONFIRMED: Worker eligibility enforcement differs between policies.
- AUTH-12 CONFIRMED: Vendor operational eligibility differs between policies.

## Resolution boundary
Confirmed findings concern offline candidate behavior.
They are not confirmed production exploits.
Passing characterization tests does not resolve findings.
Trusted authorization composition is proposed, not yet approved.
Preserve existing task continuity and voluntary acceptance policies.
No production deployment or database changes authorized.
