"""Offline locked business record composition.

No database access, writes or historical provenance promotion.
Input must originate from the trusted lock coordinator.
"""
from copy import deepcopy
from types import MappingProxyType
from services.driver_claim_request_v6_candidate import validate_claim_request
from services.task_historical_receipt_contract_candidate import validate_receipt_set

class LockedRecordsDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise LockedRecordsDenied("Locked record composition rejected")

def compose_records(payload,locked,now):
    request=validate_claim_request(payload)
    require(type(locked) in (dict,MappingProxyType))
    require(locked.get("receipt_absent") is True)
    plan=locked["plan"]
    rows=locked["records"]
    require(type(plan) is tuple)
    require(tuple(rows)==plan)
    require(len(set(plan))==len(plan))

    def collect(resource):
        result=[]
        for key in plan:
            if key[0]==resource:
                row=rows[key]
                require(type(row) is dict and bool(row))
                result.append(deepcopy(row))
        return result

    def one(resource):
        result=collect(resource)
        require(len(result)==1)
        return result[0]

    task=one("TASK")
    require(task["id"]==request["task_id"])
    require(task["task_type"]=="GAS_FILLING")

    assignments=collect("ASSIGNMENT")
    require(all(r["task_id"]==task["id"] for r in assignments))
    grants=collect("AUTHORIZATION")
    receipts=validate_receipt_set(
        task["id"],grants,collect("AUTHORITY_EVIDENCE"),now
    )

    membership=one("MEMBERSHIP")
    require("status" not in membership)
    membership["status"]=membership.pop("membership_status")

    offers=collect("OFFER")
    selected=[r for r in offers if r["id"]==request["offer_id"]]
    require(len(selected)==1)
    require(selected[0]["offer_generation"]==request["offer_generation"])
    require(selected[0]["task_id"]==task["id"])

    return dict(
        task=task,
        auction=one("AUCTION"),
        award=one("AWARD"),
        bid=one("BID"),
        vendor=one("VENDOR"),
        slot=one("DEVICE_SLOT"),
        membership=membership,
        workers=collect("WORKER"),
        assignments=assignments,
        events=collect("TASK_EVENT"),
        cancellations=collect("CANCELLATION"),
        generations=collect("OFFER_GENERATION"),
        offers=offers,
        authorizations=grants,
        normalized_receipts=receipts,
        raw_revision=one("AUTH_REVISION"),
        raw_account=one("USER"),
        raw_session=one("SESSION"),
    )
