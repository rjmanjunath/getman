"""Renewal explicit lock declaration, offline candidate.

Discovery identities are untrusted.
All writers must share parent serialization gates.
Replay and implicit database locks require separate verification.
"""
from services.transaction_lock_order_v4_candidate import (
    number,ascii_id,lock_key,validate_lock_plan
)

class RenewalLockPlanDenied(ValueError): pass

def require(condition):
    if condition is not True:
        raise RenewalLockPlanDenied("Invalid renewal lock plan")

def ids(values,zero=False):
    require(type(values) in (tuple,list))
    result=tuple(sorted(number(v,zero=zero) for v in values))
    require(len(result)==len(set(result)))
    return result

def build_renewal_lock_plan(core,history,session_id):
    require(type(core) is dict and type(history) is dict)
    fields=("actor_user_id","task_id","device_reference_id",
        "vendor_id","auction_id","bid_id","award_id",
        "driver_worker_id","driver_user_id","membership_id")
    require(set(core)==set(fields)|{"expected_generation","request_id"})
    for field in fields: number(core[field])
    ascii_id(session_id); ascii_id(core["request_id"])
    current=number(core["expected_generation"],zero=True)
    require(current<2**64-1)
    groups=dict(user_ids="USER",worker_ids="WORKER",
        membership_ids="MEMBERSHIP",assignment_ids="ASSIGNMENT",
        event_ids="TASK_EVENT",cancellation_ids="CANCELLATION",
        authorization_ids="AUTHORIZATION",
        authority_evidence_ids="AUTHORITY_EVIDENCE",offer_ids="OFFER")
    require(set(history)==set(groups)|{"generations"})
    values={k:ids(history[k]) for k in groups}
    generations=ids(history["generations"],zero=True)
    require(bool(generations) and generations[-1]==current)
    require(all(i==v for i,v in enumerate(generations)))
    actor=core["actor_user_id"]; task=core["task_id"]
    require(actor in values["user_ids"])
    require(core["driver_user_id"] in values["user_ids"])
    require(core["driver_worker_id"] in values["worker_ids"])
    require(core["membership_id"] in values["membership_ids"])
    require(bool(values["cancellation_ids"]))
    require(len(values["authorization_ids"])==
            len(values["authority_evidence_ids"]))
    plan=[("AUTH_REVISION",actor,None),("SESSION",session_id,None),
        ("DEVICE_SLOT",core["device_reference_id"],"GAS_FILLING"),
        ("VENDOR",core["vendor_id"],None),
        ("AUCTION",core["auction_id"],None),
        ("BID",core["bid_id"],None),("AWARD",core["award_id"],None),
        ("TASK",task,None)]
    for field,resource in groups.items():
        plan.extend((resource,v,None) for v in values[field])
    plan.extend(("OFFER_GENERATION",task,g) for g in generations)
    plan=tuple(sorted(plan,key=lambda row:lock_key(*row)))
    validate_lock_plan(plan)
    return plan
