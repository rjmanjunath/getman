"""Offline driver claim transaction coordinator.

Repository callbacks must use the same transaction.
No connection creation or independent commit is permitted.
"""
from datetime import datetime
from types import MappingProxyType

from services.transaction_execution_candidate import execute_transaction
from services.driver_claim_request_v6_candidate import validate_claim_request
from services.driver_claim_replay_v6_candidate import resolve_replay
from services.driver_claim_integration_v6_candidate import evaluate
from services.driver_claim_writer_v6_candidate import execute_writes

class ClaimTransactionDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise ClaimTransactionDenied("Claim transaction rejected")

def execute_claim(begin, payload, principal, repository, clock):
    request = dict(validate_claim_request(payload))

    require(type(principal) is dict)
    require(principal.get("role") == "DRIVER")

    actor = principal.get("user_id")
    require(type(actor) is int and 0 < actor < 2**64)

    trusted_principal = dict(principal)

    def authorize(tx):
        return repository.lock_and_verify_authority(
            tx, trusted_principal, dict(request), clock
        ) is True

    def operation(tx):
        rows = repository.load_receipts(
            tx, actor, request["request_id"])

        replay = resolve_replay(
            actor, request, rows, True)

        if replay["decision"] == "REPLAY":
            require(repository.verify_replay_result(
                tx, trusted_principal, dict(request),
                rows[0], clock
            ) is True)

            return MappingProxyType(dict(
                decision="REPLAY",
                task_id=request["task_id"],
                assignment_id=replay["assignment_id"],
                driver_worker_id=rows[0]["driver_worker_id"],
                offer_generation=request["offer_generation"],
            ))

        records = repository.load_claim_records(
            tx, trusted_principal, dict(request))

        require(type(records) is dict)
        require(records.get("principal") == trusted_principal)

        now = clock()
        require(type(now) is datetime and now.tzinfo is None)

        decision = evaluate(request, records, now)

        require(decision["actor_user_id"] == actor)

        grants = [
            row for row in records["authorizations"]
            if row["offer_generation"] == request["offer_generation"]
        ]

        require(len(grants) <= 1)
        grant = grants[0] if grants else None

        competing = [
            row["id"] for row in records["offers"]
            if row["offer_generation"] == request["offer_generation"]
            and row["status"] == "PENDING"
            and row["id"] != request["offer_id"]
        ]

        result = execute_writes(
            repository.writer(tx),
            decision, replay, grant, competing, now
        )

        return MappingProxyType(dict(result, decision="NEW"))

    return execute_transaction(begin, authorize, operation)
