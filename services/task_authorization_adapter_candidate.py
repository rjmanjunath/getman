
"""Offline authorization composition adapter.
All callbacks and principal data must originate from trusted server code.
Not an API gate or database repository.
"""

def execute_authorized_task(
    begin, principal, task_id, operation,
    load_identity, load_resource, clock,
    authorize_locked, role_eligible,
    authorize_resource, execute_transaction,
    perform
):
    if type(task_id) is not int or not 0 < task_id < 2**64:
        raise ValueError("Invalid task identity")

    def authorize(tx):
        account, session, revision = load_identity(tx, principal)

        if authorize_locked(
            principal, account, session, revision, clock()
        ) is not True:
            return False

        resource = load_resource(tx, principal, task_id, operation)

        if type(resource) is not dict:
            return False

        if type(resource.get("task_id")) is not int:
            return False

        if resource["task_id"] != task_id:
            return False

        if type(resource.get("actor_user_id")) is not int:
            return False

        if resource["actor_user_id"] != principal["user_id"]:
            return False

        if resource.get("operation") != operation:
            return False

        evidence = resource.get("evidence")
        if type(evidence) is not dict:
            return False

        evidence = dict(evidence)

        if authorize_locked(
            principal, account, session, revision, clock()
        ) is not True:
            return False

        evidence.update(
            identity_verified=True,
            session_verified=True,
            revision_verified=True
        )

        return authorize_resource(
            operation, principal["role"],
            resource.get("task_type"),
            evidence, role_eligible
        ) is True

    return execute_transaction(
        begin, authorize,
        lambda tx: perform(tx, task_id, operation)
    )
