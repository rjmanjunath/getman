"""Restricted local monitoring query execution.

Callers must complete authorization before invoking
this module and retain required authorization locks
until the monitoring operation finishes.
"""

from collections.abc import Callable

from backend.account_management.local_monitoring_engine_v2 import (
    monitoring_engine,
    require_environment,
)


def execute_monitoring_read(operation):

    require_environment()

    if not isinstance(operation, Callable):
        raise TypeError("Monitoring operation must be callable")

    engine = monitoring_engine()

    with engine.connect() as connection:

        with connection.begin():

            return operation(connection)
