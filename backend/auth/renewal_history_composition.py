"""Development renewal history from transaction-owned records."""
from copy import deepcopy
from backend.auth.historical_claim_authority import bind_renewal_audits
from services.driver_claim_event_authority_reader_v6_candidate import normalize_details
from services.task_historical_locked_receipt_reader_candidate import validate_receipt_set
from services.task_historical_authority_candidate import verify_historical_authority

class RenewalHistoryDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise RenewalHistoryDenied("Renewal history rejected")

def compose_history(core,result,identity,now):
    current=core["expected_generation"]
    require(type(current) is int and 0<=current<2**64)
    task=core["task_id"]
    out={k:[] for k in ("assignments","cancellations","events",
        "workers","generations","offers","authorizations","authority_records")}
    groups={"CANCELLATION":"cancellations","TASK_EVENT":"events",
        "WORKER":"workers","OFFER_GENERATION":"generations",
        "OFFER":"offers","AUTHORIZATION":"authorizations"}
    receipts=[]
    out["assignments"]=deepcopy(list(identity["assignments"]))
    require(all(r["task_id"]==task for r in out["assignments"]))
    for (kind,ident,qualifier),raw in result["records"].items():
        if kind not in groups and kind!="AUTHORITY_EVIDENCE":
            continue
        require(type(raw) is dict)
        row=deepcopy(raw)
        if kind!="WORKER": require(row["task_id"]==task)
        if kind=="AUTHORITY_EVIDENCE":
            require(row["evidence_id"]==ident)
            receipts.append(row)
            continue
        if kind=="OFFER_GENERATION":
            require(ident==task and qualifier==row["offer_generation"])
        else:
            require(row["id"]==ident)
        if kind=="TASK_EVENT":
            row["event_details"]=normalize_details(row["event_details"])
        out[groups[kind]].append(row)
    out["generations"].sort(key=lambda r:r["offer_generation"])
    require(len(out["generations"])==current+1)
    require(all(r["offer_generation"]==i
        for i,r in enumerate(out["generations"])))
    require(len(out["authorizations"])==current)
    require(bool(out["cancellations"]) and bool(out["offers"]))
    for name,rows in out.items():
        if name not in ("generations","authority_records"):
            rows.sort(key=lambda r:r["id"])
    grants=out["authorizations"]
    require(sorted(r["offer_generation"] for r in grants)
        ==list(range(1,current+1)))
    normalized=validate_receipt_set(task,grants,receipts,now)
    bound=bind_renewal_audits(grants,normalized,out["events"])
    evidence=[dict(r,source_verified=True,authorization_committed=True)
        for r in bound]
    for grant in grants:
        require(verify_historical_authority(grant,evidence,now) is True)
    out["authority_records"]=evidence
    return out
