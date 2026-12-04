"""Static safety checks for GETMAN driver claim V5.

These do not replace real MySQL concurrency tests.
"""

from pathlib import Path
import ast
import re

SOURCE = (
    Path(__file__).resolve().parents[1]
    / "services/driver_claim_v5.py"
).read_text()


def test_v5_python_syntax():
    ast.parse(SOURCE)


def test_vendor_lock_precedes_task_lock():
    vendor_matches = list(re.finditer(
        r"FROM\\s+vendors\\s+WHERE\\s+id\\s*=\\s*:vendor_id"
        r"\\s+FOR\\s+UPDATE",
        SOURCE,
        re.IGNORECASE,
    ))
    task_matches = list(re.finditer(
        r"FROM\\s+tasks\\s+WHERE\\s+id\\s*=\\s*:task_id"
        r"\\s+FOR\\s+UPDATE",
        SOURCE,
        re.IGNORECASE,
    ))

    assert len(vendor_matches) == 1
    assert len(task_matches) == 1
    assert vendor_matches[0].start() < task_matches[0].start()


def test_preliminary_lookup_and_revalidation():
    assert "preliminary = conn.execute(" in SOURCE
    assert 'task["vendor_id"] != vendor["id"]' in SOURCE


def test_suspended_vendor_blocked():
    assert 'vendor["status"] != "APPROVED"' in SOURCE


def test_claim_updates_remain_guarded():
    assert 'require_one_row(update_result, "Accept offer")' in SOURCE
    assert 'require_one_row(update_result, "Mark driver busy")' in SOURCE
    assert 'require_one_row(update_result, "Assign task")' in SOURCE


def test_existing_transaction_and_event():
    assert "with engine.begin() as conn:" in SOURCE
    assert "'DRIVER_CLAIMED'" in SOURCE
