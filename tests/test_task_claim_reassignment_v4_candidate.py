
from copy import deepcopy
import pytest

from test_task_claim_evidence_v4_candidate import (
    NOW, t, evaluate, DENIALS,
    initial_records, verify_integrity,
)

def renewed_records(role="ADMIN"):
    records = initial_records()
    reason = "Voluntary driver cancellation"

    records["assignments"] = [dict(
        id=200, task_id=10, worker_id=20,
        assignment_method="DRIVER_ACCEPTANCE",
        status="REVOKED",
        assigned_at=t(-40),
        ended_at=t(-30),
        end_reason=reason,
    )]

    records["cancellations"] = [dict(
        id=100, task_id=10, vendor_id=40,
        driver_worker_id=20,
        assignment_id=200,
        cancellation_event_id=400,
        cancelled_by_user_id=120,
        reason=reason,
        cancelled_at=t(-30),
    )]

    records["events"] = [dict(
        id=400, task_id=10,
        actor_user_id=120,
        event_type="DRIVER_ASSIGNMENT_CANCELLED",
        previous_status="ASSIGNED",
        new_status="AWAITING_ASSIGNMENT",
        event_details=dict(
            assignment_id=200,
            driver_worker_id=20,
        ),
        created_at=t(-30),
    )]

    records["generations"] = [
        dict(
            task_id=10, offer_generation=0,
            status="CLOSED",
            created_at=t(-50),
            closed_at=t(-40),
        ),
        dict(
            task_id=10, offer_generation=1,
            status="OPEN",
            created_at=t(-20),
            closed_at=None,
        ),
    ]

    records["offers"] = [
        dict(
            id=300, task_id=10,
            driver_worker_id=20,
            offer_generation=0,
            status="ACCEPTED",
            offered_at=t(-50),
            accepted_at=t(-40),
            expires_at=t(-30),
        ),
        dict(
            id=301, task_id=10,
            driver_worker_id=20,
            offer_generation=1,
            status="PENDING",
            offered_at=t(-20),
            accepted_at=None,
            expires_at=t(30),
        ),
        dict(
            id=302, task_id=10,
            driver_worker_id=21,
            offer_generation=1,
            status="PENDING",
            offered_at=t(-20),
            accepted_at=None,
            expires_at=t(30),
        ),
    ]

    records["authorizations"] = [dict(
        id=500, task_id=10, vendor_id=40,
        driver_worker_id=20,
        cancellation_id=100,
        authorized_by_user_id=(
            60 if role == "ADMIN" else 61
        ),
        authorized_by_role=role,
        offer_generation=1,
        request_id="renewal-001",
        request_fingerprint="a"*64,
        reason="Voluntary reassignment",
        status="ACTIVE",
        authorized_at=t(-20),
        expires_at=t(10),
        closed_at=None,
        consumed_assignment_id=None,
    )]

    return records

def historical_authority(row):
    return (
        row.get("vendor_id") == 40
        and (
            row.get("authorized_by_user_id"),
            row.get("authorized_by_role"),
        ) in ((60, "ADMIN"), (61, "VENDOR"))
    )

def renewed_claim(records, driver=20, **changes):
    arguments = dict(
        driver=driver,
        offer_id=301 if driver == 20 else 302,
        generation=1,
        authority=historical_authority,
    )
    arguments.update(changes)

    return evaluate(records, **arguments)

@pytest.mark.parametrize("role", ["ADMIN", "VENDOR"])
def test_renewed_personal_claim(role):
    records = renewed_records(role)
    result = renewed_claim(records)

    assert result["task_id"] == 10
    assert result["offer_generation"] == 1
    assert result["claimable_task"] is True
    assert result["history_verified"] is True
    assert result["cross_history_verified"] is True
    assert result["renewal_verified"] is True
    assert result["previously_cancelled"] is True
    assert result["personal_authorization_required"] is True
    assert result["personal_authorization_valid"] is True
    assert result["authorization_id"] == 500

@pytest.mark.parametrize("role", [
    "SUBADMIN", "DRIVER", "TECHNICIAN",
])
def test_unauthorized_role(role):
    with pytest.raises(DENIALS):
        renewed_claim(renewed_records(role))

def test_unverified_historical_authority():
    with pytest.raises(DENIALS):
        renewed_claim(
            renewed_records(),
            authority=lambda row: False,
        )

def test_wrong_vendor_owner():
    records = renewed_records("VENDOR")
    records["authorizations"][0][
        "authorized_by_user_id"
    ] = 999

    with pytest.raises(DENIALS):
        renewed_claim(records)

@pytest.mark.parametrize("expiry", [1, 10])
def test_personal_before_expiry(expiry):
    records = renewed_records()
    records["authorizations"][0]["expires_at"] = t(expiry)

    assert renewed_claim(records)["claimable_task"] is True

@pytest.mark.parametrize("expiry", [0, -1, -5])
def test_personal_at_or_after_expiry(expiry):
    records = renewed_records()
    records["authorizations"][0]["expires_at"] = t(expiry)

    with pytest.raises(DENIALS):
        renewed_claim(records)

@pytest.mark.parametrize("expiry", [10, 0, -1, -5])
def test_other_driver_personal_expiry_independent(expiry):
    records = renewed_records()
    records["authorizations"][0]["expires_at"] = t(expiry)

    result = renewed_claim(records, driver=21)

    assert result["claimable_task"] is True
    assert result["renewal_verified"] is True
    assert result["previously_cancelled"] is False
    assert result["personal_authorization_required"] is False
    assert result["personal_authorization_valid"] is False
    assert result["authorization_id"] is None

@pytest.mark.parametrize("driver", [20, 21])
def test_explicitly_expired_grant(driver):
    records = renewed_records()

    records["authorizations"][0].update(
        status="EXPIRED",
        expires_at=t(-1),
        closed_at=t(-1),
    )

    if driver == 20:
        with pytest.raises(DENIALS):
            renewed_claim(records, driver=driver)
    else:
        result = renewed_claim(records, driver=driver)
        assert result["claimable_task"] is True
        assert result["authorization_id"] is None

@pytest.mark.parametrize("status", [
    "REVOKED", "SUPERSEDED",
])
@pytest.mark.parametrize("driver", [20, 21])
def test_invalidated_renewal(status, driver):
    records = renewed_records()

    records["authorizations"][0].update(
        status=status,
        closed_at=t(-1),
    )

    with pytest.raises(DENIALS):
        renewed_claim(records, driver=driver)

@pytest.mark.parametrize("collection", [
    "assignments",
    "cancellations",
    "events",
    "workers",
    "authorizations",
])
def test_missing_history(collection):
    records = renewed_records()
    records[collection] = []

    with pytest.raises(DENIALS):
        renewed_claim(records)

@pytest.mark.parametrize("collection", [
    "assignments",
    "cancellations",
    "events",
    "authorizations",
])
def test_duplicate_history(collection):
    records = renewed_records()

    records[collection].append(
        deepcopy(records[collection][0])
    )

    with pytest.raises(DENIALS):
        renewed_claim(records)

def test_stale_generation_claim():
    with pytest.raises(DENIALS):
        renewed_claim(
            renewed_records(),
            offer_id=300,
            generation=0,
        )

def test_generation_gap():
    records = renewed_records()

    for collection in (
        "generations", "offers", "authorizations"
    ):
        for row in records[collection]:
            if row["offer_generation"] == 1:
                row["offer_generation"] = 2

    with pytest.raises(DENIALS):
        renewed_claim(records, generation=2)

def test_wrong_cancellation_reference():
    records = renewed_records()
    records["authorizations"][0]["cancellation_id"] = 999

    with pytest.raises(DENIALS):
        renewed_claim(records)

def test_wrong_cancellation_actor():
    records = renewed_records()
    records["events"][0]["actor_user_id"] = 999

    with pytest.raises(DENIALS):
        renewed_claim(records)

def test_history_order_independence():
    records = renewed_records()

    for collection in records.values():
        collection.reverse()

    assert renewed_claim(records)["claimable_task"] is True

def test_protected_candidate_integrity():
    verify_integrity()
