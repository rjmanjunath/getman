"""Offline candidate for ordered task history reads.

Requires transaction-owned dictionary cursor.
Identity, resource, worker and assignment locks
must already be held.

Complete locator sets must be discovered by trusted
repository code and revalidated inside the transaction.
"""
from copy import deepcopy

class HistoryReadDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise HistoryReadDenied("Invalid locked history")

def valid_id(value, zero=False):
    return (
        type(value) is int
        and (0 if zero else 1) <= value < 2**64
    )

class LockedHistoryReader:
    def __init__(self, cursor):
        self.cursor = cursor

    def rows(self, sql, params):
        self.cursor.execute(sql, params)
        rows = self.cursor.fetchall()
        require(type(rows) in (list, tuple))
        require(all(type(row) is dict for row in rows))
        return deepcopy(list(rows))

    def one(self, sql, params):
        rows = self.rows(sql, params)
        require(len(rows) == 1)
        return rows[0]

    def validate_ids(self, values, zero=False):
        require(type(values) in (list, tuple))
        require(all(valid_id(x, zero) for x in values))
        require(len(values) == len(set(values)))
        return sorted(values)

    def read_group(self, task_id, table, fields,
                   key, identities, zero=False):

        result = []

        for identity in identities:
            row = self.one(
                "SELECT " + fields + " FROM " + table
                + " WHERE task_id=%s AND " + key
                + "=%s FOR UPDATE",
                (task_id, identity),
            )

            require(valid_id(row.get(key), zero))
            require(row[key] == identity)
            require(valid_id(row.get("task_id")))
            require(row["task_id"] == task_id)

            result.append(row)

        current = self.rows(
            "SELECT " + key + " FROM " + table
            + " WHERE task_id=%s ORDER BY "
            + key + " FOR UPDATE",
            (task_id,),
        )

        actual = self.validate_ids(
            [row.get(key) for row in current], zero
        )

        require(actual == identities)

        return result

    def load(self, task_id, locator):
        require(valid_id(task_id))
        require(type(locator) is dict)

        require(set(locator) == {
            "cancellation_ids",
            "generations",
            "authorization_ids",
            "offer_ids",
        })

        cancellations = self.validate_ids(
            locator["cancellation_ids"]
        )

        generations = self.validate_ids(
            locator["generations"], True
        )

        authorizations = self.validate_ids(
            locator["authorization_ids"]
        )

        offers = self.validate_ids(
            locator["offer_ids"]
        )

        require(bool(generations))

        require(all(
            generation == index
            for index, generation in enumerate(generations)
        ))

        cancellation_rows = self.read_group(
            task_id,
            "task_driver_cancellations",
            "id, task_id, vendor_id, driver_worker_id, "
            "assignment_id, cancellation_event_id, "
            "cancelled_by_user_id, reason, cancelled_at",
            "id",
            cancellations,
        )

        generation_rows = self.read_group(
            task_id,
            "task_offer_generations",
            "task_id, offer_generation, status, "
            "created_at, closed_at",
            "offer_generation",
            generations,
            True,
        )

        authorization_rows = self.read_group(
            task_id,
            "task_reassignment_authorizations",
            "id, task_id, vendor_id, driver_worker_id, "
            "cancellation_id, authorized_by_user_id, "
            "authorized_by_role, offer_generation, "
            "request_id, request_fingerprint, reason, "
            "status, authorized_at, expires_at, closed_at, "
            "consumed_assignment_id",
            "id",
            authorizations,
        )

        offer_rows = self.read_group(
            task_id,
            "task_offers",
            "id, task_id, driver_worker_id, "
            "offer_generation, status, offered_at, "
            "accepted_at, expires_at",
            "id",
            offers,
        )

        return dict(
            cancellations=cancellation_rows,
            generations=generation_rows,
            authorizations=authorization_rows,
            offers=offer_rows,
        )
