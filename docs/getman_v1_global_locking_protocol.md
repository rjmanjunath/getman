# GETMAN V1 — Global Transaction-Locking Protocol

Status: DESIGN DRAFT — NOT PRODUCTION APPROVED

Database target: MySQL 8.0 / InnoDB

No migration or SQL execution is authorized by this document.

## 1. Objectives

Prevent:
- Multiple drivers claiming the same task.
- One driver receiving multiple active assignments.
- New assignments to suspended or blacklisted vendors.
- Claims against revoked or invalid auction awards.
- Partial state changes after failed transactions.
- Deadlocks caused by inconsistent lock acquisition order.

Preserve:
- Existing assigned tasks after vendor suspension or blacklisting.
- Approval and authorization safeguards.
- Complete administrative and workflow audit history.

## 2. Proposed Global Lock Order

The following is a proposed hierarchy, not yet verified:

1. Vendor.
2. Auction.
3. Auction award.
4. Task.
5. Worker.
6. Vendor-worker membership.
7. Task offer.
8. Task assignment.

When a transaction needs multiple records of the same type,
acquire their locks in ascending primary-key order.

Do not lock unrelated records.

Use separate, explicit SELECT ... FOR UPDATE operations
rather than relying on joined-query lock acquisition order.

## 3. Driver Claim Acceptance

Proposed sequence:

1. Perform a nonlocking locator read to identify vendor,
   auction, award and task IDs.
2. Lock the vendor.
3. Confirm vendor status is APPROVED.
4. Lock the auction.
5. Lock and validate the award.
6. Validate the winning bid and vendor relationship.
7. Lock the task.
8. Revalidate all task relationships and OFFERED status.
9. Lock the worker.
10. Verify worker approval and availability.
11. Lock and validate vendor-worker membership.
12. Lock the pending, unexpired task offer.
13. Check for existing active assignments.
14. Insert assignment.
15. Accept the winning offer and revoke competing offers.
16. Mark worker BUSY.
17. Mark task ASSIGNED.
18. Record the audit event.
19. Commit atomically.

The current V5 implementation does not yet follow this
complete sequence. A separate revision is required.

## 4. Vendor Suspension and Blacklisting

1. Lock the vendor row.
2. Verify the administrator's authorization.
3. Update vendor status.
4. Record reason, actor, timestamp and audit history.
5. Commit.

Both suspension and blacklisting must coordinate through
the same vendor row used by driver claim acceptance.

Existing assigned tasks must remain eligible to continue
through their normal workflow.

Vendor status must be checked when creating a NEW assignment,
not used to automatically cancel an existing assignment.

Blacklisting and restoration remain Admin-only.
These permissions must never be delegated to Subadmins.

## 5. Auction Award Revocation

Proposed sequence:

1. Identify the affected vendor and auction.
2. Lock vendor.
3. Lock auction.
4. Lock award.
5. Lock affected task, if one exists.
6. Revalidate award and task state.
7. Apply the authorized revocation.
8. Record actor, reason and event history.
9. Commit.

Do not automatically cancel an already-assigned task.
Define separate authorized handling for any assignment
that must be interrupted.

## 6. Driver Suspension

Proposed sequence:

1. Identify all relevant vendor memberships.
2. Lock relevant vendor rows in ascending ID order.
3. Lock worker.
4. Revalidate membership and worker status.
5. Apply suspension.
6. Record approval and audit history.
7. Commit.

Suspended workers must not receive new assignments.

Existing assignments require an explicit reassignment or
continuation decision. Never silently abandon an active task.

## 7. Driver Reassignment

Proposed sequence:

1. Identify vendor, auction, award and task.
2. Lock vendor.
3. Lock auction and award.
4. Lock task.
5. Lock old and new workers in ascending ID order.
6. Lock relevant memberships.
7. Lock relevant offers and assignments.
8. Revalidate task and worker eligibility.
9. Perform reassignment atomically.
10. Record the old worker, new worker, actor and reason.
11. Commit.

## 8. Deadlock and Failure Handling

- Keep transactions short.
- Use consistent lock ordering.
- Use database uniqueness constraints for assignment invariants.
- Roll back the entire transaction after any failed state transition.
- Handle MySQL deadlock error 1213 and lock timeout 1205.
- Retry only complete transactions, with bounded attempts
  and backoff.
- Do not retry authorization failures or business-rule rejections.
- Ensure retries do not duplicate audit events or assignments.

## 9. Existing Database Constraints

Review existing constraints before adding new ones.

Relevant existing design files:

- 002_auctions_and_bids.sql
- 002a_auction_award_constraints.sql
- 003_task_assignments.sql
- 003a_assignment_constraints.sql
- 003b_cross_table_integrity.sql

Do not assume that a proposed constraint exists in the live database.

## 10. Outstanding Verification

Before implementation:

1. Inspect vendor and worker status-change schemas.
2. Inspect all task assignment uniqueness constraints.
3. Review the actual foreign-key relationships.
4. Reconcile every service with the proposed lock order.
5. Check joined queries for implicit multi-table locking.
6. Build fake-transaction behavioral tests.
7. Run isolated MySQL concurrency tests with explicit authorization.
8. Verify rollback, deadlock recovery and audit completeness.

## 11. Approval Status

This document is a design proposal only.

It does not authorize:
- Database connections.
- SQL execution.
- Schema migrations.
- Production deployment.
- Changes to existing assigned tasks.

Final lock ordering requires technical review and isolated
MySQL verification before production approval.
