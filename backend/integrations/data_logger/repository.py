"""Read-only DATA_LOGGER repository contract.

Includes an in-memory implementation for isolated development.
No SQL, credentials, network access or database connections.

Repository methods are internal interfaces, not public APIs.
Authorization must be enforced by the calling service.
"""

from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from backend.integrations.data_logger.models import DeviceSnapshot


MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 50


class RepositoryError(Exception):
    """Base repository error."""


class RepositoryUnavailable(RepositoryError):
    """Source access failed or is unavailable."""


class RepositoryDataError(RepositoryError):
    """Source data violates the repository contract."""


@dataclass(frozen=True, slots=True)
class DevicePage:
    items: tuple[DeviceSnapshot, ...]
    next_cursor: str | None


def validate_device_id(device_id: str) -> None:
    if (
        not isinstance(device_id, str)
        or not device_id.strip()
        or len(device_id) > 45
    ):
        raise ValueError("Invalid device ID")


def validate_page_request(
    limit: int,
    after_device_id: str | None,
) -> None:
    if (
        type(limit) is not int
        or not 1 <= limit <= MAX_PAGE_SIZE
    ):
        raise ValueError("Page size must be between 1 and 200")

    if after_device_id is not None:
        validate_device_id(after_device_id)


class DeviceRepository(Protocol):

    def get_snapshot(
        self,
        device_id: str,
    ) -> DeviceSnapshot | None:
        """Return one device or None when it does not exist."""
        ...

    def list_snapshots(
        self,
        *,
        limit: int = DEFAULT_PAGE_SIZE,
        after_device_id: str | None = None,
    ) -> DevicePage:
        """Return a bounded page in stable device ID order."""
        ...


class InMemoryDeviceRepository:
    """Immutable simulated device collection for testing."""

    def __init__(
        self,
        snapshots: Iterable[DeviceSnapshot],
    ) -> None:
        devices = {}

        for snapshot in snapshots:
            device_id = snapshot.identity.device_id
            validate_device_id(device_id)

            if device_id in devices:
                raise RepositoryDataError(
                    "Duplicate device identity"
                )

            for item in (
                snapshot.telemetry,
                snapshot.thresholds,
            ):
                if (
                    item is not None
                    and item.device_id != device_id
                ):
                    raise RepositoryDataError(
                        "Snapshot identity mismatch"
                    )

            devices[device_id] = snapshot

        self._devices = devices
        self._device_ids = tuple(sorted(devices))

    def get_snapshot(
        self,
        device_id: str,
    ) -> DeviceSnapshot | None:
        validate_device_id(device_id)
        return self._devices.get(device_id)

    def list_snapshots(
        self,
        *,
        limit: int = DEFAULT_PAGE_SIZE,
        after_device_id: str | None = None,
    ) -> DevicePage:

        validate_page_request(
            limit,
            after_device_id,
        )

        start = (
            bisect_right(
                self._device_ids,
                after_device_id,
            )
            if after_device_id is not None
            else 0
        )

        end = start + limit
        selected = self._device_ids[start:end]

        items = tuple(
            self._devices[device_id]
            for device_id in selected
        )

        next_cursor = (
            selected[-1]
            if selected and end < len(self._device_ids)
            else None
        )

        return DevicePage(
            items=items,
            next_cursor=next_cursor,
        )
