# GETMAN V1 DATA_LOGGER Permission Specification

Status: DRAFT - NOT AUTHORIZED FOR EXECUTION

## 1. Purpose

Provide least-privilege access for current-device integration.
Preserve DATA_LOGGER and GASMAN production systems.

## 2. Proposed account

- Account name: getman_reader
- Connection: local server only
- Source database: data_logger
- Authentication: dedicated secret
- Root credentials: prohibited
- Integration enabled by default: NO

The final account host and authentication settings require
separate review and authorization.

## 3. Approved access design

Proposed column-level SELECT permissions only.
No database-wide or table-wide SELECT grants.

### data_logger.devicelist

- device_id
- customer_name
- address
- coordinates

### data_logger.device_log_current

- device_id
- gas_level
- gas_detector
- tank_pressure
- line_pressure
- power_level
- meter1
- meter2
- meter3
- meter4
- log_time

### data_logger.analog

- device_id
- ang2_lower_limit
- ang3_lower_limit
- ang5_lower_limit
- ang6_lower_limit

### data_logger.slave_config

- device_id
- http_post_interval

### data_logger.home_config

- device_id
- product_model
- firmware_version

## 4. Prohibited access

- INSERT, UPDATE and DELETE
- CREATE, ALTER, DROP and TRUNCATE
- GRANT OPTION and administrative privileges
- Unnecessary roles or inherited privileges
- Access to unrelated application databases
- Device passwords and configuration passwords
- Session identifiers and unnecessary contact information
- Remote device control

## 5. Credential handling

Never embed real passwords in source code, documentation,
terminal commands, logs or chat messages.

Use a separately approved secret configuration mechanism.

## 6. Activation prerequisites

- Separate account creation authorization
- Verify account name and host availability
- Review effective grants and inherited roles
- Verify actual telemetry timestamp semantics
- Approve bounded live query validation separately
- Confirm application-level device authorization
- Verify no automatic production activation

## 7. Validation limitations

Offline tests do not establish effective database privileges.
MySQL query plans and execution behavior remain unverified.

The repository factory is not a database security boundary.
The source account must enforce least privilege independently.

## 8. Future extensions

Historical telemetry, consumption analytics and customer
associations require separately reviewed permission scopes.

## 9. Current scope

Five tables and 25 required source columns.

No account creation, credential changes, SQL execution,
database connections or production deployment are authorized
by this document.
