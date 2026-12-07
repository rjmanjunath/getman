from datetime import datetime, timezone

from .account_monitor import (
    build_monitor_queries,
    approved_vendor_options_query,
    PAGE_SIZE,
)

from .account_authorized_read import (
    execute_authorized_read,
)

from .monitoring_cursor_bridge_v2 import (
    execute_monitoring_cursor_read,
)

def timestamp(value):
    if value is None:
        return None

    if not isinstance(value, datetime):
        raise RuntimeError("Invalid account timestamp")

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc).isoformat()

def read_account_page(
    cursor, role, search="", status="", page=1, *, creator_id=None, vendor_id=None
):
    queries = build_monitor_queries(
        role, search, status, page, creator_id=creator_id, vendor_id=vendor_id
    )

    cursor.execute(*queries["list"])
    rows = cursor.fetchall()

    cursor.execute(*queries["count"])
    total = int(cursor.fetchone()[0])

    cursor.execute(*queries["summary"])
    counts = dict(cursor.fetchall())

    items = []

    for row in rows:
        items.append({
            "id": str(row[0]),
            "full_name": row[1],
            "username": row[2],
            "email": row[3],
            "phone": row[4],
            "status": row[5],
            "created_at": timestamp(row[6]),
            **({"can_resubmit": bool(row[7])} if creator_id is not None else {}),
        })

    active = int(counts.get("ACTIVE", 0))
    pending = int(counts.get("PENDING", 0))
    suspended = int(counts.get("SUSPENDED", 0))
    disabled = int(counts.get("DISABLED", 0))

    return {
        "role": role,
        "items": items,
        "page": page,
        "page_size": PAGE_SIZE,
        "total": total,
        "active": active,
        "pending": pending,
        "suspended": suspended,
        "disabled": disabled,
        "inactive": pending + suspended + disabled,
        "summary_total": sum(counts.values()),
    }

def read_vendor_options(cursor):
    cursor.execute(approved_vendor_options_query())

    rows = cursor.fetchall()

    return {
        "items": [
            {"id": str(row[0]), "name": row[1]}
            for row in rows
        ],
        "limit": 1000,
        "possibly_truncated": len(rows) == 1000,
    }


def read_scoped_account_page(cursor, role, search, status, page, *, creator_id, vendor_id):
    result = read_account_page(
        cursor, role, search, status, page, creator_id=creator_id, vendor_id=vendor_id
    )
    ids = tuple(int(item["id"]) for item in result["items"])
    if not ids:
        return result

    def usernames(monitoring_cursor):
        placeholders = ", ".join(["%s"] * len(ids))
        monitoring_cursor.execute(
            f"SELECT id, username FROM users WHERE id IN ({placeholders})", ids
        )
        return dict(monitoring_cursor.fetchall())

    names = execute_monitoring_cursor_read(usernames)
    for item in result["items"]:
        item["username"] = names[int(item["id"])]
    return result

def monitor_authorized_accounts(
    connection_factory,
    verified_claims,
    source_authorizer,
    role,
    search="",
    status="",
    page=1,
):
    return execute_authorized_read(
        connection_factory,
        verified_claims,
        source_authorizer,
        lambda cursor, actor: execute_monitoring_cursor_read(
            lambda monitoring_cursor: read_account_page(
                monitoring_cursor, role, search, status, page
            )
        ),
    )

def monitor_authorized_vendors(
    connection_factory,
    verified_claims,
    source_authorizer,
):
    return execute_authorized_read(
        connection_factory,
        verified_claims,
        source_authorizer,
        lambda cursor, actor: execute_monitoring_cursor_read(
            read_vendor_options
        ),
    )
