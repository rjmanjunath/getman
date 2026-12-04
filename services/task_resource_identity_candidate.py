
"""Offline resource identity verifier. Trusted records only."""

class ResourceIdentityDenied(Exception):
    pass

def verify_resource(task_id, task, auction, award, bid, vendor, slot):
    def require(condition):
        if condition is not True:
            raise ResourceIdentityDenied("Resource identity mismatch")

    def valid_id(value):
        return type(value) is int and 0 < value < 2**64

    require(valid_id(task_id))

    for record, fields in (
        (task, ("id", "auction_id", "award_id", "vendor_id")),
        (auction, ("id", "device_reference_id")),
        (award, ("id", "auction_id", "winning_bid_id",
                 "winning_vendor_id")),
        (bid, ("id", "auction_id", "vendor_id")),
        (vendor, ("id",)),
        (slot, ("device_reference_id", "reserved_task_id",
                "reserved_auction_id")),
    ):
        require(type(record) is dict)
        for field in fields:
            require(valid_id(record.get(field)))

    require(task["id"] == task_id)
    require(task["auction_id"] == auction["id"])
    require(task["award_id"] == award["id"])
    require(award["auction_id"] == auction["id"])
    require(award["winning_bid_id"] == bid["id"])
    require(bid["auction_id"] == auction["id"])
    require(task["vendor_id"] == award["winning_vendor_id"]
            == bid["vendor_id"] == vendor["id"])

    kind = task.get("task_type")
    require(type(kind) is str)
    require(kind in ("GAS_FILLING", "SERVICE"))
    require(auction.get("auction_type") == kind)
    require(slot.get("task_type") == kind)

    require(slot["device_reference_id"]
            == auction["device_reference_id"])
    require(slot["reserved_task_id"] == task_id)
    require(slot["reserved_auction_id"] == auction["id"])

    return {
        "task_verified": True,
        "reservation_verified": True,
        "winning_vendor_eligible": (
            vendor.get("status") == "APPROVED"
            and award.get("status") == "APPROVED"
            and auction.get("status") == "AWARDED"
            and bid.get("status") == "SELECTED"
        ),
    }
