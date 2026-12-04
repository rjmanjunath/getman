"""Candidate locked identity reader.

Requires a transaction-owned dictionary cursor.
Caller owns transaction lifecycle and JWT verification.
All identity writers must follow the same lock protocol.
"""
from datetime import datetime, timezone
from services.transaction_authorization_candidate import authorize_locked

class IdentityReadDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise IdentityReadDenied("Invalid locked identity")

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

def epoch(value):
    require(type(value) is datetime)
    require(value.tzinfo is None)
    result = value.replace(tzinfo=timezone.utc).timestamp()
    require(result >= 0)
    return int(result)

class LockedIdentityReader:
    def __init__(self, cursor):
        self.cursor = cursor

    def rows(self, sql, params):
        self.cursor.execute(sql, params)
        rows = self.cursor.fetchall()
        require(type(rows) in (list, tuple))
        require(all(type(row) is dict for row in rows))
        return rows

    def one(self, sql, params):
        rows = self.rows(sql, params)
        require(len(rows) == 1)
        return rows[0]

    def load(self, principal, clock):
        require(type(principal) is dict)
        p = dict(principal)

        actor = p.get("user_id")
        sid = p.get("session_id")

        require(valid_id(actor))
        require(p.get("role") == "DRIVER")
        require(valid_id(p.get("revision")))
        require(type(p.get("expires_at")) is int)
        require(type(sid) is str)
        require(0 < len(sid) <= 128)
        require(all(33 <= ord(c) <= 126 for c in sid))

        revision_row = self.one(
            "SELECT user_id, authorization_revision "
            "FROM auth_user_revisions "
            "WHERE user_id=%s FOR UPDATE",
            (actor,),
        )

        require(valid_id(revision_row.get("user_id")))
        require(revision_row["user_id"] == actor)

        revision = revision_row.get("authorization_revision")
        require(valid_id(revision))

        user = self.one(
            "SELECT id, status FROM users "
            "WHERE id=%s FOR UPDATE",
            (actor,),
        )

        require(valid_id(user.get("id")))
        require(user["id"] == actor)

        roles = self.rows(
            "SELECT r.code FROM user_roles ur "
            "JOIN roles r ON r.id=ur.role_id "
            "WHERE ur.user_id=%s "
            "ORDER BY ur.role_id",
            (actor,),
        )

        require(len(roles) == 1)
        require(roles[0].get("code") == "DRIVER")

        row = self.one(
            "SELECT session_id, user_id, issued_at, "
            "expires_at, authorization_revision, revoked_at "
            "FROM auth_sessions "
            "WHERE session_id=%s FOR UPDATE",
            (sid,),
        )

        require(valid_id(row.get("user_id")))
        require(row["user_id"] == actor)
        require(row.get("session_id") == sid)
        require(valid_id(row.get("authorization_revision")))

        now = clock()
        now_epoch = epoch(now)

        issued = row.get("issued_at")
        expires = row.get("expires_at")

        epoch(issued)
        expiry_epoch = epoch(expires)

        require(issued <= now < expires)
        require("revoked_at" in row)

        account = dict(
            id=actor,
            user_id=actor,
            status=user["status"],
            roles=("DRIVER",),
        )

        session = dict(
            session_id=row["session_id"],
            user_id=row["user_id"],
            revision=row["authorization_revision"],
            revoked=row["revoked_at"] is not None,
            expires_at=expiry_epoch,
        )

        require(authorize_locked(
            p, account, session, revision, now_epoch
        ) is True)

        return dict(
            principal=p,
            account=account,
            session=session,
            revision=revision,
        )
