"""Offline renewal roster discovery.

Returns untrusted identity hints, not eligibility decisions.
Requires locked rediscovery before use in a renewal.
"""
from services.transaction_lock_order_v4_candidate import number

class RosterDiscoveryDenied(RuntimeError): pass

SQL = (
    "SELECT vw.id AS membership_id, vw.vendor_id, "
    "w.id AS worker_id, w.user_id, w.worker_type, "
    "vw.membership_status "
    "FROM vendor_workers vw JOIN workers w ON w.id=vw.worker_id "
    "WHERE vw.vendor_id=%s ORDER BY vw.id"
)

FIELDS={"membership_id","vendor_id","worker_id","user_id",
        "worker_type","membership_status"}

def require(condition):
    if condition is not True:
        raise RosterDiscoveryDenied("Invalid roster discovery")

class RenewalRosterLocator:
    def __init__(self,cursor):
        self.cursor=cursor

    def discover(self,vendor_id,target_worker_id):
        number(vendor_id)
        number(target_worker_id)
        self.cursor.execute(SQL,(vendor_id,))
        rows=self.cursor.fetchall()
        require(type(rows) in (tuple,list))
        memberships=set()
        workers={}
        users={}
        active=set()
        drivers=[]
        for row in rows:
            require(type(row) is dict and set(row)==FIELDS)
            mid,vid,wid,uid=(number(row[k]) for k in
                ("membership_id","vendor_id","worker_id","user_id"))
            require(vid==vendor_id and mid not in memberships)
            memberships.add(mid)
            kind=row["worker_type"]
            status=row["membership_status"]
            require(kind in ("DRIVER","TECHNICIAN"))
            require(status in ("PENDING","ACTIVE","INACTIVE","REMOVED"))
            require(workers.setdefault(wid,(uid,kind))==(uid,kind))
            require(users.setdefault(uid,wid)==wid)
            if status=="ACTIVE":
                require(wid not in active)
                active.add(wid)
            if kind=="DRIVER":
                drivers.append(dict(row))
        targets=[r for r in drivers if
            r["worker_id"]==target_worker_id and
            r["membership_status"]=="ACTIVE"]
        require(len(targets)==1)
        return {
            "vendor_id":vendor_id,
            "driver_worker_id":target_worker_id,
            "driver_user_id":targets[0]["user_id"],
            "membership_id":targets[0]["membership_id"],
            "user_ids":tuple(sorted({r["user_id"] for r in drivers})),
            "worker_ids":tuple(sorted({r["worker_id"] for r in drivers})),
            "membership_ids":tuple(sorted(r["membership_id"] for r in drivers)),
            "rows":tuple(sorted(drivers,key=lambda r:r["membership_id"]))
        }
