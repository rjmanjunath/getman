# GETMAN V1 — Driver Claim Locking Protocol

Status: DESIGN DRAFT — NOT PRODUCTION APPROVED

## 1. Objective

Ensure that:

- Only one driver can claim a particular gas-filling task.
- A driver cannot hold two active assignments.
- Revoked awards cannot authorize new claims.
- Suspended vendors cannot authorize new claims.
- Removed or suspended drivers cannot claim tasks.
- Failed transactions do not leave partial assignments.

## 2. Existing Driver Claim V4

The implementation currently uses:

1. Task row lock.
2. Joined award, bid and auction validation with FOR UPDATE.
3. Worker row lock.
4. Joined membership and vendor validation with FOR UPDATE.
5. Pending offer row lock.
6. Active assignment lookup with FOR UPDATE.

The transaction then inserts an assignment, accepts the offer,
revokes competing offers, marks the worker busy, assigns the task,
and records an event.

## 3. Proposed Coordination Rules

### Task claim

Serialize competing claims using the task row.

### Worker eligibility

Serialize competing assignments using the worker row.

### Award revocation

Must coordinate with task claims before changing award eligibility.
Exact lock acquisition order remains to be designed.

### Vendor suspension

Must coordinate with active claims and membership validation.
Exact lock acquisition order remains to be designed.

### Worker suspension or removal

Must coordinate with worker eligibility and membership validation.
Exact lock acquisition order remains to be designed.

## 4. Database Constraints

Required draft protections:

- Unique active assignment per task.
- Unique active assignment per worker.
- At most one approved award per auction.
- Composite bid-to-award identity consistency.
- Composite award-to-task identity consistency.

## 5. Authentication

The API must derive the driver identity from an authenticated session.
Never trust a client-supplied worker_id as authorization.

## 6. Unresolved Design Questions

- Canonical lock order across all workflows.
- Joined FOR UPDATE locking scope.
- Deadlock handling and bounded retries.
- Isolation-level behavior.
- Award revocation during active task execution.
- Vendor suspension during an active assignment.
- Worker suspension during an active assignment.
- Atomic offer distribution and notification persistence.
- Idempotency of repeated driver acceptance requests.

## 7. Required Tests Before Deployment

- Two drivers competing for the same task.
- One driver claiming two tasks concurrently.
- Claim racing with award revocation.
- Claim racing with vendor suspension.
- Claim racing with worker suspension or removal.
- Duplicate request and retry handling.
- Rollback after each write operation.
- MySQL deadlock and lock-wait behavior.

## 8. Safety

This document is design-only.

No SQL execution, database migration, database connection,
production deployment or GASMAN production modification is authorized.
