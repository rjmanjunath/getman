"""Restricted cursor-based monitoring operations."""

from backend.account_management.local_monitoring_engine_v2 import (
    raw_connection,
    require_environment,
)


def execute_monitoring_cursor_read(operation):

    require_environment()

    if not callable(operation):
        raise TypeError("Monitoring operation must be callable")

    connection = raw_connection()

    try:

        connection.begin()

        with connection.cursor() as cursor:

            result = operation(cursor)

        return result

    finally:

        try:

            connection.rollback()

        finally:

            connection.close()
