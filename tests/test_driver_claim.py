import pytest

from services.driver_claim import (
    claim_gas_task,
    ClaimRejected,
)


class ForbiddenEngine:
    """Fails if any database operation is attempted."""

    def begin(self):
        raise AssertionError(
            "Database connection must not be attempted."
        )


@pytest.mark.parametrize(
    "task_id,worker_id",
    [
        (0, 1),
        (-1, 1),
        (1, 0),
        (1, -1),
        (0, 0),
    ],
)
def test_invalid_claim_ids(task_id, worker_id):
    with pytest.raises(ClaimRejected):
        claim_gas_task(
            ForbiddenEngine(),
            task_id,
            worker_id,
        )
