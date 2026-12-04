# GETMAN V1 - Live Telemetry Observations

## Status

Observation date: 2026-11-24.

LT.1 and LT.2 bounded read-only inspections completed.
LT.3A canonical source inspection completed.
LT.4A regression preparation completed.
LT.4B regression execution passed.

This document records historical observations and offline
regression results, not current live device status.

## Observed production environment

DATA_LOGGER remains the original telemetry source.
GASMAN remains the existing operational application.
GETMAN is an advanced upgrade under isolated development.

Observed registry population: four devices.
Devices with advancing telemetry timestamps: two.
Device with stale telemetry: one.
Registered device without matching telemetry: one.

The missing device also lacked matching configuration
and GASMAN calculated status records during inspection.

## Reference software conversions

Gas percentage: raw gas level multiplied by 20.
Existing GETMAN gas percentage uses whole-number rounding.

Tank pressure: raw tank pressure multiplied by 4.
Line pressure: raw line pressure multiplied by 0.4.

Legacy GASMAN detector conversion maps 4 through 20
to zero through 100 percent with clamping.

Observed detector readings were below 4.
GETMAN rejects these as invalid normalized measurements
rather than interpreting them as confirmed zero leakage.

Software compatibility does not establish calibration.

## Classification and thresholds

Observed gas lower threshold: 750.

The corresponding raw gas classification boundaries
are 0.75 and 1.50, equivalent to 15 and 30 percent.

Thresholds must remain device-specific.

Observed reporting interval: 10.
The regression interprets this interval as seconds.

GETMAN tests the four-interval connectivity boundary.
Future timestamps and missing inputs produce UNKNOWN.

Actual writer timestamp semantics remain unconfirmed.

## Regression fixtures

Synthetic identifiers are used in the test file.
Evaluation timestamps are fixed synthetic values.
Observed sensor readings inform the fixture inputs.

The fixtures are not complete production record exports.

Observed gas examples:

- Raw 0.872: rounded percentage 17.
- Raw 4.643: rounded percentage 93.
- Raw 0.263: rounded percentage 5.

The stale device retains its last-known measurement,
but current operational classification is UNKNOWN.

Missing telemetry is represented explicitly.

## GASMAN compatibility limitations

Production calculated records can lag source telemetry.

Values from different source timestamps must not be
treated as evidence of incorrect conversion formulas.

Legacy status logic has inconsistent transition timestamps.

Legacy inner joins can omit registered devices with
missing telemetry or configuration.

Legacy wall-clock gas stability can extend without
requiring a fresh telemetry sample.

GETMAN must not copy these weaknesses.

## Accepted offline regression

Test file:
tests/test_live_telemetry_regression_v1.py

SHA256:
f305d0b1b1eea373fd1a0a6fd7737adac416f7251f8bb47819e2b313935bbd11

Reported LT.4B execution:

- Telemetry processor tests: 34.
- Device status tests: 50.
- Device state tests: 26.
- Real-observation regression tests: 15.
- Total collected: 125.
- Total passed: 125.
- Execution time: 0.52 seconds.
- Pytest exit code: 0.
- Blocked connection attempts: 0.
- Protected baseline before and after: 38/38.

These are selected offline tests, not full-system
integration or production acceptance.

Connection guards are process-local Python protections,
not an operating-system security sandbox.

## Monitoring candidate requirements

Reuse existing telemetry conversion, status evaluation
and sample-based state transition components.

Separate measurement quality from connectivity.

Separate last-known measurements from current readings.

Preserve registered devices with missing telemetry.

Preserve active and latched alarm distinctions.

Do not infer physical safety from invalid readings.

Do not automatically create, assign or complete tasks
from this monitoring candidate.

Do not introduce database or network access into
the pure monitoring evaluation layer.

## Remaining validation gates

- DATA_LOGGER writer timestamp semantics.
- Physical detector signal range and calibration.
- Physical gas and pressure sensor calibration.
- Power measurement specification.
- Meter scaling and consumption calculations.
- Source authorization and device visibility.
- GETMAN strict TLS and endpoint identity verification.
- Dedicated protected credentials.
- Bounded live integration and performance acceptance.
- Explicit operational activation approval.

## Safety boundary

GASMAN and DATA_LOGGER production remain unchanged.

GETMAN live database integration remains disabled.

No certificate, account, privilege, firmware,
production configuration or service changes authorized.

No concurrent automated dispatch for the same device.

Medlynk2.0 is outside the authorized inspection scope.
