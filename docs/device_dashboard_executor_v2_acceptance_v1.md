# GETMAN V1 - LT.8C.6 Acceptance Record

## 1. Acceptance status

Date: 2026-11-24
Stage: LT.8C.6
Scope: Authorization-scoped dashboard executor V2
Status: LIMITED OFFLINE ACCEPTANCE

## 2. Verified regression evidence

- Previously accepted regression cases: 315/315.
- New V2 authorization and functional cases: 95/95.
- Combined regression: 410/410 passed in 1.64 seconds.
- Regression suites: 10.
- Failed reports: 0.
- Skipped reports: 0.
- Blocked connection attempts: 0.
- Pytest exit code: 0.
- Regression process exit code: 0.
- Protected files before regression: 52/52.
- Protected files after regression: 52/52.
- Independent final integrity checkpoint: 52/52.
- Regression runner post-execution integrity: PASSED.

## 3. Accepted candidate fingerprints

Executor:
services/device_dashboard_executor_v2_candidate.py
SHA256: 7bf3b59a1f24fb9f9ea9ccb2e8af0e29f16dab51bde713d1a5beb925b10f064b

Tests:
tests/test_device_dashboard_executor_v2_candidate.py
SHA256: 6b6492a9471947966fcc3ad811bc2e752b9e02bf0dfb80688d7825b35f3597b1

Regression runner:
/tmp/getman_lt8c6_sdjt7ev0/regression410.py
SHA256: 95822d988f0f83beaa0d8234a89eb92f4667803a1222f4644eedf43ba6cade7a

## 4. Accepted authorization behavior

- Default authorization denies access when no resolver is configured.
- Invalid principal subjects are rejected before repository reads.
- Authorization is resolved separately for each execution.
- The complete authorized scope is validated before device retrieval.
- Invalid scope types, duplicate IDs and excessive scopes are rejected.
- An explicitly empty authorized scope returns an empty dashboard.
- Only exact authorized device identifiers are retrieved.
- Device identifiers are not expanded as wildcard expressions.
- Unrestricted repository listing is not used by the V2 executor.
- Missing or invalid authorized snapshots fail the complete request.
- Outer and nested snapshot identity mismatches are rejected.
- Retrieval failures prevent premature telemetry evaluation.
- Authorization changes between requests are respected.
- Synthetic cross-principal isolation tests passed.

## 5. Accepted functional and privacy behavior

- Existing canonical telemetry conversions are preserved.
- Current, stale and missing telemetry behavior is preserved.
- All authorized snapshots are retrieved before evaluation begins.
- A single UTC evaluation timestamp is shared across the response.
- Search and filters operate only on the authorized population.
- Summary counts represent the filtered authorized population.
- Sorting and pagination remain within the authorized population.
- Unauthorized device identifiers are excluded from the response.
- Private customer and location details are excluded.
- Raw meter records and threshold configuration are excluded.
- Synthetic response privacy and strict JSON serialization tests passed.
- All 315 previously accepted regression cases remain passing.

These guarantees are limited to the tested offline candidate behavior.
They do not establish production authentication or authorization security.

## 6. Known limitations

- Principal validation is not real authentication.
- The authorization resolver is a trusted dependency.
- Production role-to-device mapping is not implemented.
- Concurrent authorization revocation is not guaranteed.
- Persistent alarm history and monitoring state are not integrated.
- Cross-device transactional snapshot consistency is not guaranteed.
- Exact device retrieval requires one repository call per authorized ID.
- End-to-end execution deadlines are not implemented.
- API exception mapping and sanitization remain pending.
- Connection guards are process-level, not an OS network sandbox.
- Synthetic regression duration is not a live performance benchmark.
- Temporary regression runner dependencies require durable archival.
- The V1 executor is preserved but is not approved for activation.

## 7. Security and activation restrictions

- Acceptance applies only to the isolated offline V2 candidate.
- No live database access or production deployment is authorized.
- No API activation, service restart or dispatch activation is authorized.
- No database account, privilege or certificate changes are authorized.
- GASMAN and DATA_LOGGER production behavior must remain unchanged.
- Medlynk2.0 must not be inspected or modified.
- Strict TLS, protected credentials and effective privilege verification
  remain prerequisites for secure live integration.

## 8. Proposed subsequent development

- LT.8D: Role-based device visibility and authorization policy.
- LT.8E: Protected offline dashboard API integration.
- LT.8F: GETMAN dashboard frontend development.
- LT.8G: Responsive desktop and mobile layouts.
- LT.8H: Integrated regression and performance verification.
- LT.8I: Secure live integration after approved security gates.
- LT.8J: Final dashboard acceptance.

Subsequent development and activation require applicable approval.
This record does not authorize production use.
