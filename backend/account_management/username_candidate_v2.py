"""Generate editable GETMAN username suggestions."""

import re
import unicodedata


def username_candidate(full_name, suffix=0):

    if type(full_name) is not str or not full_name.strip():
        raise ValueError("Full name required")

    if type(suffix) is not int or not 0 <= suffix <= 999999:
        raise ValueError("Invalid username suffix")

    normalized = unicodedata.normalize(
        "NFKD", full_name
    )

    normalized = normalized.encode(
        "ascii", "ignore"
    ).decode("ascii").lower()

    base = re.sub(
        r"[^a-z0-9]+", ".", normalized
    ).strip(".")

    if len(base) < 3:
        base = "user" + ("." + base if base else "")

    ending = f".{suffix}" if suffix else ""

    base = base[:100-len(ending)].rstrip(".")

    return base + ending
