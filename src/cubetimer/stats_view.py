"""
stats_view.py — full stats screen using pandas for rolling averages
Press s from the main timer to open; any key to return.
"""

import curses

from .common import DNF
from .common import RECORDS_FILE
from .utils import center
from .utils import fmt_time
from .utils import put


try:
    import pandas as pd

    _PANDAS = True
except ImportError:
    _PANDAS = False


def _load_df(puzzle_key: str):
    """Load CSV into a DataFrame filtered by puzzle, return None if unavailable."""
    if not _PANDAS or not RECORDS_FILE.exists():
        return None
    df = pd.read_csv(RECORDS_FILE, parse_dates=["timestamp"])
    df = df[df["puzzle"] == puzzle_key].copy()
    if df.empty:
        return None
    df = df.sort_values("timestamp").reset_index(drop=True)
    # Older CSVs may lack a penalty column (records._migrate_schema fixes on next save)
    df["dnf"] = df["penalty"].eq(DNF) if "penalty" in df else False
    # DNF counts as infinity for rolling averages
    df["eff_ms"] = df["time_ms"].astype(float).where(~df["dnf"], float("inf"))

    def trimmed_avg(series):
        if len(series) < 3:
            return None
        s = sorted(series)
        return sum(s[1:-1]) / (len(s) - 2)

    # pandas rolling() turns any window containing inf into NaN, so slice by hand
    eff = df["eff_ms"].tolist()
    for n in (5, 12, 50, 100):
        df[f"ao{n}"] = [
            trimmed_avg(eff[i - n + 1 : i + 1]) if i >= n - 1 else None
            for i in range(len(eff))
        ]
    df["mo3"] = [
        sum(eff[i - 2 : i + 1]) / 3 if i >= 2 else None for i in range(len(eff))
    ]

    return df


def _summary_line(df, blind: bool) -> str:
    valid = df.loc[~df["dnf"], "time_ms"]
    count = len(df)
    dnfs = int(df["dnf"].sum())
    if valid.empty:
        return f"solves: {count}   dnfs: {dnfs}"
    best = fmt_time(valid.min())
    worst = fmt_time(valid.max())
    mean = fmt_time(valid.mean())
    dnf_part = f"   dnfs: {dnfs}" if dnfs else ""
    if blind:
        dnf_part += f"   dnf rate: {dnfs / count:.0%}"
    return f"solves: {count}{dnf_part}   best: {best}   worst: {worst}   mean: {mean}"


def _averages_line(df, blind: bool) -> str:
    """Current rolling averages (last window)."""
    cols = ["mo3"] if blind else []
    cols += ["ao5", "ao12", "ao50", "ao100"]
    parts = []
    for col in cols:
        values = df[col].dropna()
        if not values.empty:
            parts.append(f"{col}: {fmt_time(values.iloc[-1])}")
    return "  ".join(parts)


def _draw_table(stdscr, df, row: int) -> None:
    """Recent solves, as many as fit below `row`."""
    h, w = stdscr.getmaxyx()
    col_w = min(w - 2, 72)
    left = max(0, (w - col_w) // 2)
    header = f"{'#':>4}  {'time':>8}  {'ao5':>8}  {'ao12':>9}  {'timestamp':<19}"
    put(stdscr, row, left, header, curses.A_DIM)
    put(stdscr, row + 1, left, "─" * col_w, curses.A_DIM)
    row += 2

    tail = df.tail(h - row - 2)
    for i, (_, r) in enumerate(tail.iterrows()):
        idx = int(r.name) + 1
        t = "DNF" if r["dnf"] else fmt_time(r["time_ms"])
        ao5 = fmt_time(r["ao5"]) if pd.notna(r["ao5"]) else "—"
        ao12 = fmt_time(r["ao12"]) if pd.notna(r["ao12"]) else "—"
        ts = str(r["timestamp"])[:19]
        put(stdscr, row + i, left, f"{idx:>4}  {t:>8}  {ao5:>8}  {ao12:>9}  {ts:<19}")


def _draw_stats(
    stdscr, puzzle_key: str, puzzle_label: str, blind: bool = False
) -> None:
    stdscr.erase()
    h = stdscr.getmaxyx()[0]
    curses.curs_set(0)

    center(stdscr, 0, f"[ stats — {puzzle_label} ]", curses.A_BOLD)
    center(stdscr, h - 1, "any key to return", curses.A_DIM)

    df = _load_df(puzzle_key) if _PANDAS else None
    if not _PANDAS:
        center(stdscr, 2, "pandas not installed  →  pip install pandas")
    elif df is None:
        center(stdscr, 2, "no solves recorded yet for this puzzle")
    else:
        center(stdscr, 2, _summary_line(df, blind))
        row = 4
        averages = _averages_line(df, blind)
        if averages:
            center(stdscr, row, averages)
            row += 2
        _draw_table(stdscr, df, row)

    stdscr.refresh()


def show_stats(stdscr, puzzle_key: str, puzzle_label: str, blind: bool = False) -> None:
    """Block until any key pressed, drawing the stats screen."""
    _draw_stats(stdscr, puzzle_key, puzzle_label, blind)
    stdscr.nodelay(False)
    stdscr.getch()
    stdscr.nodelay(True)
    stdscr.timeout(50)
