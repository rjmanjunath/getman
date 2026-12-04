"""Offline renewal identity record composition."""
from copy import deepcopy
from services.reassignment_identity_resource_candidate import RECORD_FIELDS

class RenewalRecordDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise RenewalRecordDenied("Renewal record composition rejected")

def compose_identity(principal,core,result):
    records=result["records"]
    actor=result["identity"]
    task=core["task_id"]
    driver=core["driver_worker_id"]
    require(principal["user_id"]==core["actor_user_id"])
    require(actor["account"]["id"]==principal["user_id"])
    def row(kind,key,qualifier=None):
        value=records[(kind,key,qualifier)]
        require(type(value) is dict)
        return deepcopy(value)
    matches=[r for r in result["roster"] if r["worker"]["id"]==driver]
    require(len(matches)==1)
    selected=deepcopy(matches[0])
    require(selected["account"]["id"]==core["driver_user_id"])
    require(selected["membership"]["id"]==core["membership_id"])
    assignments=[]
    for key,value in records.items():
        if key[0]!="ASSIGNMENT": continue
        require(value["id"]==key[1])
        if value["task_id"]==task:
            assignments.append(deepcopy(value))
        else:
            require(value["worker_id"]==driver and value["status"]=="ACTIVE")
    out=dict(principal=deepcopy(principal),account=deepcopy(actor["account"]),
        session=deepcopy(actor["session"]),revision=actor["revision"],
        task=row("TASK",task),auction=row("AUCTION",core["auction_id"]),
        award=row("AWARD",core["award_id"]),bid=row("BID",core["bid_id"]),
        vendor=row("VENDOR",core["vendor_id"]),
        slot=row("DEVICE_SLOT",core["device_reference_id"],"GAS_FILLING"),
        target_worker=selected["worker"],target_account=selected["account"],
        target_membership=selected["membership"],
        assignments=tuple(sorted(assignments,key=lambda x:x["id"])))
    require(set(out)==set(RECORD_FIELDS))
    return out
