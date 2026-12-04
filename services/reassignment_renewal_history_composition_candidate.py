"""Initial renewal history composition; no provenance promotion."""
from copy import deepcopy
from services.driver_claim_event_authority_reader_v6_candidate import normalize_details

class RenewalHistoryDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise RenewalHistoryDenied("Initial renewal history rejected")

def compose_history(core,result,identity):
    require(type(core["expected_generation"]) is int)
    require(core["expected_generation"]==0)
    task=core["task_id"]
    records=result["records"]
    out={k:[] for k in ("assignments","cancellations","events",
        "workers","generations","offers","authorizations","authority_records")}
    groups={"CANCELLATION":"cancellations","TASK_EVENT":"events",
        "WORKER":"workers","OFFER_GENERATION":"generations","OFFER":"offers"}
    out["assignments"]=deepcopy(list(identity["assignments"]))
    require(all(r["task_id"]==task for r in out["assignments"]))
    for key,raw in records.items():
        kind,ident,qualifier=key
        require(kind not in ("AUTHORIZATION","AUTHORITY_EVIDENCE"))
        if kind not in groups: continue
        require(type(raw) is dict)
        row=deepcopy(raw)
        if kind=="OFFER_GENERATION":
            require(ident==task and qualifier==0)
            require(row["offer_generation"]==0)
        else:
            require(row["id"]==ident)
        if kind!="WORKER": require(row["task_id"]==task)
        if kind=="TASK_EVENT":
            row["event_details"]=normalize_details(row["event_details"])
        out[groups[kind]].append(row)
    require(len(out["generations"])==1)
    require(bool(out["cancellations"]) and bool(out["offers"]))
    for name,rows in out.items():
        if name!="generations": rows.sort(key=lambda r:r["id"])
    return out
