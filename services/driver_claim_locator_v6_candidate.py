"""Offline new-claim locator discovery.

Nonlocking reads produce hints only.
No authorization, eligibility or provenance is established.
All identities must be revalidated under transaction gates.
Replay discovery is a separate responsibility.
"""
from types import MappingProxyType
from services.driver_claim_request_v6_candidate import (
    validate_claim_request
)

class LocatorDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise LocatorDenied("Invalid claim locator")

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

class ClaimLocator:
    def __init__(self, cursor):
        self.cursor = cursor

    def rows(self, sql, params):
        self.cursor.execute(sql, params)
        rows = self.cursor.fetchall()
        require(type(rows) in (list, tuple))
        require(all(type(r) is dict for r in rows))
        return rows

    def one(self, sql, params):
        rows = self.rows(sql, params)
        require(len(rows) == 1)
        return rows[0]

    def discover(self, actor_user_id, payload):
        require(valid_id(actor_user_id))
        request = validate_claim_request(payload)
        task_id = request["task_id"]

        task = self.one(
            "SELECT id, auction_id, award_id, vendor_id, "
            "task_type FROM tasks WHERE id=%s",
            (task_id,),
        )

        require(valid_id(task.get("id")))
        require(task["id"] == task_id)
        require(task.get("task_type") == "GAS_FILLING")

        for field in ("auction_id", "award_id", "vendor_id"):
            require(valid_id(task.get(field)))

        auction = self.one(
            "SELECT id, device_reference_id, auction_type "
            "FROM auctions WHERE id=%s",
            (task["auction_id"],),
        )

        require(valid_id(auction.get("id")))
        require(auction["id"] == task["auction_id"])
        require(valid_id(auction.get("device_reference_id")))
        require(auction.get("auction_type") == "GAS_FILLING")

        award = self.one(
            "SELECT id, auction_id, winning_bid_id, "
            "winning_vendor_id FROM auction_awards WHERE id=%s",
            (task["award_id"],),
        )

        for field in (
            "id", "auction_id",
            "winning_bid_id", "winning_vendor_id",
        ):
            require(valid_id(award.get(field)))

        require(award["id"] == task["award_id"])
        require(award["auction_id"] == task["auction_id"])
        require(award["winning_vendor_id"] == task["vendor_id"])

        worker = self.one(
            "SELECT id, user_id, worker_type "
            "FROM workers WHERE user_id=%s",
            (actor_user_id,),
        )

        require(valid_id(worker.get("id")))
        require(valid_id(worker.get("user_id")))
        require(worker["user_id"] == actor_user_id)
        require(worker.get("worker_type") == "DRIVER")

        membership = self.one(
            "SELECT id, worker_id, vendor_id "
            "FROM vendor_workers "
            "WHERE worker_id=%s AND vendor_id=%s "
            "AND status=%s",
            (worker["id"], task["vendor_id"], "ACTIVE"),
        )

        for field in ("id", "worker_id", "vendor_id"):
            require(valid_id(membership.get(field)))

        require(membership["worker_id"] == worker["id"])
        require(membership["vendor_id"] == task["vendor_id"])

        return MappingProxyType(dict(
            actor_user_id=actor_user_id,
            task_id=task_id,
            device_reference_id=auction["device_reference_id"],
            auction_id=task["auction_id"],
            award_id=task["award_id"],
            vendor_id=task["vendor_id"],
            bid_id=award["winning_bid_id"],
            driver_worker_id=worker["id"],
            membership_id=membership["id"],
            offer_id=request["offer_id"],
            offer_generation=request["offer_generation"],
            request_id=request["request_id"],
        ))
