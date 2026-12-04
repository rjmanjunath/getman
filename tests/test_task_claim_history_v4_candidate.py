
from copy import deepcopy
import pytest

from test_task_claim_evidence_v4_candidate import (
    NOW, t, evaluate, DENIALS,
    ASSIGNMENT, OFFER, CANCELLATION,
    verify_integrity,
)

from test_task_claim_reassignment_v4_candidate import (
    renewed_records,
    historical_authority,
)

def multi_generation_records():
    records = renewed_records()

    records["generations"][1].update(
        status="CLOSED",
        closed_at=t(-15),
    )

    records["offers"][1].update(
        status="ACCEPTED",
        accepted_at=t(-15),
    )

    records["offers"][2]["status"] = "REVOKED"

    records["authorizations"][0].update(
        status="CONSUMED",
        closed_at=t(-15),
        consumed_assignment_id=201,
    )

    reason = "Second voluntary cancellation"

    records["assignments"].append(dict(
        id=201, task_id=10, worker_id=20,
        assignment_method="DRIVER_ACCEPTANCE",
        status="REVOKED",
        assigned_at=t(-15),
        ended_at=t(-10),
        end_reason=reason,
    ))

    records["cancellations"].append(dict(
        id=101, task_id=10, vendor_id=40,
        driver_worker_id=20,
        assignment_id=201,
        cancellation_event_id=401,
        cancelled_by_user_id=120,
        reason=reason,
        cancelled_at=t(-10),
    ))

    records["events"].append(dict(
        id=401, task_id=10,
        actor_user_id=120,
        event_type="DRIVER_ASSIGNMENT_CANCELLED",
        previous_status="ASSIGNED",
        new_status="AWAITING_ASSIGNMENT",
        event_details=dict(
            assignment_id=201,
            driver_worker_id=20,
        ),
        created_at=t(-10),
    ))

    records["generations"].append(dict(
        task_id=10,
        offer_generation=2,
        status="OPEN",
        created_at=t(-5),
        closed_at=None,
    ))

    for oid, driver in ((303, 20), (304, 21)):
        records["offers"].append(dict(
            id=oid, task_id=10,
            driver_worker_id=driver,
            offer_generation=2,
            status="PENDING",
            offered_at=t(-5),
            accepted_at=None,
            expires_at=t(30),
        ))

    records["authorizations"].append(dict(
        id=501, task_id=10, vendor_id=40,
        driver_worker_id=20,
        cancellation_id=101,
        authorized_by_user_id=61,
        authorized_by_role="VENDOR",
        offer_generation=2,
        request_id="renewal-002",
        request_fingerprint="b"*64,
        reason="Second voluntary reassignment",
        status="ACTIVE",
        authorized_at=t(-5),
        expires_at=t(10),
        closed_at=None,
        consumed_assignment_id=None,
    ))

    return records

def claim(records, driver=20, **changes):
    arguments = dict(
        driver=driver,
        offer_id=303 if driver == 20 else 304,
        generation=2,
        authority=historical_authority,
    )
    arguments.update(changes)
    return evaluate(records, **arguments)

@pytest.mark.parametrize("driver", [20, 21])
def test_multiple_generation_claim(driver):
    records = multi_generation_records()
    result = claim(records, driver=driver)

    assert result["task_id"] == 10
    assert result["offer_generation"] == 2
    assert result["claimable_task"] is True
    assert result["cross_history_verified"] is True
    assert result["authorization_id"] == (
        501 if driver == 20 else None
    )

def test_latest_cancellation_required():
    records = multi_generation_records()
    records["authorizations"][1]["cancellation_id"] = 100

    with pytest.raises(DENIALS):
        claim(records)

def test_historical_grant_missing():
    records = multi_generation_records()
    records["authorizations"].pop(0)

    with pytest.raises(DENIALS):
        claim(records)

@pytest.mark.parametrize("index", [0, 1])
def test_historical_assignment_missing(index):
    records = multi_generation_records()
    records["assignments"].pop(index)

    with pytest.raises(DENIALS):
        claim(records)

def test_consumed_assignment_reuse():
    records = multi_generation_records()
    records["authorizations"][0][
        "consumed_assignment_id"
    ] = 200

    with pytest.raises(DENIALS):
        claim(records)

@pytest.mark.parametrize("expiry", [-15, -16])
def test_historical_personal_expiry(expiry):
    records = multi_generation_records()
    records["authorizations"][0]["expires_at"] = t(expiry)

    with pytest.raises(DENIALS):
        claim(records)

def test_historical_wrong_authority():
    records = multi_generation_records()
    records["authorizations"][0][
        "authorized_by_user_id"
    ] = 999

    with pytest.raises(DENIALS):
        claim(records)

def test_historical_offer_timestamp_mismatch():
    records = multi_generation_records()
    records["offers"][1]["accepted_at"] = t(-16)

    with pytest.raises(DENIALS):
        claim(records)

def test_multiple_generation_order_independence():
    records = multi_generation_records()

    for collection in records.values():
        collection.reverse()

    assert claim(records)["claimable_task"] is True

def competing_driver_history():
    records = multi_generation_records()

    records["assignments"][1]["worker_id"] = 21

    records["cancellations"][1].update(
        driver_worker_id=21,
        cancelled_by_user_id=121,
    )

    records["events"][1]["actor_user_id"] = 121
    records["events"][1]["event_details"][
        "driver_worker_id"
    ] = 21

    records["offers"][1].update(
        status="REVOKED",
        accepted_at=None,
    )

    records["offers"][2].update(
        status="ACCEPTED",
        accepted_at=t(-15),
    )

    records["authorizations"][0].update(
        status="SUPERSEDED",
        consumed_assignment_id=None,
        closed_at=t(-15),
    )

    records["authorizations"][1].update(
        driver_worker_id=21,
        cancellation_id=101,
    )

    return records

def test_valid_historical_competing_driver():
    records = competing_driver_history()
    result = claim(records, driver=21)

    assert result["claimable_task"] is True
    assert result["authorization_id"] == 501

@pytest.mark.parametrize("closure", [-16, -14])
def test_invalid_historical_supersession(closure):
    records = competing_driver_history()
    records["authorizations"][0]["closed_at"] = t(closure)

    with pytest.raises(DENIALS):
        claim(records, driver=21)

@pytest.mark.parametrize("closure", [-17, -15])
def test_valid_historical_expiry(closure):
    records = competing_driver_history()

    records["authorizations"][0].update(
        status="EXPIRED",
        expires_at=t(-17),
        closed_at=t(closure),
    )

    assert claim(
        records, driver=21
    )["claimable_task"] is True

@pytest.mark.parametrize("closure", [-18, -14])
def test_invalid_historical_expiry(closure):
    records = competing_driver_history()

    records["authorizations"][0].update(
        status="EXPIRED",
        expires_at=t(-17),
        closed_at=t(closure),
    )

    with pytest.raises(DENIALS):
        claim(records, driver=21)

def test_other_previously_cancelled_driver_denied():
    records = competing_driver_history()

    with pytest.raises(DENIALS):
        claim(records, driver=20)

def test_assignment_callback_mutation():
    records = multi_generation_records()

    def mutating(*args):
        result = ASSIGNMENT["verify_assignments"](*args)
        args[3][0]["unexpected_field"] = True
        return result

    with pytest.raises(DENIALS):
        claim(records, verify_assignments=mutating)

def test_offer_callback_mutation():
    records = multi_generation_records()

    def mutating(*args):
        result = OFFER["verify_offer"](*args)
        args[7][0]["unexpected_field"] = True
        return result

    with pytest.raises(DENIALS):
        claim(records, verify_offer=mutating)

def test_cancellation_callback_mutation():
    records = multi_generation_records()

    def mutating(*args):
        result = CANCELLATION["verify_cancellations"](*args)
        args[3][0]["unexpected_field"] = True
        return result

    with pytest.raises(DENIALS):
        claim(records, verify_cancellations=mutating)

def test_protected_candidate_integrity():
    verify_integrity()
