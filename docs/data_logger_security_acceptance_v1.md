# GETMAN V1 DATA_LOGGER Security Acceptance

Status: OFFLINE REQUIREMENTS - NOT ACTIVATION AUTHORIZATION

## 1. Verified offline evidence

G01: Canonical implementation integrity verified.
Previous selected offline regression: 307 passed.
G02: Exact permission scope: five tables, 25 columns.
G03: Authentication dependency metadata verified.
Actual authentication remains untested.

## 2. Account and transport gates

G04: Inspect all account host variants and conflicts.
Never reuse or modify an existing conflicting account.

G05: Implement explicit TLS enforcement under approval.
Review account-level REQUIRE SSL before provisioning.

G06: Verify server certificate trust and identity.
Reject invalid certificates and insecure fallback.

## 3. Credential gates

G07: Approve protected generated-password capture.
Test capture with synthetic credentials first.

G08: Approve runtime identity and protected secret path.
Implement and test the dedicated credential loader.
Verify ownership, permissions and safe rotation.
Never expose credentials in logs or terminal output.

## 4. Database provisioning gates

G09: Create only the authorized dedicated locked account.
Preserve all existing application accounts.

G10: Verify effective privileges and inherited roles.
Require exactly the five approved column SELECT grants.
No broad data access, administrative or write privileges.

G11: Validate exact account identity and verified TLS.
Use separately approved non-destructive permission tests.
Do not return real device records during provisioning.
Never attempt destructive DML or DDL to test denial.

## 5. Live integration gates

G12: Confirm source timestamp semantics.
Server timezone alone is insufficient evidence.

G13: Implement and verify application device authorization.
Database column grants do not provide row authorization.

G14: Approve bounded live retrieval and performance tests.
Review connection budgets, query plans and error handling.

G15: Obtain explicit final activation authorization.
Keep GETMAN integration disabled until approval.

## 6. Failure policy

Stop on any failed or unresolved mandatory gate.
Never silently weaken authentication or permissions.
Use the approved dedicated-account isolation procedure.
Do not modify unrelated accounts or services.

## 7. Acceptance evidence

Record each gate result, evidence and authorization.
Do not record passwords or sensitive device records.
Offline verification is not live security acceptance.
Unverified gates must remain pending.

## 8. Scope boundary

No database connections, SQL execution, account creation,
privilege changes, credential creation, package changes
or production deployment are authorized by this document.
