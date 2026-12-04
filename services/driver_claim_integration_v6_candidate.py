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
    return authorize_claim(dict(request), identity, resource, history, r['grants'], r['concurrency'])
