from sqlalchemy import text

def business_eligible(db,user_id,roles):
    roles=tuple(roles)
    if roles in (("ADMIN",), ("SUBADMIN",)):
        return True
    if roles==("CUSTOMER",):
        if type(user_id) is not int or not 1 <= user_id < (1 << 64):
            return False

        eligible = db.execute(text(
            "SELECT EXISTS ("
            "SELECT 1 FROM customer_users cu "
            "JOIN customers c ON c.id=cu.customer_id "
            "WHERE cu.user_id=:uid "
            "AND cu.revoked_at IS NULL "
            "AND cu.granted_at <= UTC_TIMESTAMP(6) "
            "AND cu.membership_role IN ('OWNER','MANAGER','VIEWER') "
            "AND c.customer_status='ACTIVE'"
            ")"
        ), {"uid":user_id}).scalar_one()

        return eligible == 1

    if roles==("VENDOR",):
        rows=db.execute(text(
            "SELECT status FROM vendors WHERE owner_user_id=:uid"
        ),{"uid":user_id}).scalars().all()
        return tuple(rows)==("APPROVED",)
    if roles not in (("DRIVER",),("TECHNICIAN",)):
        return False
    rows=db.execute(text(
        "SELECT w.worker_type,w.approval_status,"
        "m.membership_status,v.status AS vendor_status "
        "FROM workers w JOIN vendor_workers m ON m.worker_id=w.id "
        "JOIN vendors v ON v.id=m.vendor_id "
        "WHERE w.user_id=:uid AND m.membership_status='ACTIVE'"
    ),{"uid":user_id}).mappings().all()
    return len(rows)==1 and (
        rows[0]["worker_type"]==roles[0]
        and rows[0]["approval_status"]=="APPROVED"
        and rows[0]["membership_status"]=="ACTIVE"
        and rows[0]["vendor_status"]=="APPROVED"
    )
