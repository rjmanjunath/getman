"""Complete claim SQL acquisition candidate.

Requires transaction-owned cursor and V4 lock orchestration.
Returns raw locked records, not authorization decisions.
"""
from services.driver_claim_sql_acquisition_v3_candidate import (
    ClaimSQLAcquisitionV3, require, number
)
from services.transaction_lock_order_v4_candidate import ascii_id

SPECS={
    "AUTH_REVISION":("auth_user_revisions","user_id",
        "user_id, authorization_revision"),
    "USER":("users","id","id, status"),
    "SESSION":("auth_sessions","session_id",
        "session_id, user_id, issued_at, expires_at, "
        "authorization_revision, revoked_at"),
    "DEVICE_SLOT":("device_task_slots","device_reference_id",
        "device_reference_id, task_type, reserved_task_id, "
        "reserved_auction_id, reserved_at"),
    "VENDOR":("vendors","id","id, owner_user_id, status"),
    "AUCTION":("auctions","id",
        "id, device_reference_id, auction_type, status"),
    "BID":("auction_bids","id","id, auction_id, vendor_id, status"),
    "AWARD":("auction_awards","id",
        "id, auction_id, winning_bid_id, winning_vendor_id, status"),
    "TASK":("tasks","id",
        "id, auction_id, award_id, vendor_id, task_type, status"),
    "MEMBERSHIP":("vendor_workers","id",
        "id, vendor_id, worker_id, membership_status"),
}

class ClaimSQLAcquisitionV4(ClaimSQLAcquisitionV3):
    def acquire(self,resource,identity,qualifier=None):
        if resource not in SPECS:
            return super().acquire(resource,identity,qualifier)

        table,key,fields=SPECS[resource]
        sql="SELECT "+fields+" FROM "+table+" WHERE "+key+"=%s"
        params=(identity,)

        if resource=="SESSION":
            ascii_id(identity)
        else:
            number(identity)

        if resource=="DEVICE_SLOT":
            require(qualifier=="GAS_FILLING")
            sql+=" AND task_type=%s"
            params=(identity,qualifier)
        else:
            require(qualifier is None)

        if resource in ("AUTH_REVISION","USER"):
            require(identity==self._actor_user_id)
        if resource=="TASK":
            require(identity==self._task_id)

        row=self._read(sql+" FOR UPDATE",params)

        if resource=="SESSION":
            ascii_id(row[key])
            require(row[key]==identity)
            require(number(row["user_id"])==self._actor_user_id)
            number(row["authorization_revision"])
        else:
            require(number(row[key])==identity)

        if resource=="AUTH_REVISION":
            number(row["authorization_revision"])
        if resource=="DEVICE_SLOT":
            require(row["task_type"]==qualifier)
        if resource=="TASK":
            require(row["task_type"]=="GAS_FILLING")

        return row
