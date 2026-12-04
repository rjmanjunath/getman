from .final_account_input import ROLES

STATUSES=frozenset({
    "ACTIVE",
    "PENDING",
    "SUSPENDED",
    "DISABLED",
})

PAGE_SIZE=25

def monitor_parameters(role,search="",status="",page=1):
    if role not in ROLES:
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

def build_monitor_queries(role,search="",status="",page=1):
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

    filters=[]
    params=[role]

    if search:
        filters.append("""
            (
                LOCATE(%s,u.full_name)>0
                OR LOCATE(%s,u.username)>0
                OR LOCATE(%s,u.email)>0
            )
        """)

        params.extend([search]*3)

    if status:
        filters.append("u.status=%s")
        params.append(status)

    filtered=source

    for condition in filters:
        filtered+=" AND "+condition

    list_sql="""
        SELECT
            u.id,
            u.full_name,
            u.username,
            u.email,
            u.phone,
            u.status,
            u.created_at
    """+filtered+"""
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
        "summary":(summary_sql,(role,)),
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
