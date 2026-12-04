# GETMAN Authentication Transaction Protocol V1

STATUS: STAGING DESIGN ONLY
DATABASE ACCESS: NOT AUTHORIZED
PRODUCTION DEPLOYMENT: HOLD

## 1. Transaction boundaries

Every refresh rotation must execute in one database transaction.

## 2. Lock ordering

Use the following global lock order:

1. User authorization revision row.
2. Parent session row.
3. Refresh token row.

All authentication operations must follow this order.

Use SELECT FOR UPDATE for mutable records.

## 3. Successful refresh rotation

1. Begin transaction.
2. Lock authorization revision.
3. Lock parent session.
4. Lock refresh token.
5. Validate user, session and revision.
6. Validate token hash and expiry.
7. Mark old token consumed.
8. Create replacement token hash.
9. Insert replacement token.
10. Update session activity.
11. Commit.
12. Return raw replacement token only after commit.

## 4. Replay detection

A valid previously consumed token presented again
must trigger session-wide revocation.

Within the same transaction:

1. Revoke parent session.
2. Revoke all unconsumed refresh tokens.
3. Preserve token history.
4. Commit revocation.
5. Reject authentication.

## 5. Failure handling

Any database failure during rotation must roll back
all token and session changes.

Never return a replacement token before commit.

## 6. Session revocation

Lock records using the prescribed global order.

Revoke the session and all associated active refresh
tokens atomically.

## 7. Authorization revision

Increment the user's authorization revision
transactionally.

Existing sessions with an older revision must fail
authentication.

## 8. Concurrency

Two concurrent rotations must not both succeed.

The second request must observe the committed state
after obtaining the required locks.

Consumed-token replay must be handled according
to the replay policy.

## 9. Expired records

Expired tokens must not be accepted.

Historical records must be preserved.

Expired records must not prevent legitimate
new sessions or token generations.

## 10. Testing requirements

- Successful rotation.
- Concurrent rotation.
- Consumed-token replay.
- Session-wide revocation.
- Transaction rollback.
- Expired-token rejection.
- Authorization revision mismatch.
- Replacement-token uniqueness.
- Independent device sessions.
- Deadlock and retry handling.

All tests must use isolated test fixtures.

No live database connections are permitted
during offline policy testing.
