from pathlib import Path
import re

SOURCE = (
    Path(__file__).resolve().parents[1]
    / "services/driver_claim_v5.py"
).read_text()


def normalize(sql):
    return " ".join(sql.split())


def test_vendor_lock_precedes_authoritative_task_lock():
    sql = normalize(SOURCE)

    vendor = sql.index(
        "FROM vendors WHERE id = :vendor_id FOR UPDATE"
    )

    task = sql.index(
        "FROM tasks WHERE id = :task_id FOR UPDATE"
    )

    assert vendor < task


def test_preliminary_task_lookup_is_not_locked():
    sql = normalize(SOURCE)

    preliminary = sql.index(
        "SELECT vendor_id FROM tasks WHERE id = :task_id"
    )

    vendor = sql.index(
        "FROM vendors WHERE id = :vendor_id FOR UPDATE"
    )

    assert preliminary < vendor


def test_authoritative_task_is_revalidated():
    assert 'task["vendor_id"] != vendor["id"]' in SOURCE


def test_vendor_approval_is_checked():
    assert 'vendor["status"] != "APPROVED"' in SOURCE
