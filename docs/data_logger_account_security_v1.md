# GETMAN V1 DATA_LOGGER Account Security Design

Status: OFFLINE DRAFT - NOT AUTHORIZED FOR EXECUTION

## 1. Objective

Provide dedicated database-enforced least-privilege
access for the current-device integration.

Preserve existing GASMAN and DATA_LOGGER accounts,
schemas, services and production operations.

## 2. Proposed account

- Username: getman_reader
- Account host: 127.0.0.1
- Client host: 127.0.0.1
- Port: 3306, subject to verification
- Database: data_logger
- Driver: mysql+pymysql
- Authentication: caching_sha2_password, pending review
- Initial account state: locked
- Integration enabled: false

Account availability, host matching and authentication
compatibility require separately authorized verification.

Never reuse an existing account or shared application
credential. Stop if an account conflict is identified.

## 3. Permission boundary

Only column-level SELECT privileges are proposed.
No database-wide or table-wide SELECT grants.

No global privileges, administrative privileges,
write privileges, grant option or assigned roles.

Effective mandatory roles, inherited privileges,
proxy grants and account matching must be reviewed.

The exact current permission scope follows.

### data_logger.devicelist

- address
- coordinates
- customer_name
- device_id

### data_logger.device_log_current

- device_id
- gas_detector
- gas_level
- line_pressure
- log_time
- meter1
- meter2
- meter3
- meter4
- power_level
- tank_pressure

### data_logger.analog

- ang2_lower_limit
- ang3_lower_limit
- ang5_lower_limit
- ang6_lower_limit
- device_id

### data_logger.slave_config

- device_id
- http_post_interval

### data_logger.home_config

- device_id
- firmware_version
- product_model

## 4. Resource limits

Proposed initial single-engine configuration:

- Application pool size: 2
- Application maximum overflow: 2
- Maximum pooled connections per engine: 4
- Proposed account MAX_USER_CONNECTIONS: 5
- Connection timeout: 5 seconds
- Read and write timeout: 5 seconds
- Pool wait timeout: 5 seconds
- Query execution hint: 3000 milliseconds

These are initial design values, not measured limits.
Review the total connection budget before adding
application workers or additional integration engines.

## 5. Credential requirements

Use a dedicated strong randomly generated secret.
Never place real credentials in source, documentation,
command arguments, terminal transcripts or chat.

Secret storage and rotation require separate review.
Authentication transport security must be verified.

Do not enable the integration or configure a real
password during offline preparation.

## 6. Application security limitations

The canonical configuration rejects root but does not
enforce the exact dedicated account name.

Local host validation does not prove account identity.
SecretStr is not encrypted secret storage.

The repository factory is not a security boundary.
Pool disposal does not permanently prevent reconnection.

Column grants do not restrict individual device rows.
Application-level device authorization is mandatory.

Query execution hints do not guarantee end-to-end
timeouts. Live query performance remains unverified.

## 7. Activation prerequisites

- Verify account name and host availability.
- Verify authentication and transport compatibility.
- Review mandatory roles and effective privileges.
- Obtain separate account creation authorization.
- Obtain separate column grant authorization.
- Verify effective least-privilege access.
- Confirm source telemetry timestamp semantics.
- Approve secure credential storage.
- Approve bounded live query validation separately.
- Confirm application-level device authorization.

## 8. Scope exclusions

No historical telemetry, consumption analytics,
customer association tables or remote device control.

No account creation, database connection, SQL execution,
privilege changes or production deployment authorized.

## 9. Offline acceptance

The canonical query source and existing permission
specification were reconciled exactly.

Required tables: 5
Required source columns: 25
