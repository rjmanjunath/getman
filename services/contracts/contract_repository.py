from contextlib import contextmanager

@contextmanager
def transaction(factory):
    # Factory must return a fresh, dedicated, verified connection.
    conn = factory()
    try:
        conn.begin()
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()

def locked_contract(cursor, auction_id, award_id):
    # Dict cursor required; caller owns transaction.
    if any(type(x) is not int or not 0 < x < 2**64 for x in (auction_id, award_id)):
        raise ValueError("Invalid identity")
    cursor.execute("SELECT id, auction_type, status, device_reference_id FROM auctions WHERE id=%s FOR UPDATE", (auction_id,))
    auction = cursor.fetchone()
    if not auction:
        raise ValueError("Auction missing")
    cursor.execute("SELECT id, auction_id, winning_bid_id, winning_vendor_id, status FROM auction_awards WHERE id=%s AND auction_id=%s FOR UPDATE", (award_id, auction_id))
    award = cursor.fetchone()
    if not award or award["status"] != "APPROVED" or auction["status"] != "AWARDED":
        raise ValueError("Unapproved award")
    cursor.execute("SELECT id, auction_id, vendor_id, status, bid_amount, currency_code, pricing_details FROM auction_bids WHERE id=%s AND auction_id=%s AND vendor_id=%s FOR UPDATE", (award["winning_bid_id"], auction_id, award["winning_vendor_id"]))
    bid = cursor.fetchone()
    if not bid or bid["status"] != "SELECTED":
        raise ValueError("Winning bid missing or unselected")
    return auction, award, bid
