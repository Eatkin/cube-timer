"""
records.py — CSV persistence and solve stats
"""

import csv
from datetime import datetime

from .common import CSV_FIELDS
from .common import RECORDS_FILE


DNF = float("inf")


# ---------------------------------------------------------------------------
# I/O
# ---------------------------------------------------------------------------


def is_dnf(record: dict) -> bool:
    return record.get("dnf") == "1"


def _write_all(rows: list[dict]) -> None:
    with open(RECORDS_FILE, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def _migrate_schema() -> None:
    """Rewrite a pre-DNF CSV so its header includes the dnf column."""
    if not RECORDS_FILE.exists():
        return
    with open(RECORDS_FILE, newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or "dnf" in reader.fieldnames:
            return
        rows = list(reader)
    _write_all(rows)


def load_records(puzzle_key: str | None = None) -> list[dict]:
    """Load all records, optionally filtered by puzzle key."""
    if not RECORDS_FILE.exists():
        return []
    with open(RECORDS_FILE, newline="") as f:
        rows = list(csv.DictReader(f))
    if puzzle_key:
        rows = [r for r in rows if r.get("puzzle") == puzzle_key]
    return rows


def save_record(
    puzzle_key: str, scramble: str, elapsed_ms: int, dnf: bool = False
) -> None:
    _migrate_schema()
    exists = RECORDS_FILE.exists()
    with open(RECORDS_FILE, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow(
            {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "puzzle": puzzle_key,
                "time_ms": elapsed_ms,
                "scramble": scramble,
                "dnf": "1" if dnf else "0",
            }
        )


def _last_index(rows: list[dict], puzzle_key: str) -> int | None:
    for i in range(len(rows) - 1, -1, -1):
        if rows[i].get("puzzle") == puzzle_key:
            return i
    return None


def delete_last_record(puzzle_key: str) -> dict | None:
    """Delete the most recent record for the given puzzle. Returns deleted row or None."""
    all_records = load_records()
    idx = _last_index(all_records, puzzle_key)
    if idx is None:
        return None
    removed = all_records.pop(idx)
    _write_all(all_records)
    return removed


def toggle_last_dnf(puzzle_key: str) -> bool | None:
    """Flip DNF on the most recent record. Returns the new state, or None if no record."""
    all_records = load_records()
    idx = _last_index(all_records, puzzle_key)
    if idx is None:
        return None
    new_state = not is_dnf(all_records[idx])
    all_records[idx]["dnf"] = "1" if new_state else "0"
    _write_all(all_records)
    return new_state


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------


def _trimmed_avg(times: list[float]) -> float | None:
    """WCA-style trimmed mean: drop best and worst. DNF (inf) counts as worst,
    so two or more DNFs in the window make the average a DNF."""
    if len(times) < 3:
        return None
    trimmed = sorted(times)[1:-1]
    return sum(trimmed) / len(trimmed)


def _mo3(times: list[float]) -> float | None:
    """Mean of 3 over the last three solves. Any DNF makes it a DNF (inf)."""
    if len(times) < 3:
        return None
    return sum(times[-3:]) / 3


def compute_stats(records: list[dict]) -> dict:
    if not records:
        return {"count": 0}

    # DNF solves are inf for averages, excluded from best/worst/mean
    times = [DNF if is_dnf(r) else int(r["time_ms"]) for r in records]
    valid = [t for t in times if t != DNF]

    count = len(times)
    return {
        "count": count,
        "dnfs": count - len(valid),
        "best": min(valid) if valid else None,
        "worst": max(valid) if valid else None,
        "mean": sum(valid) / len(valid) if valid else None,
        "mo3": _mo3(times),
        "dnf_rate": (count - len(valid)) / count,
        "ao5": _trimmed_avg(times[-5:]) if count >= 5 else None,
        "ao12": _trimmed_avg(times[-12:]) if count >= 12 else None,
        "ao50": _trimmed_avg(times[-50:]) if count >= 50 else None,
        "ao100": _trimmed_avg(times[-100:]) if count >= 100 else None,
    }
