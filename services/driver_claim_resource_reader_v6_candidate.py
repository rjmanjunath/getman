"""Offline candidate for ordered resource locking.

Requires a transaction-owned dictionary cursor.
Identity locks must already be held.
Locator values are hints, not authorization evidence.
"""
from services.task_resource_identity_candidate import verify_resource

class ResourceReadDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise ResourceReadDenied("Invalid locked resource")

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

class LockedResourceReader:
    def __init__(self, cursor):
        self.cursor = cursor

    def one(self, sql, params):
        self.cursor.execute(sql, params)
        rows = self.cursor.fetchall()

        require(type(rows) in (list, tuple))
        require(len(rows) == 1)
        require(type(rows[0]) is dict)

        return dict(rows[0])

    def load(self, task_id, locator):
        require(valid_id(task_id))
        require(type(locator) is dict)

        loc = dict(locator)

        keys = (
            "task_id", "device_reference_id",
            "vendor_id", "auction_id",
            "bid_id", "award_id",
        )

        require(set(loc) == set(keys))

        for key in keys:
            require(valid_id(loc[key]))

        require(loc["task_id"] == task_id)

        slot = self.one(
            "SELECT device_reference_id, task_type, "
            "reserved_task_id, reserved_auction_id, reserved_at "
            "FROM device_task_slots "
            "WHERE device_reference_id=%s "
            "AND task_type=%s FOR UPDATE",
            (loc["device_reference_id"], "GAS_FILLING"),
        )

        vendor = self.one(
            "SELECT id, owner_user_id, status "
            "FROM vendors WHERE id=%s FOR UPDATE",
            (loc["vendor_id"],),
        )

        auction = self.one(
            "SELECT id, device_reference_id, auction_type, status "
            "FROM auctions WHERE id=%s FOR UPDATE",
            (loc["auction_id"],),
        )

        bid = self.one(
            "SELECT id, auction_id, vendor_id, status "
            "FROM auction_bids WHERE id=%s FOR UPDATE",
            (loc["bid_id"],),
        )

        award = self.one(
            "SELECT id, auction_id, winning_bid_id, "
            "winning_vendor_id, status "
            "FROM auction_awards WHERE id=%s FOR UPDATE",
            (loc["award_id"],),
        )

        task = self.one(
            "SELECT id, auction_id, award_id, vendor_id, "
            "task_type, status "
            "FROM tasks WHERE id=%s FOR UPDATE",
            (task_id,),
        )

        for row, key in (
            (vendor, "vendor_id"),
            (auction, "auction_id"),
            (bid, "bid_id"),
            (award, "award_id"),
            (task, "task_id"),
        ):
            require(valid_id(row.get("id")))
            require(row["id"] == loc[key])

        require(valid_id(slot.get("device_reference_id")))
        require(slot["device_reference_id"] ==
                loc["device_reference_id"])

        require(task.get("task_type") == "GAS_FILLING")
        require(slot.get("task_type") == "GAS_FILLING")

        evidence = verify_resource(
            task_id, task, auction, award,
            bid, vendor, slot
        )

        require(evidence.get("task_verified") is True)
        require(evidence.get("reservation_verified") is True)
        require(evidence.get("winning_vendor_eligible") is True)

        return dict(
            task=task,
            auction=auction,
            award=award,
            bid=bid,
            vendor=vendor,
            slot=slot,
        )
