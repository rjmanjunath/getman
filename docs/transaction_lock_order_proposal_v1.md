# GETMAN V1 — Transaction Lock Order Proposal

Status: DESIGN PROPOSAL — NOT IMPLEMENTED OR VERIFIED

## 1. Core Principles

- Use short, explicit database transactions.
- Enforce task and worker assignment uniqueness in MySQL.
- Recheck eligibility while holding appropriate locks.
- Use deterministic lock acquisition ordering.
- Avoid unnecessary multi-table locking queries.
- Handle deadlocks and lock-wait timeouts explicitly.
- Never use client-provided worker IDs as authorization.

## 2. Task Claim

Proposed acquisition order:

1. Lock task.
2. Lock auction.
3. Lock award.
4. Validate winning bid and vendor relationships.
5. Lock vendor.
6. Lock worker.
7. Lock vendor-worker membership.
8. Lock task offer.
9. Validate active assignments.
10. Perform assignment and state updates atomically.

This sequence is provisional and requires reconciliation with
administrative operations before implementation.

## 3. Award Revocation

- Determine affected task IDs before acquiring write locks.
- Acquire locks in the agreed canonical order.
- Recheck the award and task states.
- Define whether revocation is permitted after assignment.
- Revoke pending offers when appropriate.
- Record the actor, reason and audit event.

## 4. Vendor Suspension

- Define the suspension's effective point.
- Coordinate with task claims using a common lock protocol.
- Prevent new claims after suspension becomes effective.
- Preserve existing task and assignment history.
- Define handling for already assigned tasks.

## 5. Worker Suspension or Removal

- Coordinate with active assignment transactions.
- Prevent new claims once suspension/removal is effective.
- Preserve historical assignments.
- Define reassignment and cancellation behavior.

## 6. Concurrency Guarantees

Required database constraints:

- One active assignment per task.
- One active assignment per worker.
- One approved award per auction.
- Consistent bid, award and task relationships.

Application locks complement but do not replace these constraints.

## 7. Unresolved Issues

- Final canonical ordering across all write workflows.
- MySQL join-lock scope and execution plans.
- Deadlock and lock-wait retry strategy.
- Transaction isolation assumptions.
- Administrative changes affecting multiple tasks.
- Revocation rules after task assignment.
- Offline notification and offer persistence.
- Idempotent acceptance and audit semantics.

## 8. Validation Required

Before implementation approval:

- Review all participating write workflows.
- Verify schema indexes and constraints.
- Test simultaneous claims in isolated MySQL.
- Test administrative changes racing with claims.
- Test deadlocks, rollback and retries.

No SQL execution, database connections, production changes
or deployment are authorized by this proposal.
