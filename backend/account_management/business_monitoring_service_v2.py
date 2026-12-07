"""Restricted business-data reads.

Internal service only.
HTTP authorization must be enforced by the runtime caller.
"""

from sqlalchemy import text

from backend.account_management.local_monitoring_engine_v2 import (
    monitoring_engine,
)


def valid_identifier(value):
    if type(value) is not int or not 1 <= value < 2**64:
        raise ValueError("Invalid identifier")

    return value


def list_vendors():

    with monitoring_engine().connect() as conn:

        rows = conn.execute(text(
            "SELECT id,public_id,owner_user_id,"
            "business_name,registration_number,status,created_at "
            "FROM vendors ORDER BY id DESC LIMIT 100"
        )).mappings().all()

        return {
            "vendors": [dict(row) for row in rows]
        }


def list_workers():

    with monitoring_engine().connect() as conn:

        rows = conn.execute(text(
            "SELECT w.id,w.public_id,w.worker_type,"
            "w.approval_status,w.availability_status,"
            "u.full_name,m.vendor_id,m.membership_status "
            "FROM workers w "
            "JOIN users u ON u.id=w.user_id "
            "JOIN vendor_workers m ON m.worker_id=w.id "
            "ORDER BY w.id DESC LIMIT 100"
        )).mappings().all()

        return {
            "workers": [dict(row) for row in rows]
        }


def admin_vendor_profile(vendor_id):

    vendor_id = valid_identifier(vendor_id)

    with monitoring_engine().connect() as conn:

        row = conn.execute(text(
            "SELECT v.id,v.public_id,v.business_name,"
            "v.registration_number,v.status,"
            "u.full_name,u.email,u.phone "
            "FROM vendors v JOIN users u "
            "ON u.id=v.owner_user_id "
            "WHERE v.id=:vid"
        ), {
            "vid": vendor_id,
        }).mappings().one_or_none()

        return None if row is None else dict(row)


def own_vendor_profile(actor_user_id, vendor_id):

    actor_user_id = valid_identifier(actor_user_id)
    vendor_id = valid_identifier(vendor_id)

    with monitoring_engine().connect() as conn:

        rows = conn.execute(text(
            "SELECT v.public_id,v.business_name,"
            "v.registration_number,v.status,"
            "u.full_name,u.email,u.phone "
            "FROM vendors v JOIN users u "
            "ON u.id=v.owner_user_id "
            "WHERE v.owner_user_id=:uid "
            "AND v.id=:vid "
            "AND v.status='APPROVED' "
            "AND u.status='ACTIVE' "
            "AND u.deleted_at IS NULL"
        ), {
            "uid": actor_user_id,
            "vid": vendor_id,
        }).mappings().all()

        if len(rows) != 1:
            raise PermissionError("Vendor unavailable")

        return dict(rows[0])


def own_vendor_dashboard(actor_user_id, vendor_id):

    actor_user_id = valid_identifier(actor_user_id)
    vendor_id = valid_identifier(vendor_id)

    with monitoring_engine().connect() as conn:

        row = conn.execute(text(
            "SELECT v.id,"
            "(SELECT COUNT(*) FROM tasks t "
            "WHERE t.vendor_id=v.id "
            "AND t.task_type='GAS_FILLING') AS gas_tasks,"
            "(SELECT COUNT(*) FROM tasks t "
            "WHERE t.vendor_id=v.id "
            "AND t.task_type='SERVICE') AS service_tasks "
            "FROM vendors v JOIN users u "
            "ON u.id=v.owner_user_id "
            "WHERE v.id=:vid "
            "AND v.owner_user_id=:uid "
            "AND v.status='APPROVED' "
            "AND u.status='ACTIVE' "
            "AND u.deleted_at IS NULL"
        ), {
            "vid": vendor_id,
            "uid": actor_user_id,
        }).mappings().one_or_none()

        if row is None:
            raise PermissionError("Vendor unavailable")

        return {
            "gas_tasks": int(row["gas_tasks"]),
            "service_tasks": int(row["service_tasks"]),
        }
