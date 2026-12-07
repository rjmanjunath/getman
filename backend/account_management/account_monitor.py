from .creation_policy_v2 import ACCOUNT_ROLES

STATUSES=frozenset({
    "ACTIVE",
    "PENDING",
    "SUSPENDED",
    "DISABLED",
})

PAGE_SIZE=25

def monitor_parameters(role,search="",status="",page=1):
    if role not in ACCOUNT_ROLES:
        raise ValueError("Invalid account type")

    if not isinstance(search,str) or len(search)>100:
        raise ValueError("Invalid search")

    if not isinstance(status,str):
        raise ValueError("Invalid status")

    if status and status not in STATUSES:
        raise ValueError("Invalid status")

    if type(page) is not int or not 1<=page<=10000:
        raise ValueError("Invalid page")

    return role,search.strip(),status,page

def build_monitor_queries(role,search="",status="",page=1,*,creator_id=None,vendor_id=None):
    role,search,status,page=monitor_parameters(
        role,search,status,page
    )

    source="""
        FROM users u
        WHERE EXISTS (
            SELECT 1
            FROM user_roles ur
            JOIN roles r ON r.id=ur.role_id
            WHERE ur.user_id=u.id
              AND r.code=%s
        )
    """

    scope_params = [role]
    if creator_id is not None:
        source += """
            AND EXISTS (
                SELECT 1 FROM audit_events a
                WHERE a.entity_type='USER' AND a.entity_id=u.id
                  AND a.action='ACCOUNT_CREATED' AND a.actor_user_id=%s
                  AND JSON_UNQUOTE(JSON_EXTRACT(a.event_details,'$.source'))
                      ='ROLE_AWARE_ACCOUNT_MANAGEMENT'
            )
        """
        scope_params.append(creator_id)

    if vendor_id is not None:
        source += """
            AND EXISTS (
                SELECT 1 FROM workers w
                JOIN vendor_workers vw ON vw.worker_id=w.id
                WHERE w.user_id=u.id AND vw.vendor_id=%s
                  AND vw.membership_status <> 'REMOVED'
                  AND NOT EXISTS (
                      SELECT 1 FROM vendor_workers other
                      WHERE other.worker_id=w.id AND other.vendor_id<>vw.vendor_id
                        AND other.membership_status <> 'REMOVED'
                  )
            )
        """
        scope_params.append(vendor_id)

    filters=[]
    params=scope_params.copy()

    if search:
        conditions = ["LOCATE(%s,u.full_name)>0", "LOCATE(%s,u.email)>0"]
        if creator_id is None:
            conditions.append("LOCATE(%s,u.username)>0")
        filters.append("(" + " OR ".join(conditions) + ")")
        params.extend([search] * len(conditions))

    if status:
        filters.append("u.status=%s")
        params.append(status)

    columns = "u.id, u.full_name, u.username, u.email, u.phone, u.status, u.created_at"
    if creator_id is not None:
        # The restricted lifecycle account cannot read usernames or creation dates.
        columns = "u.id, u.full_name, NULL, u.email, u.phone, u.status, NULL"

    rejected = """
        , COALESCE((
            SELECT a.action FROM audit_events a
            WHERE a.entity_type='USER' AND a.entity_id=u.id
              AND a.action IN ('ACCOUNT_CREATED','ACCOUNT_APPROVED','ACCOUNT_REJECTED','ACCOUNT_RESUBMITTED')
            ORDER BY a.id DESC LIMIT 1
        ) = 'ACCOUNT_REJECTED' AND u.status='DISABLED', FALSE)
    """ if creator_id is not None else ", FALSE"

    filtered=source

    for condition in filters:
        filtered+=" AND "+condition

    list_sql="SELECT "+columns+rejected+filtered+"""
        ORDER BY u.id DESC
        LIMIT %s OFFSET %s
    """

    count_sql="SELECT COUNT(*) "+filtered

    summary_sql="""
        SELECT u.status,COUNT(*)
    """+source+"""
        GROUP BY u.status
    """

    return {
        "list":(
            list_sql,
            tuple(params+[PAGE_SIZE,(page-1)*PAGE_SIZE])
        ),
        "count":(count_sql,tuple(params)),
        "summary":(summary_sql,tuple(scope_params)),
    }

def approved_vendor_options_query():
    return """
        SELECT v.id,v.business_name AS name
        FROM vendors v
        JOIN users u ON u.id=v.owner_user_id
        WHERE v.status='APPROVED'
          AND u.status='ACTIVE'
          AND EXISTS (
              SELECT 1
              FROM user_roles ur
              JOIN roles r ON r.id=ur.role_id
              WHERE ur.user_id=u.id
                AND r.code='VENDOR'
          )
        ORDER BY v.business_name,v.id
        LIMIT 1000
    """
