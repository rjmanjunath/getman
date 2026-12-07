
from pathlib import Path
from hashlib import sha256
from datetime import datetime, timedelta
from copy import deepcopy

import pytest

BASE = Path(__file__).resolve().parents[1] / "services"

FILES = {
    "task_claim_evidence_v4_candidate.py":
    "6a5c753618f27ce8cb11bdd4df770e1c00a423b091c44080ebd2321192a71f91",
    "task_assignment_evidence_candidate.py":
    "6fec2365fac27bd78b74e73889d17189ae78a950c5dff77b4642260b41de06c5",
    "task_offer_evidence_candidate.py":
    "546dd7b869f5ff3a087ab7591f1eee4b691ba7452bee1bd269b1e085fa073684",
    "task_cancellation_evidence_candidate.py":
    "6994f805f717965e8b7a2a7596c8f70c71325820365b4469ca80b49c8fb32bb0",
    "task_reassignment_evidence_v3_candidate.py":
    "e44d243e5d63186a50aee4da43ae3e20bce09f3537ad4ab848850829ca490630",
}

def verify_integrity():
    for name, expected in FILES.items():
        actual = sha256((BASE / name).read_bytes()).hexdigest()
        assert actual == expected, name

verify_integrity()

MODULES = []

for name in FILES:
    path = BASE / name
    ns = {}
    exec(compile(path.read_bytes(), str(path), "exec"), ns)
    MODULES.append(ns)

CLAIM, ASSIGNMENT, OFFER, CANCELLATION, RENEWAL = MODULES

DENIALS = tuple(
    value
    for module in MODULES
    for name, value in module.items()
    if name.endswith("Denied")
    and isinstance(value, type)
    and issubclass(value, Exception)
)

NOW = datetime(2026, 11, 25, 6, 0)

def t(minutes):
    return NOW + timedelta(minutes=minutes)

def initial_records():
    return dict(
        assignments=[],
        cancellations=[],
        events=[],
        workers=[
            dict(id=20, user_id=120, worker_type="DRIVER"),
            dict(id=21, user_id=121, worker_type="DRIVER"),
        ],
        generations=[dict(
            task_id=10,
            offer_generation=0,
            status="OPEN",
            created_at=t(-10),
            closed_at=None,
        )],
        offers=[dict(
            id=300,
            task_id=10,
            driver_worker_id=20,
            offer_generation=0,
            status="PENDING",
            offered_at=t(-10),
            accepted_at=None,
            expires_at=t(30),
        )],
        authorizations=[],
    )

def evaluate(records, driver=20, offer_id=300,
             generation=0, authority=None, **changes):
    original = deepcopy(records)

    if authority is None:
        def authority(row):
            raise AssertionError("Unexpected historical authority")

    arguments = dict(
        task_id=10,
        vendor_id=40,
        driver_id=driver,
        offer_id=offer_id,
        generation=generation,
        task_type="GAS_FILLING",
        task_status="OFFERED",
        now=NOW,
        verify_assignments=ASSIGNMENT["verify_assignments"],
        verify_cancellations=CANCELLATION["verify_cancellations"],
        verify_offer=OFFER["verify_offer"],
        verify_reassignment=RENEWAL["verify_reassignment"],
        verify_historical_authority=authority,
    )

    arguments.update(records)
    arguments.update(changes)

    try:
        return CLAIM["evaluate_claim_evidence"](**arguments)
    finally:
        assert records == original

def test_initial_claim():
    result = evaluate(initial_records())

    assert result["task_id"] == 10
    assert result["driver_id"] == 20
    assert result["offer_generation"] == 0
    assert result["claimable_task"] is True
    assert result["unassigned_task"] is True
    assert result["active_assignment"] is False
    assert result["history_verified"] is True
    assert result["cross_history_verified"] is True
    assert result["renewal_verified"] is False
    assert result["personal_authorization_required"] is False
    assert result["authorization_id"] is None

@pytest.mark.parametrize("changes", [
    {"task_id": 0},
    {"task_id": True},
    {"vendor_id": 0},
    {"driver_id": 0},
    {"offer_id": 999},
    {"generation": 1},
    {"generation": -1},
    {"generation": True},
    {"task_type": "SERVICE"},
    {"task_status": "ASSIGNED"},
    {"task_status": "AWAITING_ASSIGNMENT"},
    {"task_status": "COMPLETED"},
    {"task_status": "CANCELLED"},
])
def test_invalid_claim_request(changes):
    with pytest.raises(DENIALS):
        evaluate(initial_records(), **changes)

@pytest.mark.parametrize("changes", [
    {"status": "REVOKED"},
    {"status": "EXPIRED"},
    {"driver_worker_id": 21},
    {"offer_generation": 1},
    {"expires_at": NOW},
    {"expires_at": t(-1)},
    {"task_id": 11},
    {"accepted_at": NOW},
])
def test_invalid_offer(changes):
    records = initial_records()
    records["offers"][0].update(changes)

    with pytest.raises(DENIALS):
        evaluate(records)

def test_duplicate_offer():
    records = initial_records()
    records["offers"].append(deepcopy(records["offers"][0]))

    with pytest.raises(DENIALS):
        evaluate(records)

def test_missing_offer():
    records = initial_records()
    records["offers"] = []

    with pytest.raises(DENIALS):
        evaluate(records)

def test_missing_generation():
    records = initial_records()
    records["generations"] = []

    with pytest.raises(DENIALS):
        evaluate(records)

def test_duplicate_generation():
    records = initial_records()
    records["generations"].append(
        deepcopy(records["generations"][0])
    )

    with pytest.raises(DENIALS):
        evaluate(records)

def test_protected_integrity():
    verify_integrity()
