"""Offline transaction writer using a trusted repository.

Caller owns transaction, locks, rollback and commit.
Repository methods must never commit independently.
"""
from datetime import datetime
from types import MappingProxyType
from services.driver_claim_write_plan_v6_v2_candidate import build_write_plan
from services.driver_claim_grant_transition_v6_candidate import resolve_grant

class ClaimWriteFailed(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise ClaimWriteFailed("Claim write invariant failed")

def affected(actual, expected=1):
    require(type(actual) is int and actual == expected)

def execute_writes(repo, decision, replay, grant, competing_ids, now):
    require(type(now) is datetime and now.tzinfo is None)

    plan = build_write_plan(decision, replay)
    d = plan["decision"]

    require(type(competing_ids) in (list, tuple))
    ids = tuple(competing_ids)

    for offer_id in ids:
        require(type(offer_id) is int and 0 < offer_id < 2**64)
        require(offer_id != d["offer_id"])

    require(len(ids) == len(set(ids)))

    transition, grant_id = resolve_grant(d, grant, now)

    assignment_id = repo.insert_assignment(d, now)
    require(type(assignment_id) is int)
    require(0 < assignment_id < 2**64)

    affected(repo.accept_offer(d, now))

    affected(
        repo.revoke_competing_offers(d, ids, now),
        len(ids),
    )

    if transition not in ("NONE", "PRESERVE"):
        affected(repo.transition_grant(
            d, grant_id, transition, assignment_id, now))

    affected(repo.close_generation(d, now))
    affected(repo.mark_driver_busy(d, now))
    affected(repo.mark_task_assigned(d, now))
    affected(repo.insert_task_event(d, assignment_id, now))

    affected(repo.insert_receipt(
        d, assignment_id, plan["fingerprint"], now))

    return MappingProxyType(dict(
        task_id=d["task_id"],
        assignment_id=assignment_id,
        driver_worker_id=d["driver_worker_id"],
        offer_generation=d["offer_generation"],
    ))
