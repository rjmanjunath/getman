# GETMAN V1 Architecture Standard

Status: Proposed engineering baseline

## 1. Project Objective

GETMAN is the advanced next-generation upgrade of GASMAN.

Preserve proven GASMAN capabilities while introducing
advanced device management, auctions, task management,
financial management, security and analytics.

## 2. Design Principles

- Clean modular architecture.
- Fast and responsive application.
- Simple and consistent user interfaces.
- Reusable components.
- Minimum necessary dependencies.
- No unnecessary duplication of data or code.
- Secure by default.
- Maintainable and testable implementation.

## 3. Technology Stack

- Python 3.12
- FastAPI
- SQLAlchemy
- PyMySQL
- MySQL 8
- Pydantic
- Jinja2
- HTML5, CSS and JavaScript (proposed)
- WebSocket for live updates (proposed)
- Redis caching when justified by testing
- Pytest

## 4. DATA_LOGGER Integration

- Preserve the existing DATA_LOGGER application.
- Reuse original device identifiers.
- Use separately authorized read-only access.
- Never reuse production application credentials.
- Select only necessary source columns.
- Do not duplicate raw historical telemetry.
- Validate sensor units and calibration.
- Distinguish missing, invalid and stale telemetry.
- Never interpret unknown readings as safe.
- Prevent unauthorized device access.

## 5. Database Architecture

- Preserve all existing migration files.
- Retain internal numeric primary keys.
- Retain approved public reference ID format.
- Use InnoDB transactions and proper constraints.
- Apply indexes based on actual query patterns.
- Avoid cross-database foreign keys.
- Avoid unnecessary derived tables.
- Follow the global transaction-locking protocol.
- Validate migrations in an isolated environment.

## 6. Performance Architecture

- Use bounded database connection pools.
- Use pagination for large datasets.
- Avoid N+1 database queries.
- Cache only where justified.
- Use incremental device updates.
- Keep telemetry processing outside request paths.
- Avoid full-page refreshes for live data.
- Measure latency and throughput under load.
- Track cache freshness and source timestamps.

## 7. User Interface

- Consistent professional visual theme.
- Shared Admin, Subadmin and Vendor components.
- Responsive Driver and Technician interfaces.
- Clear device and task status indicators.
- Accessible colors and text labels.
- Compact tables with search and filters.
- Lightweight frontend dependencies.

## 8. Business Workflow

- Preserve approved auction and bidding rules.
- Preserve voluntary driver acceptance.
- Preserve atomic assignment constraints.
- Preserve mandatory vendor and final approvals.
- Preserve Admin-only payout authorization.
- Preserve audit and cancellation history.
- Prevent duplicate GASMAN and GETMAN dispatch.
- Do not automatically complete tasks from telemetry.

## 9. Code Organization

- Separate integration, business and API layers.
- Maintain one canonical implementation per capability.
- Preserve historical versions until replacements pass tests.
- Avoid duplicated business rules.
- Use centralized validation and error handling.
- Keep credentials out of source code.

## 10. Development Safety

- Development remains inside ~/getman.
- Preserve GASMAN and DATA_LOGGER.
- No production deployment without approval.
- No database connections without approval.
- No SQL execution without approval.
- No existing file overwrites without approval.
- Verify file integrity using SHA256.
- Use simulated data before live integration.

## 11. Proposed Performance Targets

- Cached device API: below 100 milliseconds.
- Standard database API: below 300 milliseconds.
- Dashboard initial load: below 2 seconds.
- Telemetry refresh target: 5 seconds.

These targets require realistic performance testing.

## 12. Pending Technical Validation

- DATA_LOGGER access method.
- Sensor calibration and physical measurement units.
- Historical meter scaling and rollover.
- Tank capacity units.
- Source timestamp timezone.
- Device and customer mapping semantics.
- Production telemetry event configuration.
- Redis capacity and isolation.
- Cross-application dispatch ownership.
