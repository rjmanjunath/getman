"""Combine renewal discovery hints into a global lock plan."""
from services.transaction_lock_order_v4_candidate import number
from services.reassignment_renewal_lock_plan_candidate import build_renewal_lock_plan

class CombinedPlanDenied(ValueError): pass

def require(condition):
    if condition is not True:
        raise CombinedPlanDenied("Inconsistent renewal discovery")

def combine(core,roster,historical,session_id):
    require(all(type(x) is dict for x in (core,roster,historical)))
    for field in ("vendor_id","driver_worker_id","driver_user_id","membership_id"):
        require(number(core[field])==number(roster[field]))
    h=historical["history"]
    require(number(h["task_id"])==number(core["task_id"]))
    require(number(h["driver_worker_id"])==number(core["driver_worker_id"]))
    workers={}; accounts={}; memberships=set()

    def bind(wid,uid):
        wid=number(wid); uid=number(uid)
        require(workers.setdefault(wid,uid)==uid)
        require(accounts.setdefault(uid,wid)==wid)

    for row in roster["rows"]:
        require(number(row["vendor_id"])==core["vendor_id"])
        require(row["worker_type"]=="DRIVER")
        mid=number(row["membership_id"])
        require(mid not in memberships)
        memberships.add(mid)
        bind(row["worker_id"],row["user_id"])
    require(tuple(sorted(memberships))==roster["membership_ids"])
    require(tuple(sorted(workers))==roster["worker_ids"])
    require(tuple(sorted(accounts))==roster["user_ids"])
    targets=[r for r in roster["rows"] if
        r["worker_id"]==core["driver_worker_id"] and
        r["membership_status"]=="ACTIVE"]
    require(len(targets)==1)
    require(targets[0]["membership_id"]==core["membership_id"])
    require(targets[0]["user_id"]==core["driver_user_id"])

    seen=set(); users=set()
    for row in historical["workers"]:
        require(row["worker_type"]=="DRIVER")
        wid=number(row["id"]); uid=number(row["user_id"])
        require(wid not in seen and uid not in users)
        seen.add(wid); users.add(uid)
        bind(wid,uid)
    require(tuple(sorted(seen))==historical["worker_ids"])
    require(tuple(sorted(users))==historical["user_ids"])
    require(tuple(sorted(h["worker_ids"]))==historical["worker_ids"])
    require(core["driver_worker_id"] in seen)
    fields=("assignment_ids","event_ids","cancellation_ids",
        "authorization_ids","authority_evidence_ids","offer_ids","generations")
    merged={k:tuple(h[k]) for k in fields}
    merged.update(user_ids=tuple(sorted(set(accounts)|{number(core["actor_user_id"])})),
        worker_ids=tuple(sorted(workers)),
        membership_ids=tuple(sorted(memberships)))
    plan=build_renewal_lock_plan(core,merged,session_id)
    return dict(plan=plan,history=merged,
        active_driver_assignment_ids=tuple(h["active_driver_assignment_ids"]))
