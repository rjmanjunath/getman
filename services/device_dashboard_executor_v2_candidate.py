"""Offline authorization-scoped dashboard executor candidate."""

from datetime import datetime, timezone
from typing import Protocol

from backend.integrations.data_logger.models import DeviceSnapshot
from backend.integrations.data_logger.repository import (
    RepositoryDataError,
    validate_device_id,
)
from services.device_monitoring_candidate import evaluate_monitoring
from services.device_dashboard_query_candidate import (
    DashboardQuery,
    build_dashboard_query_response,
)


class DashboardAuthorizationResolver(Protocol):
    """Trusted server-side authorization provider."""

    def authorized_device_ids(
        self,
        *,
        principal: object,
    ) -> tuple[str, ...] | None:
        """Return explicit permitted IDs or None to deny."""
        ...


class DenyAllDashboardAuthorization:
    """Fail-closed default when authorization is unconfigured."""

    def authorized_device_ids(
        self,
        *,
        principal: object,
    ) -> None:
        return None



def _validate_authorized_scope(
    scope: object,
    *,
    max_devices: int,
) -> tuple[str, ...]:
    """Validate the complete scope before any device reads."""

    if scope is None:
        raise PermissionError("Dashboard access denied")

    if type(max_devices) is not int or max_devices < 1:
        raise ValueError("Invalid authorization population limit")

    if type(scope) is not tuple:
        raise PermissionError("Invalid authorization scope")

    if len(scope) > max_devices:
        raise PermissionError("Authorization scope exceeds limit")

    seen = set()

    for device_id in scope:
        if type(device_id) is not str:
            raise PermissionError("Invalid authorized device ID")

        try:
            validate_device_id(device_id)
        except ValueError:
            raise PermissionError(
                "Invalid authorized device ID"
            ) from None

        if device_id in seen:
            raise PermissionError("Duplicate authorized device ID")

        seen.add(device_id)

    return tuple(sorted(scope))



class ScopedRepositoryDashboardQueryExecutor:
    """Dashboard executor restricted to authorized device IDs."""

    def __init__(
        self,
        repository,
        *,
        max_sample_gap_seconds: int,
        max_devices: int,
        authorization: DashboardAuthorizationResolver | None = None,
    ) -> None:
        if (
            type(max_sample_gap_seconds) is not int
            or max_sample_gap_seconds < 1
        ):
            raise ValueError("Invalid sample gap limit")

        if type(max_devices) is not int or max_devices < 1:
            raise ValueError("Invalid authorization population limit")

        if not callable(getattr(repository, "get_snapshot", None)):
            raise TypeError("Invalid scoped repository")

        if authorization is None:
            authorization = DenyAllDashboardAuthorization()

        if not callable(
            getattr(authorization, "authorized_device_ids", None)
        ):
            raise TypeError("Invalid authorization resolver")

        self._repository = repository
        self._authorization = authorization
        self._max_devices = max_devices
        self._max_sample_gap_seconds = max_sample_gap_seconds



    def _load_authorized_snapshots(
        self,
        device_ids: tuple[str, ...],
    ) -> list[DeviceSnapshot]:
        """Retrieve only previously validated authorized IDs."""

        snapshots = []

        for device_id in device_ids:
            snapshot = self._repository.get_snapshot(device_id)

            if snapshot is None:
                raise RepositoryDataError(
                    "Authorized device unavailable"
                )

            if not isinstance(snapshot, DeviceSnapshot):
                raise RepositoryDataError("Invalid device snapshot")

            if snapshot.identity.device_id != device_id:
                raise RepositoryDataError("Snapshot identity mismatch")

            for record in (snapshot.telemetry, snapshot.thresholds):
                if record is not None and record.device_id != device_id:
                    raise RepositoryDataError(
                        "Nested snapshot identity mismatch"
                    )

            snapshots.append(snapshot)

        return snapshots



    def execute(
        self,
        query: DashboardQuery,
        *,
        principal: object,
    ) -> dict:
        """Execute a dashboard query within an authorized scope."""

        if not isinstance(query, DashboardQuery):
            raise TypeError("Invalid dashboard query")

        subject = getattr(principal, "subject", None)
        if type(subject) is not str or not subject.strip():
            raise PermissionError("Dashboard access denied")

        scope = self._authorization.authorized_device_ids(
            principal=principal,
        )

        device_ids = _validate_authorized_scope(
            scope,
            max_devices=self._max_devices,
        )

        snapshots = self._load_authorized_snapshots(device_ids)
        evaluated_at = datetime.now(timezone.utc)

        results = [
            evaluate_monitoring(
                snapshot,
                now=evaluated_at,
                max_sample_gap_seconds=self._max_sample_gap_seconds,
                previous=None,
            )
            for snapshot in snapshots
        ]

        return build_dashboard_query_response(
            results,
            query,
            evaluated_at=evaluated_at,
        )
