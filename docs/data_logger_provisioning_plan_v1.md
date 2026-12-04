# GETMAN V1 DATA_LOGGER Provisioning Plan

Status: OFFLINE DRAFT - DO NOT EXECUTE

## 1. Preconditions

Separate authorization is required for every database stage.
Inspect all getman_reader account host variants.
Stop on any existing account conflict.
Review authentication, TLS, host matching, mandatory roles,
proxy grants and effective privileges.
Do not retrieve password hashes or existing credentials.

## 2. Proposed locked account creation

CREATE USER 'getman_reader'@'127.0.0.1'
IDENTIFIED WITH caching_sha2_password
BY RANDOM PASSWORD
WITH MAX_USER_CONNECTIONS 5
ACCOUNT LOCK;

Do not use CREATE USER IF NOT EXISTS.
Approve secure generated-password capture before execution.
Keep the account locked during privilege provisioning.

## 3. Exact proposed column grants

GRANT SELECT (address, coordinates, customer_name, device_id)
ON data_logger.devicelist
TO 'getman_reader'@'127.0.0.1';

GRANT SELECT (device_id, gas_detector, gas_level, line_pressure, log_time, meter1, meter2, meter3, meter4, power_level, tank_pressure)
ON data_logger.device_log_current
TO 'getman_reader'@'127.0.0.1';

GRANT SELECT (ang2_lower_limit, ang3_lower_limit, ang5_lower_limit, ang6_lower_limit, device_id)
ON data_logger.analog
TO 'getman_reader'@'127.0.0.1';

GRANT SELECT (device_id, http_post_interval)
ON data_logger.slave_config
TO 'getman_reader'@'127.0.0.1';

GRANT SELECT (device_id, firmware_version, product_model)
ON data_logger.home_config
TO 'getman_reader'@'127.0.0.1';

## 4. Proposed privilege inspection

SHOW GRANTS FOR 'getman_reader'@'127.0.0.1';

Require exactly the intended column-level SELECT privileges.
No global data privileges, broad SELECT, grant option,
administrative privileges or additional roles.
SHOW GRANTS alone does not establish all effective privileges.

## 5. Activation gate

Proposed statement, requiring separate approval:

ALTER USER 'getman_reader'@'127.0.0.1' ACCOUNT UNLOCK;

Before unlock, approve credential storage, authentication
transport, effective privileges and validation procedures.

After authorized authentication, verify CURRENT_USER()
matches the exact dedicated account.

## 6. Validation boundary

Use separately approved non-destructive permission tests.
Do not retrieve real device records during provisioning.
Never attempt destructive DML or DDL to test denial.
Keep GETMAN integration disabled.

## 7. Live integration prerequisites

Confirm source timestamp semantics and device authorization.
Approve bounded live retrieval and performance validation.
Review connection budgets before adding workers.

## 8. Scope

Five tables, 25 columns, five SELECT grant drafts.
No database operations authorized by this document.
