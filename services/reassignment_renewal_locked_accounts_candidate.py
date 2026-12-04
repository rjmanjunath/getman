"""Offline locked account composition for renewal."""
from services.transaction_authorization_candidate import authorize_locked
from services.driver_claim_identity_reader_v6_candidate import epoch
from services.transaction_lock_order_v4_candidate import number

class RenewalAccountDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise RenewalAccountDenied("Renewal account rejected")

ROLE_SQL=("SELECT r.code FROM user_roles ur "
          "JOIN roles r ON r.id=ur.role_id "
          "WHERE ur.user_id=%s ORDER BY ur.role_id")

def compose_account(cursor,row):
    require(type(row) is dict and set(row)=={"id","status"})
    uid=number(row["id"])
    require(row["status"] in ("ACTIVE","PENDING","SUSPENDED","DISABLED"))
    cursor.execute(ROLE_SQL,(uid,))
    roles=cursor.fetchall()
    require(type(roles) in (tuple,list))
    require(all(type(r) is dict and set(r)=={"code"} for r in roles))
    codes=tuple(r["code"] for r in roles)
    require(all(c in ("ADMIN","VENDOR","SUBADMIN","DRIVER","TECHNICIAN")
                for c in codes))
    require(len(codes)==len(set(codes)))
    return dict(id=uid,user_id=uid,status=row["status"],roles=codes)

def authenticate(cursor,principal,user,session,revision,now):
    actor=number(principal["user_id"])
    require(principal["role"] in ("ADMIN","VENDOR"))
    account=compose_account(cursor,user)
    require(account["id"]==actor)
    require(number(revision["user_id"])==actor)
    rev=number(revision["authorization_revision"])
    epoch(session["issued_at"])
    require(session["issued_at"]<=now<session["expires_at"])
    normalized=dict(session_id=session["session_id"],
        user_id=session["user_id"],revision=session["authorization_revision"],
        revoked=session["revoked_at"] is not None,
        expires_at=epoch(session["expires_at"]))
    require(authorize_locked(principal,account,normalized,rev,epoch(now)) is True)
    return dict(account=account,session=normalized,revision=rev)
