"""
utils.py — display formatting and curses drawing helpers
"""

import contextlib
import curses


def fmt_time(ms: int | float) -> str:
    """Format milliseconds as M:SS.ss or SS.ss. Infinity means DNF."""
    if ms == float("inf"):
        return "DNF"
    s = ms / 1000
    if s < 60:
        return f"{s:.2f}"
    m = int(s // 60)
    s = s % 60
    return f"{m}:{s:05.2f}"


def wrap_words(text: str, width: int) -> list[str]:
    """Wrap a string to lines of at most `width` chars, on word boundaries."""
    words = text.split()
    lines: list[str] = []
    line = ""
    for word in words:
        candidate = (line + " " + word).strip()
        if len(candidate) <= width:
            line = candidate
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines or [""]


# ---------------------------------------------------------------------------
# curses drawing helpers
# ---------------------------------------------------------------------------


def put(stdscr, row: int, col: int, text: str, attr: int = 0) -> None:
    """Draw text at (row, col), clipped to the screen; off-screen draws are ignored."""
    w = stdscr.getmaxyx()[1]
    with contextlib.suppress(curses.error):
        stdscr.addstr(row, col, text[: max(0, w - col)], attr)


def center(stdscr, row: int, text: str, attr: int = 0) -> None:
    """Draw text horizontally centred on the given row."""
    w = stdscr.getmaxyx()[1]
    put(stdscr, row, max(0, (w - len(text)) // 2), text, attr)


def pick_from_list(stdscr, title: str, labels: list[str], idx: int = 0) -> int | None:
    """
    Full-screen scrollable picker. Returns the chosen index, or None on ESC.
    Arrow keys / j/k to navigate, ENTER to confirm, ESC to cancel.
    """
    curses.curs_set(0)
    while True:
        _draw_list(stdscr, title, labels, idx)
        key = stdscr.getch()
        if key in (curses.KEY_UP, ord("k")):
            idx = max(0, idx - 1)
        elif key in (curses.KEY_DOWN, ord("j")):
            idx = min(len(labels) - 1, idx + 1)
        elif key in (curses.KEY_ENTER, 10, 13):
            return idx
        elif key == 27:  # ESC
            return None


def _draw_list(stdscr, title: str, labels: list[str], idx: int) -> None:
    stdscr.erase()
    h = stdscr.getmaxyx()[0]
    center(stdscr, 0, f"[ {title} ]", curses.A_BOLD)

    visible = h - 4
    start = max(0, idx - visible // 2)
    end = min(len(labels), start + visible)
    start = max(0, end - visible)

    for i, label in enumerate(labels[start:end], start=start):
        if i == idx:
            center(stdscr, 2 + i - start, "> " + label, curses.A_REVERSE)
        else:
            center(stdscr, 2 + i - start, label)

    center(
        stdscr, h - 1, "↑↓ / jk  navigate   ENTER  confirm   ESC  cancel", curses.A_DIM
    )
    stdscr.refresh()
