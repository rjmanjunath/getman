"""Renewal discovery hints; not authorization or lock evidence."""
from services.transaction_lock_order_v4_candidate import number
from services.reassignment_request_candidate import validate_request
from services.reassignment_renewal_roster_locator_candidate import RenewalRosterLocator
from services.reassignment_renewal_history_locator_candidate import RenewalHistoryLocator

class RenewalDiscoveryDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise RenewalDiscoveryDenied("Renewal discovery rejected")

def one(cursor,sql,key):
    cursor.execute(sql,(number(key),))
    rows=cursor.fetchall()
    require(type(rows) in (list,tuple) and len(rows)==1)
    row=rows[0]
    require(type(row) is dict and number(row["id"])==key)
    return row

def discover_core(cursor,actor,request):
    task=one(cursor,"SELECT id, auction_id, award_id, vendor_id, task_type FROM tasks WHERE id=%s",request["task_id"])
    require(task["task_type"]=="GAS_FILLING")
    auction=one(cursor,"SELECT id, device_reference_id, auction_type FROM auctions WHERE id=%s",task["auction_id"])
    require(auction["auction_type"]=="GAS_FILLING")
    award=one(cursor,"SELECT id, auction_id, winning_bid_id, winning_vendor_id FROM auction_awards WHERE id=%s",task["award_id"])
    require(number(award["auction_id"])==task["auction_id"])
    require(number(award["winning_vendor_id"])==number(task["vendor_id"]))
    return dict(actor_user_id=number(actor),task_id=task["id"],
        auction_id=auction["id"],award_id=award["id"],
        bid_id=number(award["winning_bid_id"]),vendor_id=task["vendor_id"],
        device_reference_id=number(auction["device_reference_id"]),
        driver_worker_id=request["driver_worker_id"],
        expected_generation=request["expected_generation"],
        request_id=request["request_id"])

def discover(context,principal,payload):
    request=validate_request(payload)
    require(principal["role"] in ("ADMIN","VENDOR"))
    context.require_active()
    cursor=context.cursor
    core=discover_core(cursor,principal["user_id"],request)
    roster=RenewalRosterLocator(cursor).discover(core["vendor_id"],core["driver_worker_id"])
    core.update(driver_user_id=roster["driver_user_id"],membership_id=roster["membership_id"])
    history=RenewalHistoryLocator(cursor).discover(core["task_id"],core["driver_worker_id"])
    context.require_active()
    return core,roster,history
