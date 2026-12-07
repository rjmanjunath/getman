# GETMAN Development Instructions

## Objective

Complete the existing GETMAN application.
Do not rebuild the application unnecessarily.
Inspect existing implementation before making changes.

## Environment

- Local WSL2 GETMAN-Ubuntu only
- Project directory: ~/getman
- Backend: Python FastAPI
- Frontend: React and TypeScript
- Database: MySQL
- Local development database: getman_local45_atomic

## Strict Safety Rules

1. Never access or modify the production server.
2. Never modify GASMAN.
3. Never modify Medlynk 2.0.
4. Never write to DATA_LOGGER.
5. Preserve database/getman.sql.
6. Never deploy automatically.
7. Never modify PM2 or production gateway configuration.
8. Never expose passwords, JWTs or database credentials.
9. Never reset the database without explicit approval.
10. Never install unnecessary dependencies.
11. Never execute sudo without explicit approval.
12. Never push changes to GitHub automatically.
13. Never weaken authentication or authorization to pass tests.
14. Never delete existing business records.
15. Request approval before database schema changes.

## Development Rules

- Read actual source files before editing.
- Reuse existing verified implementations.
- Resolve imports from actual source files.
- Use small, reviewable changes.
- Run relevant tests after each change.
- Fix test failures before continuing.
- Preserve existing API compatibility.
- Preserve role-based authorization.
- Preserve audit history.
- Use restricted database accounts.
- Maintain SHA256 evidence.
- Keep the application lightweight.
- Report actual test results, not expected results.

## Completion Report

Report:

- Files inspected
- Files modified
- Changes implemented
- Tests executed
- Tests passed
- Tests failed
- Remaining blockers
- Security implications
- Rollback instructions

Production deployment requires separate user approval.