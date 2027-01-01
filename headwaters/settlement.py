"""Read-only checks for five-day archives and first-available observations."""
from datetime import date
import hashlib
import math
import re

from daily import read
from feeds import DAY, csv_text
from forecast_calendar import GAP
from regional import DAYS

SCHEMA = "runoff-13-v1"
ERRORS = (ValueError, TypeError, OSError, KeyError, IndexError, RuntimeError)


def archive_rows(directory, site, today, version, *, weights=None, base=None):
    """Reject a mixed series before pooling errors. Never filter bad rows silently."""
    records = []
    for path in sorted(directory.glob("*.json")):
        row = read(path)
        if path.stem != row["issue"] or date.fromisoformat(row["issue"]) > today:
            raise ValueError("Invalid archived issue date")
        check(row, site, version, weights=weights, base=base)
        records.append(row)
    return records


def check(row, site, version, *, weights=None, base=None):
    issue = date.fromisoformat(row["issue"])
    dates = [str(issue + i * DAY) for i in range(1, DAYS + 1)]
    # Launch files predate explicit schema tags. Their versioned paths and
    # fixed layout identify them. New issues must declare both fields.
    launch = row["issue"] == "2027-01-01"
    if (row["site"] != site or row["dates"] != dates
            or row["cutoff"] != str(issue - GAP * DAY)
            or row.get("version", version if launch else None) != version
            or row.get("schema", SCHEMA if launch else None) != SCHEMA
            or not re.fullmatch("[0-9a-f]{64}", row["snapshot"])):
        raise ValueError("Mismatched site, schedule, version or inputs")
    if weights is None:
        from melt import NAMES
        curves = [row["models"][k][field] for k in NAMES for field in ("flow", "lower", "upper")]
    else:
        if row["weights"] != weights:
            raise ValueError("Incompatible parameters")
        curves = [row["shared"], row["trees"]]
        if base is None:
            from melt import VERSION as runoff
            if row["runoffVersion"] != runoff:
                raise ValueError("Incompatible runoff version")
        else:
            if row["base"] != base or [d[0] for d in row["weather"]["days"]] != dates:
                raise ValueError("Incompatible encoder or weather dates")
            curves.append(row["adjusted"])
    if any(len(c) != DAYS or not all(math.isfinite(v) and v >= 0 for v in c) for c in curves):
        raise ValueError("Incomplete or nonfinite predictions")


def preserve_inputs(directory, rows, record):
    """Archive exact model inputs once. Git stores deltas across similar daily files."""
    payload = csv_text(rows).encode()
    if hashlib.sha256(payload).hexdigest() != record["snapshot"]:
        raise ValueError("Mismatched input snapshot")
    path = directory / "snapshots" / (record["issue"] + ".csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError("Conflicting snapshot")
    else:
        with path.open("xb") as out:
            out.write(payload)


def available(seen, today):
    limit = today - GAP * DAY
    return {day: value for day, value in seen.items() if date.fromisoformat(day) <= limit}


def overdue(records, seen, today):
    cutoff = str(today - GAP * DAY)
    return sorted({d for r in records for d in r["dates"] if d <= cutoff and d not in seen})
