"""Offline initial renewal execution; trusted discovery required."""
from copy import deepcopy
from services.reassignment_request_candidate import validate_request
from services.reassignment_initial_renewal_loader_candidate import load_initial
from services.reassignment_renewal_transaction_candidate import execute_renewal

class InitialExecutionDenied(RuntimeError): pass

def require(ok):
    if ok is not True:
        raise InitialExecutionDenied("Initial renewal execution rejected")

def execute_initial(factory,principal,payload,discover,clock):
    request=validate_request(payload)
    require(callable(discover) and callable(clock))
    p=deepcopy(principal); original=deepcopy(payload)
    state={}
    def authorize(context,actor,body,transaction_clock):
        require(not state and actor==p and body==original)
        context.require_active()
        core,roster,history=discover(context,deepcopy(p),deepcopy(original))
        def rediscover(ctx):
            require(ctx is context)
            return discover(ctx,deepcopy(p),deepcopy(original))
        records=load_initial(context,actor,body,core,roster,history,
                             rediscover,transaction_clock)
        context.require_active()
        state.update(context=context,records=records)
        return True
    def load_locked(context,actor,body):
        require(state.get("context") is context)
        require(actor==p and body==original)
        context.require_active()
        return state.pop("records")
    try:
        return execute_renewal(factory,p,original,authorize,load_locked,clock)
    finally:
        state.clear()
