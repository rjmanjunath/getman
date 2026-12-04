"""Offline atomic renewal transaction boundary.

Trusted server-side callbacks must establish actor authority,
complete locked records and shared serialization gates.
Not a production entry point.
"""
from copy import deepcopy
from datetime import datetime
from services.transaction_cursor_lifecycle_v2_candidate import run_transaction
from services.reassignment_renewal_writer_candidate import execute_new
from services.reassignment_mysql_notification_writer_candidate import MySQLRenewalNotificationWriter

class RenewalTransactionDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise RenewalTransactionDenied("Renewal transaction rejected")

def execute_renewal(factory,principal,payload,authorize,load_locked,clock):
    require(all(callable(x) for x in
        (factory,authorize,load_locked,clock)))
    require(type(principal) is dict and type(payload) is dict)
    require(principal.get("role") in ("ADMIN","VENDOR"))
    actor=principal.get("user_id")
    require(type(actor) is int and 0<actor<2**64)
    p=deepcopy(principal)
    request=deepcopy(payload)

    def gate(context):
        context.require_active()
        result=authorize(context,deepcopy(p),deepcopy(request),clock)
        context.require_active()
        return result is True

    def operation(context):
        context.require_active()
        records=load_locked(context,deepcopy(p),deepcopy(request))
        require(type(records) is dict)
        require(set(records)=={
            "identity","history","roster","replay_rows"})
        require(records["identity"]["principal"]==p)
        now=clock()
        require(type(now) is datetime and now.tzinfo is None)
        context.require_active()
        writer=MySQLRenewalNotificationWriter(context.cursor)
        result=execute_new(writer,deepcopy(request),
            records["identity"],records["history"],
            records["roster"],now,records["replay_rows"])
        context.require_active()
        return result

    return run_transaction(factory,gate,operation)
