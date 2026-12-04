"""Offline transaction contract prototype. Not a production security gate."""
class AuthorizationDenied(Exception):
    pass

def authorize_locked(principal, account, session, revision, now):
    def require(condition):
        if not condition:
            raise AuthorizationDenied("Invalid authority")
    require(type(now) is int and now >= 0)
    require(type(principal["user_id"]) is int and 0 < principal["user_id"] < 2**64)
    require(type(revision) is int and revision > 0)
    require(type(principal["revision"]) is int and type(session["revision"]) is int)
    require(principal["revision"] == revision == session["revision"])
    require(type(account["user_id"]) is int and type(session["user_id"]) is int)
    require(account["user_id"] == session["user_id"] == principal["user_id"])
    require(account["status"] == "ACTIVE")
    sid = principal["session_id"]
    require(type(sid) is str and 0 < len(sid) <= 128 and all(33 <= ord(c) <= 126 for c in sid))
    require(session["session_id"] == sid and session["revoked"] is False)
    require(type(session["expires_at"]) is int and now < session["expires_at"])
    require(type(principal["expires_at"]) is int and now < principal["expires_at"])
    require(principal["role"] in ("ADMIN", "SUBADMIN", "VENDOR", "DRIVER", "TECHNICIAN"))
    require(account["roles"] == (principal["role"],))
    return True
