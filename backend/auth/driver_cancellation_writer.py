import json
from services.task_cancellation_evidence_candidate import (
    verify_cancellations,valid_reason,valid_time,CANCELLATION_EVENT)

class CancellationWriteDenied(RuntimeError):
    pass

def require(condition):
    if not condition:
        raise CancellationWriteDenied("Cancellation write rejected")

def write_cancellation(tx,task,assignment,worker,uid,reason,now):
    tx.require_active()
    require(valid_reason(reason) and valid_time(now))
    tid=task["id"]
    vid=task["vendor_id"]
    aid=assignment["id"]
    wid=worker["id"]
    require(task["task_type"]=="GAS_FILLING")
    require(task["status"]=="ASSIGNED")
    require(assignment["task_id"]==tid and assignment["worker_id"]==wid)
    require(assignment["status"]=="ACTIVE")
    require(assignment["assignment_method"]=="DRIVER_ACCEPTANCE")
    require(assignment["ended_at"] is None and assignment["assigned_at"]<=now)
    require(worker["user_id"]==uid and worker["worker_type"]=="DRIVER")
    require(worker["availability_status"]=="BUSY")
    cur=tx.cursor

    def write(sql,args):
        cur.execute(sql,args)
        require(cur.rowcount==1)

    write("""UPDATE task_assignments SET status='REVOKED',
        ended_at=%s,end_reason=%s WHERE id=%s AND status='ACTIVE'""",
        (now,reason,aid))
    write("""UPDATE workers SET availability_status='OFFLINE'
        WHERE id=%s AND availability_status='BUSY'""",(wid,))
    write("""UPDATE tasks SET status='AWAITING_ASSIGNMENT',
        updated_at=%s WHERE id=%s AND status='ASSIGNED'""",(now,tid))
    details=json.dumps(dict(assignment_id=aid,driver_worker_id=wid))
    write("""INSERT INTO task_events
        (task_id,actor_user_id,event_type,previous_status,new_status,
         event_details,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (tid,uid,CANCELLATION_EVENT,"ASSIGNED","AWAITING_ASSIGNMENT",details,now))
    eid=cur.lastrowid
    write("""INSERT INTO task_driver_cancellations
        (task_id,vendor_id,driver_worker_id,assignment_id,
         cancellation_event_id,cancelled_by_user_id,reason,cancelled_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
        (tid,vid,wid,aid,eid,uid,reason,now))
    cid=cur.lastrowid

    def rows(sql,args):
        cur.execute(sql,args)
        return list(cur.fetchall())

    cancellations=rows("SELECT * FROM task_driver_cancellations WHERE task_id=%s",(tid,))
    assignments=rows("SELECT * FROM task_assignments WHERE task_id=%s",(tid,))
    events=rows("SELECT * FROM task_events WHERE task_id=%s",(tid,))
    for event in events:
        if isinstance(event["event_details"],str):
            event["event_details"]=json.loads(event["event_details"])
    workers=rows("""SELECT * FROM workers WHERE id IN
        (SELECT worker_id FROM task_assignments WHERE task_id=%s)""",(tid,))
    evidence=verify_cancellations(
        tid,vid,wid,cancellations,assignments,events,workers,now)
    require(evidence["history_verified"] is True)
    require(evidence["latest_driver_cancellation_id"]==cid)
    return dict(task_id=tid,assignment_id=aid,cancellation_id=cid,
        task_status="AWAITING_ASSIGNMENT",availability_status="OFFLINE")
