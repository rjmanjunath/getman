"""Internal aggregate repository. No public route or authorization decision.
Caller must establish authorized global administrative scope before use.
"""
from sqlalchemy import text

QUERIES = {
    "auctions_by_status": "SELECT status, COUNT(*) AS total FROM auctions GROUP BY status",
    "tasks_by_type_status": "SELECT task_type, status, COUNT(*) AS total FROM tasks GROUP BY task_type,status",
    "vendors_by_status": "SELECT status, COUNT(*) AS total FROM vendors GROUP BY status",
}

def read_metrics(engine):
    with engine.connect() as conn:
        conn.execute(text("START TRANSACTION READ ONLY"))
        try:
            db, account = conn.execute(text("SELECT DATABASE(), CURRENT_USER()")).one()
            if (db, account) != ("getman", "getman_app@127.0.0.1"):
                raise RuntimeError("Unexpected dashboard database identity")
            return {name: [dict(row) for row in conn.execute(text(sql)).mappings()]
                    for name, sql in QUERIES.items()}
        finally:
            conn.rollback()
