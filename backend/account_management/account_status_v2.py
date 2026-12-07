"""V2 status transitions whose task-safety boundary can be enforced locally."""

import json

from .account_approval_policy_v2 import valid_id
from .account_lock_order_v2 import lock_account_identities
from .account_rejection_policy_v2 import validate_rejection_reason
from .account_transaction import execute_atomic
from .approval_authority_v2 import build_approval_authority
from .approval_token_revocation_v2 import revoke_approval_refresh_tokens
from .creation_policy_v2 import ACCOUNT_ROLES
from .transaction_token_authority import require_unexpired_token


AUDIT_ACTION = "ACCOUNT_STATUS_CHANGED"
STATUS_WRITABLE_ROLES = frozenset({"SUBADMIN"})
NEXT_STATUS = {"suspend": "SUSPENDED", "disable": "DISABLED", "reactivate": "ACTIVE"}
TRANSITIONS = {
    "ACTIVE": ("suspend", "disable"),
    "SUSPENDED": ("disable", "reactivate"),
    "DISABLED": ("reactivate",),
}


class StatusConflict(ValueError):
    """Current account state no longer permits this request."""


class TaskSafetyUnavailable(StatusConflict):
    """The current task runtime cannot serialize this status transition."""


def status_actions(status, revision, previous_change):
    if not valid_id(revision) or revision == 2**64 - 1:
        return ()
    if status in ("SUSPENDED", "DISABLED"):
        try:
            details = json.loads(previous_change) if previous_change is not None else None
        except (TypeError, ValueError):
            details = None
        if (
            type(details) is not dict
            or details.get("source") != "ACCOUNT_STATUS_V2"
            or type(details.get("new_revision")) is not int
            or details["new_revision"] != revision
            or details.get("new_status") != status
        ):
            # A rejected or externally disabled account retains its existing lifecycle.
            return ()
    return TRANSITIONS.get(status, ())


def read_status_snapshot(cursor, user_id, *, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    cursor.execute(
        "SELECT u.status,u.deleted_at,r.authorization_revision FROM users u "
        "JOIN auth_user_revisions r ON r.user_id=u.id WHERE u.id=%s" + suffix,
        (user_id,),
    )
    row = cursor.fetchone()
    if row is None or row[1] is not None:
        return None, None, ()

    status, _, revision = row
    previous = None
    if status in ("SUSPENDED", "DISABLED"):
        cursor.execute(
            "SELECT action,event_details FROM audit_events "
            "WHERE entity_type='USER' AND entity_id=%s "
            "ORDER BY id DESC LIMIT 1",
            (user_id,),
        )
        event = cursor.fetchone()
        if event and event[0] == AUDIT_ACTION:
            previous = event[1]

    return status, revision, status_actions(status, revision, previous)


def add_staff_status_options(cursor, items):
    if not items:
        return
    ids = tuple(int(item["id"]) for item in items)
    placeholders = ", ".join(["%s"] * len(ids))
    cursor.execute(
        "SELECT u.id,u.status,r.authorization_revision,"
        " (SELECT a.event_details FROM audit_events a "
        "  WHERE a.entity_type='USER' AND a.entity_id=u.id "
        "    AND a.id=(SELECT MAX(latest.id) FROM audit_events latest "
        "              WHERE latest.entity_type='USER' AND latest.entity_id=u.id) "
        "    AND a.action=%s) "
        "FROM users u JOIN auth_user_revisions r ON r.user_id=u.id "
        f"WHERE u.id IN ({placeholders}) AND u.deleted_at IS NULL "
        "AND NOT EXISTS (SELECT 1 FROM vendors v WHERE v.owner_user_id=u.id) "
        "AND NOT EXISTS (SELECT 1 FROM workers w WHERE w.user_id=u.id)",
        (AUDIT_ACTION, *ids),
    )
    snapshots = {str(uid): (status, revision, previous) for uid, status, revision, previous in cursor.fetchall()}
    for item in items:
        snapshot = snapshots.get(item["id"])
        if snapshot is None:
            continue
        status, revision, previous = snapshot
        actions = status_actions(status, revision, previous)
        if status == item["status"] and actions:
            item["status_management"] = {"revision": str(revision), "actions": actions}


def change_account_status(
    *, connection_factory, source_authorizer, verified_claims, target_user_id,
    target_role, action, expected_revision, reason,
):
    if not valid_id(target_user_id) or not valid_id(expected_revision):
        raise ValueError("Invalid status request identifier")
    if type(action) is not str or action not in NEXT_STATUS:
        raise ValueError("Invalid account status action")
    if type(target_role) is not str or target_role not in ACCOUNT_ROLES:
        raise ValueError("Invalid account role")
    if action != "reactivate" or reason is not None:
        reason = validate_rejection_reason(reason)

    authority, authorize_actor = build_approval_authority(verified_claims, source_authorizer)
    principal = authority.principal
    if principal.role != "SUPER_ADMIN" or principal.user_id == target_user_id or target_role == "SUPER_ADMIN":
        raise PermissionError("Status change not authorized")
    if target_role not in STATUS_WRITABLE_ROLES:
        # The deployed tasks/assignment writers use the separate getman database.
        # No task check in this account transaction can serialize those writers.
        raise TaskSafetyUnavailable("Gas-filling task safety cannot be verified for this account")

    def authorize(conn):
        with conn.cursor() as cursor:
            lock_account_identities(cursor, principal.user_id, target_user_id)
        return authorize_actor(conn)

    def change(cursor, actor):
        require_unexpired_token(authority)
        status, revision, actions = read_status_snapshot(cursor, target_user_id, lock=True)
        if status is None:
            raise PermissionError("Status change not authorized")

        cursor.execute(
            "SELECT r.code FROM user_roles ur JOIN roles r ON r.id=ur.role_id "
            "WHERE ur.user_id=%s ORDER BY r.code FOR SHARE",
            (target_user_id,),
        )
        if tuple(cursor.fetchall()) != ((target_role,),):
            raise PermissionError("Status change not authorized")

        cursor.execute(
            "SELECT EXISTS(SELECT 1 FROM vendors WHERE owner_user_id=%s),"
            "EXISTS(SELECT 1 FROM workers WHERE user_id=%s)",
            (target_user_id, target_user_id),
        )
        if cursor.fetchone() != (0, 0):
            raise TaskSafetyUnavailable("Gas-filling task safety cannot be verified for this account")
        if revision != expected_revision or action not in actions:
            raise StatusConflict("Account status changed or the transition is unavailable")

        new_status = NEXT_STATUS[action]
        next_revision = revision + 1
        for statement, params in (
            ("UPDATE users SET status=%s,updated_at=UTC_TIMESTAMP(6) "
             "WHERE id=%s AND status=%s AND deleted_at IS NULL", (new_status, target_user_id, status)),
            ("UPDATE auth_user_revisions SET authorization_revision=%s "
             "WHERE user_id=%s AND authorization_revision=%s", (next_revision, target_user_id, revision)),
        ):
            cursor.execute(statement, params)
            if cursor.rowcount != 1:
                raise StatusConflict("Account status changed")

        cursor.execute(
            "UPDATE auth_sessions SET revoked_at=UTC_TIMESTAMP(6) "
            "WHERE user_id=%s AND revoked_at IS NULL",
            (target_user_id,),
        )
        sessions = cursor.rowcount
        if type(sessions) is not int or sessions < 0:
            raise RuntimeError("Account session revocation failed")
        tokens = revoke_approval_refresh_tokens(cursor, target_user_id=target_user_id)

        details = {
            "source": "ACCOUNT_STATUS_V2", "target_role": target_role,
            "previous_status": status, "new_status": new_status,
            "previous_revision": revision, "new_revision": next_revision,
            "reason": reason, "revoked_sessions": sessions, "revoked_refresh_tokens": tokens,
        }
        cursor.execute(
            "INSERT INTO audit_events (actor_user_id,action,entity_type,entity_id,event_details) "
            "VALUES (%s,%s,'USER',%s,%s)",
            (actor, AUDIT_ACTION, target_user_id, json.dumps(details)),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("Account status audit failed")
        require_unexpired_token(authority)
        return {"user_id": str(target_user_id), "role": target_role, "status": new_status,
                "revision": str(next_revision)}

    return execute_atomic(connection_factory, authorize, change)
