"""Compose renewal roster from locked records."""
from copy import deepcopy
from services.reassignment_renewal_locked_accounts_candidate import compose_account
from services.transaction_lock_order_v4_candidate import number

class LockedRosterDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise LockedRosterDenied("Locked roster inconsistent")

def compose_roster(cursor,roster,records):
    vendor=number(roster["vendor_id"])
    result=[]; seen=set(); mids=set()
    for hint in roster["rows"]:
        wid=number(hint["worker_id"])
        uid=number(hint["user_id"])
        mid=number(hint["membership_id"])
        require(mid not in mids)
        mids.add(mid)
        w=deepcopy(records[("WORKER",wid,None)])
        m=deepcopy(records[("MEMBERSHIP",mid,None)])
        a=records[("USER",uid,None)]
        require(number(w["id"])==wid and number(w["user_id"])==uid)
        require(w["worker_type"]==hint["worker_type"]=="DRIVER")
        require(number(m["id"])==mid and number(m["worker_id"])==wid)
        require(number(m["vendor_id"])==vendor==number(hint["vendor_id"]))
        require(m["membership_status"]==hint["membership_status"])
        require(m["membership_status"] in ("ACTIVE","PENDING","INACTIVE","REMOVED"))
        require(number(a["id"])==uid)
        require(w["approval_status"] in ("APPROVED","PENDING","REJECTED","SUSPENDED"))
        require(w["availability_status"] in ("AVAILABLE","OFFLINE","BUSY"))
        if m["membership_status"]!="ACTIVE": continue
        require(wid not in seen)
        seen.add(wid)
        m["status"]=m.pop("membership_status")
        result.append(dict(worker=w,account=compose_account(cursor,a),membership=m))
    require(tuple(sorted(mids))==roster["membership_ids"])
    require(roster["driver_worker_id"] in seen)
    return tuple(sorted(result,key=lambda r:r["worker"]["id"]))
