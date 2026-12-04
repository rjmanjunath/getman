"""Development-only historical renewal audit binding.

Caller must supply complete transaction-owned locked records.
Audit consistency alone does not authenticate the database writer.
"""
from services.driver_claim_event_authority_reader_v6_candidate import normalize_details

class HistoricalProvenanceDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise HistoricalProvenanceDenied("Historical renewal evidence rejected")

def bind_renewal_audits(grants,receipts,events):
    require(type(grants) in (list,tuple))
    require(type(receipts) in (list,tuple))
    require(type(events) in (list,tuple))
    require(len(grants)==len(receipts))
    result=[]
    seen=set()
    for grant in grants:
        aid=grant["id"]
        require(aid not in seen)
        seen.add(aid)
        matches=[r for r in receipts if r["authorization_id"]==aid]
        require(len(matches)==1)
        receipt=matches[0]
        require("source_verified" not in receipt)
        require("authorization_committed" not in receipt)
        audits=[]
        for event in events:
            if event["event_type"]!="DRIVER_REASSIGNMENT_AUTHORIZED":
                continue
            details=normalize_details(event["event_details"])
            require(type(details) is dict)
            if details.get("authorization_id")==aid:
                audits.append((event,details))
        require(len(audits)==1)
        event,details=audits[0]
        require(event["task_id"]==grant["task_id"])
        require(event["actor_user_id"]==grant["authorized_by_user_id"])
        require(event["created_at"]==grant["authorized_at"])
        require(event["previous_status"] in ("AWAITING_ASSIGNMENT","OFFERED"))
        require(event["new_status"]=="OFFERED")
        expected=dict(authorization_id=aid,
            cancellation_id=grant["cancellation_id"],
            driver_worker_id=grant["driver_worker_id"],
            vendor_id=grant["vendor_id"],
            actor_role=grant["authorized_by_role"],
            previous_generation=grant["offer_generation"]-1,
            offer_generation=grant["offer_generation"],
            request_id=grant["request_id"],
            automatic_assignment=False)
        require(details==expected)
        require(details["automatic_assignment"] is False)
        result.append(dict(receipt))
    return tuple(result)
