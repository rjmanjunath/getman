"""Offline renewal SQL acquisition extension."""
from services.driver_claim_sql_acquisition_v5_candidate import ClaimSQLAcquisitionV5
from services.transaction_lock_order_v4_candidate import number,lock_key

class RenewalSQLDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise RenewalSQLDenied("Invalid renewal SQL acquisition")

class RenewalSQLAcquisition(ClaimSQLAcquisitionV5):
    def acquire(self,resource,identity,qualifier=None):
        lock_key(resource,identity,qualifier)
        if resource=="IDEMPOTENCY":
            raise RenewalSQLDenied("Renewal replay requires separate repository")
        if resource!="USER":
            return super().acquire(resource,identity,qualifier)
        row=self._read(
            "SELECT id, status FROM users WHERE id=%s FOR UPDATE",
            (number(identity),))
        require(type(row) is dict and set(row)=={"id","status"})
        require(number(row["id"])==identity)
        require(row["status"] in ("PENDING","ACTIVE","SUSPENDED","DISABLED"))
        return row
