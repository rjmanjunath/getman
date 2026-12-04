"""Renewal discovery consistency checks, offline candidate.

Caller must hold the required serialization gates.
This module does not establish actual lock ownership.
"""
from copy import deepcopy
from services.transaction_lock_order_v4_candidate import number
from services.reassignment_renewal_combined_plan_candidate import combine

class RenewalDiscoveryChanged(RuntimeError): pass

def require(condition):
    if condition is not True:
        raise RenewalDiscoveryChanged("Renewal discovery changed or invalid")

def canonical_ids(values,zero=False):
    require(type(values) in (tuple,list))
    result=tuple(sorted(number(v,zero=zero) for v in values))
    require(len(result)==len(set(result)))
    return result

def snapshot(core,roster,historical,session_id):
    core,roster,historical=deepcopy((core,roster,historical))
    combined=combine(core,roster,historical,session_id)
    history=combined["history"]
    normalized={k:canonical_ids(v,zero=(k=="generations"))
                for k,v in history.items()}
    roster_rows=tuple(sorted(roster["rows"],
                            key=lambda r:r["membership_id"]))
    worker_rows=tuple(sorted(historical["workers"],
                             key=lambda r:r["id"]))
    active=canonical_ids(combined["active_driver_assignment_ids"])
    require(len(active)<=1)
    return dict(core=core,session_id=session_id,
        plan=combined["plan"],history=normalized,
        roster_rows=roster_rows,worker_rows=worker_rows,
        active_driver_assignment_ids=active)

def revalidate(original,current_core,current_roster,
               current_historical,session_id):
    require(type(original) is dict)
    current=snapshot(current_core,current_roster,
                     current_historical,session_id)
    require(set(original)==set(current))
    require(original==current)
    return current
