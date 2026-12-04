"""Offline composition. Trusted repository records and grants required.
No database access, lock acquisition or writes. Completeness is external.
"""
from copy import deepcopy
from datetime import datetime, timezone
from services.driver_claim_request_v6_candidate import validate_claim_request
from services.driver_claim_identity_v6_candidate import bind_driver_identity
from services.driver_claim_authorization_v6_candidate import authorize_claim
from services.task_resource_identity_candidate import verify_resource
from services.task_claim_evidence_v4_candidate import evaluate_claim_evidence
from services.task_historical_authority_candidate import build_historical_authority_verifier
from services.task_reassignment_evidence_v3_candidate import verify_reassignment
from services.task_assignment_evidence_candidate import verify_assignments
from services.task_offer_evidence_candidate import verify_offer
from services.task_cancellation_evidence_candidate import verify_cancellations
from services.transaction_authorization_candidate import authorize_locked
from services.task_worker_identity_candidate import verify_actor_worker, verify_worker

def evaluate(payload, records, now):
    if type(now) is not datetime or now.tzinfo is not None or type(records) is not dict:
        raise ValueError('Invalid snapshot')
    request = validate_claim_request(payload)
    r = deepcopy(records)
    task = r['task']
    resource = verify_resource(request['task_id'], task, r['auction'], r['award'], r['bid'], r['vendor'], r['slot'])
    resource.update(task_id=task['id'], vendor_id=task['vendor_id'], task_type=task['task_type'], task_status=task['status'])
    epoch = int(now.replace(tzinfo=timezone.utc).timestamp())
    identity = bind_driver_identity(r['principal'], r['account'], r['session'], r['revision'], r['worker'], r['membership'], task['vendor_id'], epoch, authorize_locked, verify_actor_worker, verify_worker)
    history = evaluate_claim_evidence(task['id'], task['vendor_id'], identity['driver_worker_id'], request['offer_id'], request['offer_generation'], task['task_type'], task['status'], r['assignments'], r['cancellations'], r['events'], r['workers'], r['generations'], r['offers'], r['authorizations'], now, verify_assignments, verify_cancellations, verify_offer, verify_reassignment, build_historical_authority_verifier(r['authority_records'], now))
    return _authorize_operational(dict(request), identity, resource, history, r['concurrency'])



from types import MappingProxyType
from services.driver_claim_operational_evidence_v6_candidate import (
    compose_evidence,
)

class OperationalClaimDenied(RuntimeError):
    pass

def _require_operational(condition):
    if condition is not True:
        raise OperationalClaimDenied(
            "Operational claim authorization denied"
        )

def _authorize_operational(
    payload,
    identity,
    resource,
    history,
    concurrency,
):
    composed = compose_evidence(
        payload,
        identity,
        resource,
        history,
        concurrency,
    )

    personal = history.get(
        "personal_authorization_required"
    )

    previous = history.get("previously_cancelled")
    valid = history.get("personal_authorization_valid")
    renewed = history.get("renewal_verified")
    authorization_id = history.get("authorization_id")
    generation = composed["offer_generation"]

    for flag in (personal, previous, valid, renewed):
        _require_operational(type(flag) is bool)

    _require_operational(personal == previous)
    _require_operational(valid == personal)
    _require_operational(renewed == (generation > 0))

    if personal:
        _require_operational(generation > 0)
        _require_operational(
            type(authorization_id) is int
            and 0 < authorization_id < 2**64
        )
    else:
        _require_operational(authorization_id is None)

    return MappingProxyType({
        "operation": "GAS_TASK_CLAIM",
        "claim_authorized": True,
        "actor_user_id": composed["actor_user_id"],
        "driver_worker_id": composed["driver_worker_id"],
        "vendor_id": composed["vendor_id"],
        "task_id": composed["task_id"],
        "offer_id": composed["offer_id"],
        "offer_generation": generation,
        "request_id": composed["request_id"],
        "authorization_id": authorization_id,
        "personal_authorization_required": personal,
    })

