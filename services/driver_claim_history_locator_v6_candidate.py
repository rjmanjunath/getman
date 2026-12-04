"""Offline historical locator discovery.

Nonlocking discovery produces hints only.
Caller must revalidate all identities under parent gates.
No eligibility or authorization evidence is established.
"""
from types import MappingProxyType
from services.driver_claim_worker_completeness_v6_candidate import (
    required_worker_ids
)

class HistoryLocatorDenied(RuntimeError):
    pass

def require(condition):
    if condition is not True:
        raise HistoryLocatorDenied(
            "Invalid historical locator"
        )

def valid_id(value):
    return type(value) is int and 0 < value < 2**64

class HistoryLocator:
    def __init__(self, cursor):
        self.cursor = cursor

    def rows(self, sql, params):
        self.cursor.execute(sql, params)
        rows = self.cursor.fetchall()
        require(type(rows) in (list, tuple))
        require(all(type(row) is dict for row in rows))
        return list(rows)

    def task_rows(self, table, columns, task_id):
        rows = self.rows(
            "SELECT " + columns + " FROM " + table
            + " WHERE task_id=%s ORDER BY id",
            (task_id,),
        )

        self.identities(rows, "id")

        for row in rows:
            require(valid_id(row.get("task_id")))
            require(row["task_id"] == task_id)

        return rows

    def identities(self, rows, field, zero=False):
        values = []

        for row in rows:
            value = row.get(field)

            if zero:
                require(type(value) is int
                        and 0 <= value < 2**64)
            else:
                require(valid_id(value))

            values.append(value)

        require(len(values) == len(set(values)))
        return tuple(sorted(values))

    def discover(self, task_id, driver_id):
        require(valid_id(task_id))
        require(valid_id(driver_id))

        assignments = self.task_rows(
            "task_assignments",
            "id, task_id, worker_id",
            task_id,
        )

        active = self.rows(
            "SELECT id, task_id, worker_id "
            "FROM task_assignments "
            "WHERE worker_id=%s AND status=%s "
            "ORDER BY id",
            (driver_id, "ACTIVE"),
        )

        active_ids = self.identities(active, "id")
        require(len(active_ids) <= 1)

        task_assignments = {
            row["id"]: row for row in assignments
        }

        for row in active:
            require(valid_id(row.get("task_id")))
            require(valid_id(row.get("worker_id")))
            require(row["worker_id"] == driver_id)

            if row["task_id"] == task_id:
                require(row["id"] in task_assignments)
                require(task_assignments[row["id"]] == row)
            else:
                require(row["id"] not in task_assignments)

        events = self.task_rows(
            "task_events", "id, task_id", task_id
        )

        cancellations = self.task_rows(
            "task_driver_cancellations",
            "id, task_id, driver_worker_id",
            task_id,
        )

        generations = self.rows(
            "SELECT task_id, offer_generation "
            "FROM task_offer_generations "
            "WHERE task_id=%s ORDER BY offer_generation",
            (task_id,),
        )

        for row in generations:
            require(valid_id(row.get("task_id")))
            require(row["task_id"] == task_id)

        generation_ids = self.identities(
            generations, "offer_generation", zero=True
        )

        require(bool(generation_ids))
        require(all(
            value == index
            for index, value in enumerate(generation_ids)
        ))

        grants = self.task_rows(
            "task_reassignment_authorizations",
            "id, task_id, driver_worker_id",
            task_id,
        )

        evidence = self.rows(
            "SELECT evidence_id, task_id, authorization_id "
            "FROM task_reassignment_authority_evidence "
            "WHERE task_id=%s ORDER BY evidence_id",
            (task_id,),
        )

        evidence_ids = self.identities(
            evidence, "evidence_id"
        )

        for row in evidence:
            require(valid_id(row.get("task_id")))
            require(row["task_id"] == task_id)

        grant_ids = self.identities(grants, "id")

        require(
            self.identities(evidence, "authorization_id")
            == grant_ids
        )

        offers = self.task_rows(
            "task_offers",
            "id, task_id, driver_worker_id",
            task_id,
        )

        worker_ids = required_worker_ids(
            task_id, driver_id, assignments,
            cancellations, grants, offers
        )

        assignment_ids = tuple(sorted(
            set(task_assignments) | set(active_ids)
        ))

        return MappingProxyType(dict(
            task_id=task_id,
            driver_worker_id=driver_id,
            worker_ids=worker_ids,
            assignment_ids=assignment_ids,
            active_driver_assignment_ids=active_ids,
            event_ids=self.identities(events, "id"),
            cancellation_ids=self.identities(
                cancellations, "id"
            ),
            generations=generation_ids,
            authorization_ids=grant_ids,
            authority_evidence_ids=evidence_ids,
            offer_ids=self.identities(offers, "id"),
        ))
