
"""Offline authenticated driver identity binding.

Principal and repository records must be trusted
and transaction-locked by the integration layer.

This module does not acquire locks, verify JWT
signatures, or connect to a database.
"""

from types import MappingProxyType
from copy import deepcopy


class DriverIdentityDenied(ValueError):
    pass


def require(condition):
    if condition is not True:
        raise DriverIdentityDenied(
            "Driver identity or eligibility rejected"
        )


def valid_id(value):
    return (
        type(value) is int
        and 1 <= value <= (1 << 64) - 1
    )


def bind_driver_identity(
    principal,
    account,
    session,
    revision,
    worker,
    membership,
    winning_vendor_id,
    now,
    authorize_locked,
    verify_actor_worker,
    verify_worker,
):
    require(valid_id(winning_vendor_id))

    for record in (
        principal, account, session,
        worker, membership,
    ):
        require(type(record) is dict)

    principal, account, session, worker, membership = (
        deepcopy((
            principal, account, session,
            worker, membership,
        ))
    )

    snapshot = deepcopy((
        principal, account, session,
        worker, membership,
    ))

    require(principal.get("role") == "DRIVER")

    actor_id = principal.get("user_id")
    worker_id = worker.get("id")

    require(valid_id(actor_id))
    require(valid_id(worker_id))

    require(valid_id(account.get("user_id")))
    require(account["user_id"] == actor_id)

    require(valid_id(account.get("id")))
    require(account["id"] == actor_id)

    require(valid_id(worker.get("user_id")))
    require(worker["user_id"] == actor_id)

    require(worker.get("worker_type") == "DRIVER")

    try:
        require(
            authorize_locked(
                principal, account, session,
                revision, now,
            ) is True
        )

        verify_actor_worker(
            actor_id, "DRIVER", worker
        )

        evidence = verify_worker(
            worker_id,
            winning_vendor_id,
            "DRIVER",
            worker,
            account,
            membership,
        )

    except (KeyError, TypeError, AttributeError) as error:
        raise DriverIdentityDenied(
            "Malformed identity evidence"
        ) from error

    require(type(evidence) is dict)

    require(valid_id(evidence.get("worker_id")))
    require(valid_id(evidence.get("user_id")))

    require(evidence["worker_id"] == worker_id)
    require(evidence["user_id"] == actor_id)

    require(
        evidence.get("winning_vendor_membership")
        is True
    )

    require(
        evidence.get("worker_eligible") is True
    )

    require((
        principal, account, session,
        worker, membership,
    ) == snapshot)

    return MappingProxyType(dict(
        actor_user_id=actor_id,
        driver_worker_id=worker_id,
        vendor_id=winning_vendor_id,
        role="DRIVER",
        worker_identity_verified=True,
        winning_vendor_membership=True,
        worker_eligible=True,
    ))
