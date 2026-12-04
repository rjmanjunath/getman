"""GETMAN V1 immutable public reference ID formatting."""

from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

PREFIXES = {
    "vendor": "VEN",
    "driver": "DRV",
    "technician": "TEC",
    "auction": "AUC",
    "gas_task": "GAS",
    "service_task": "SRV",
    "gas_invoice": "GIN",
    "service_invoice": "SIN",
    "payout": "PAY",
}


def generate_public_id(record_type: str, record_id: int,
                       created_at: datetime) -> str:
    if record_type not in PREFIXES:
        raise ValueError("Unsupported record type.")

    if type(record_id) is not int or record_id <= 0:
        raise ValueError("Record ID must be a positive integer.")

    if not isinstance(created_at, datetime):
        raise ValueError("Creation timestamp must be a datetime.")

    if created_at.tzinfo is None:
        raise ValueError("Creation timestamp must include timezone.")

    local_date = created_at.astimezone(IST).strftime("%Y%m%d")
    suffix = f"{record_id:06d}"

    return f"{PREFIXES[record_type]}-{local_date}-{suffix}"
