# GETMAN V1 DATA_LOGGER Provisioning Rollback

Status: OFFLINE DRAFT - DO NOT EXECUTE

## 1. Recovery boundary

Only the dedicated account newly created by an authorized
GETMAN provisioning operation may be modified or removed.

Never modify an existing conflicting account.
Account-management statements are not one rollbackable
transaction. Partial provisioning must be anticipated.

## 2. Provisioning failure

Stop immediately after an unexpected error.
Confirm account identity and creation history.
Inspect the actual outcome before attempting recovery.
Keep any newly created account locked.

## 3. Proposed emergency isolation

Requires separate administrative authorization:

ALTER USER 'getman_reader'@'127.0.0.1' ACCOUNT LOCK;

Disable GETMAN integration through its approved runtime
configuration procedure.

Account locking does not terminate existing sessions.
Identify and terminate only confirmed dedicated-account
sessions under separate authorization.

Never terminate unrelated application sessions.

## 4. Proposed complete rollback

Only after verifying account creation history, draining
dedicated sessions and obtaining removal authorization:

DROP USER 'getman_reader'@'127.0.0.1';

Account deletion does not automatically terminate all
existing sessions.

Do not use DROP USER IF EXISTS to conceal discrepancies.
Never remove a pre-existing account.

## 5. Credential recovery

Revoke or rotate the dedicated secret using the approved
secret management mechanism.

Do not expose credentials in logs, commands or chat.
Review temporary credential capture artifacts.

## 6. Recovery acceptance

Verify the dedicated account is locked or removed.
Verify no unexpected dedicated sessions remain.
Verify existing application accounts are unchanged.
Verify GETMAN integration remains disabled.
Verify the accepted offline file integrity checkpoint.

## 7. Prohibited recovery operations

No schema restoration or database import.
No unrelated account or privilege modifications.
No global privilege revocation.
No server restart or global configuration changes.
No production deployment.

## 8. Authorization

All database-side recovery operations require approval.
This document contains offline drafts only.
