from decimal import Decimal
import re

def number(value, scale, maximum):
    if not isinstance(value, (str, Decimal, int)) or isinstance(value, bool):
        raise ValueError("Exact decimal required")
    d = Decimal(value)
    if not d.is_finite() or d < 0 or d > maximum or d != d.quantize(Decimal(1).scaleb(-scale)):
        raise ValueError("Invalid decimal")
    return d

def validate(auction, award, bid, terms):
    if award["status"] != "APPROVED" or auction["status"] != "AWARDED" or bid["status"] != "SELECTED":
        raise ValueError("Unapproved contract")
    if (award["auction_id"], bid["auction_id"], award["winning_bid_id"], award["winning_vendor_id"]) != (auction["id"], auction["id"], bid["id"], bid["vendor_id"]):
        raise ValueError("Identity mismatch")
    currency = bid["currency_code"]
    if not re.fullmatch(r"[A-Z]{3}", currency) or terms["currency"] != currency:
        raise ValueError("Currency mismatch")
    if number(bid["bid_amount"], 2, Decimal("999999999999.99")) != number(terms["agreed_bid_amount"], 4, Decimal("9999999999999999.9999")):
        raise ValueError("Amount mismatch")
    if terms["task_type"] != auction["auction_type"]:
        raise ValueError("Task type mismatch")
    basis, target, quantity = (terms[k] for k in ("completion_basis", "target_percentage", "contracted_quantity_kg"))
    if terms["task_type"] == "GAS_FILLING":
        if basis == "TARGET_PERCENTAGE" and quantity is None and target is not None and number(target,4,Decimal(100)) > 0:
            return True
        if basis == "CONTRACTED_QUANTITY" and target is None and quantity is not None and number(quantity,6,Decimal("999999999999.999999")) > 0:
            return True
    elif terms["task_type"] == "SERVICE" and basis == "SERVICE_SCOPE" and target is None and quantity is None:
        return True
    raise ValueError("Invalid completion basis")
