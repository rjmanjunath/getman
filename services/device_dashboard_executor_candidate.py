"""GETMAN repository-backed dashboard executor candidate.

Uses an injected repository.
No direct database, network, persistence or task execution.
Historical device state is not persisted.
"""

from datetime import datetime, timezone

from backend.integrations.data_logger.repository import (
    DevicePage,
    DeviceRepository,
    MAX_PAGE_SIZE,
)
from services.device_monitoring_candidate import (
    evaluate_monitoring,
)
from services.device_dashboard_query_candidate import (
    DashboardQuery,
    build_dashboard_query_response,
)


class RepositoryDashboardQueryExecutor:
    """Execute authorized dashboard queries over repository data."""

    def __init__(
        self,
        repository: DeviceRepository,
        *,
        max_sample_gap_seconds: int,
        max_devices: int = 10000,
    ):
        if not isinstance(max_sample_gap_seconds, int) or isinstance(
            max_sample_gap_seconds, bool
        ) or max_sample_gap_seconds <= 0:
            raise ValueError("Positive sample gap required")

        if type(max_devices) is not int or max_devices <= 0:
            raise ValueError("Positive maximum device count required")

        if not callable(getattr(repository, "list_snapshots", None)):
            raise TypeError("DeviceRepository required")

        self._repository = repository
        self._max_sample_gap_seconds = max_sample_gap_seconds
        self._max_devices = max_devices

    def _load_snapshots(self):
        snapshots = []
        seen = set()
        cursor = None

        while True:
            page = self._repository.list_snapshots(
                limit=MAX_PAGE_SIZE,
                after_device_id=cursor,
            )

            if not isinstance(page, DevicePage):
                raise ValueError("Invalid repository page")

            if not isinstance(page.items, tuple):
                raise ValueError("Invalid repository page items")

            if len(page.items) > MAX_PAGE_SIZE:
                raise ValueError("Repository page exceeds limit")

            previous = cursor

            for snapshot in page.items:
                device_id = snapshot.identity.device_id

                if not isinstance(device_id, str) or not device_id.strip():
                    raise ValueError("Invalid device identity")

                if previous is not None and device_id <= previous:
                    raise ValueError("Invalid cursor ordering")

                if device_id in seen:
                    raise ValueError("Duplicate device identity")

                seen.add(device_id)
                snapshots.append(snapshot)
                previous = device_id

                if len(snapshots) > self._max_devices:
                    raise ValueError("Dashboard population limit exceeded")

            next_cursor = page.next_cursor

            if next_cursor is None:
                break

            if not page.items:
                raise ValueError("Cursor without repository records")

            if next_cursor != page.items[-1].identity.device_id:
                raise ValueError("Repository cursor mismatch")

            if cursor is not None and next_cursor <= cursor:
                raise ValueError("Repository cursor did not advance")

            cursor = next_cursor

        return snapshots

    def execute(self, query, *, principal):
        if not isinstance(query, DashboardQuery):
            raise TypeError("DashboardQuery required")

        subject = getattr(principal, "subject", None)

        if not isinstance(subject, str) or not subject.strip():
            raise PermissionError("Authorized principal required")

        now = datetime.now(timezone.utc)
        snapshots = self._load_snapshots()

        results = [
            evaluate_monitoring(
                snapshot,
                now=now,
                max_sample_gap_seconds=self._max_sample_gap_seconds,
                previous=None,
            )
            for snapshot in snapshots
        ]

        return build_dashboard_query_response(
            results,
            query,
            evaluated_at=now,
        )
