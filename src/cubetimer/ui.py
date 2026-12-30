"""
ui.py — curses TUI: timer loop and puzzle picker
"""

import curses
import time

from .common import DEFAULT_PUZZLE_KEY
from .common import PUZZLE_KEYS
from .common import PUZZLES
from .common import Puzzle
from .common import TrainingMode
from .records import compute_stats
from .records import delete_last_record
from .records import is_dnf
from .records import load_records
from .records import migrate_schema
from .records import save_record
from .records import toggle_dnf_last_record
from .stats_view import show_stats
from .training import select_training
from .utils import center
from .utils import fmt_time
from .utils import pick_from_list
from .utils import wrap_words


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _active_scramble_fn(puzzle: Puzzle, training: TrainingMode | None):
    return training.scramble_fn if training else puzzle.scramble_fn


def _csv_key(puzzle: Puzzle, training: TrainingMode | None) -> str:
    return f"{puzzle.key}:{training.key}" if training else puzzle.key


def _header(puzzle: Puzzle, training: TrainingMode | None) -> str:
    if training:
        return f"[ cubetimer — {puzzle.label} / {training.label} ]"
    return f"[ cubetimer — {puzzle.label} ]"


# ---------------------------------------------------------------------------
# Puzzle selector (scrollable list)
# ---------------------------------------------------------------------------


def select_puzzle(stdscr, current_key: str) -> str:
    """Full-screen puzzle picker. Returns the chosen puzzle key (unchanged on ESC)."""
    idx = next((i for i, p in enumerate(PUZZLES) if p.key == current_key), 0)
    chosen = pick_from_list(stdscr, "select puzzle", [p.label for p in PUZZLES], idx)
    return current_key if chosen is None else PUZZLES[chosen].key


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------


def _timer_text(state: dict) -> tuple[str, int]:
    """The big timer readout and its attribute."""
    hidden: bool = state["timer_hidden"]
    if state["phase"] == "running":
        elapsed = int((time.perf_counter() - state["start"]) * 1000)
        return ("??" if hidden else fmt_time(elapsed)), curses.A_BOLD

    attr = curses.A_BOLD if state["phase"] == "stopped" else curses.A_DIM
    ms = state["last_time"]
    if ms is None:
        return "0.00", attr
    if hidden:
        return "??", attr
    if state["last_dnf"]:
        return f"DNF ({fmt_time(ms)})", attr
    return fmt_time(ms), attr


def _stats_text(stats: dict, puzzle: Puzzle, hidden: bool) -> str:
    """One-line summary of the session stats shown under the timer."""
    parts = [f"solves: {stats['count']}"]
    if hidden:
        return "  ".join(parts)
    if stats.get("dnfs"):
        parts.append(f"dnfs: {stats['dnfs']}")
    if stats.get("best") is not None:
        parts.append(f"best: {fmt_time(stats['best'])}")
    if puzzle.blind:
        if stats.get("mo3") is not None:
            parts.append(f"mo3: {fmt_time(stats['mo3'])}")
        parts.append(f"dnf rate: {stats['dnf_rate']:.0%}")
    for key in ("ao5", "ao12"):
        if stats.get(key) is not None:
            parts.append(f"{key}: {fmt_time(stats[key])}")
    return "  ".join(parts)


def _hint_text(state: dict) -> str:
    phase = state["phase"]
    if phase == "running":
        return "SPACE stop"
    timer_label = "unhide" if state["timer_hidden"] else "hide"
    training_label = "training ✓" if state["training"] else "training"
    space = "start" if phase == "idle" else "next"
    return (
        f"SPACE {space}  |  p puzzle  |  t {training_label}  |  s stats"
        f"  |  h {timer_label}  |  f dnf  |  d del  |  q quit"
    )


def _draw_timer(stdscr, state: dict) -> None:
    stdscr.erase()
    h, w = stdscr.getmaxyx()

    center(stdscr, 0, _header(state["puzzle"], state["training"]), curses.A_BOLD)

    # Scramble (relays have one line per event)
    lines = [
        line
        for scramble in state["scramble"].split("\n")
        for line in wrap_words(scramble, w - 4)
    ]
    for i, line in enumerate(lines):
        center(stdscr, 2 + i, line)

    # Timer
    timer_row = 2 + len(lines) + 2
    display, attr = _timer_text(state)
    center(stdscr, timer_row, f"  {display}  ", attr)

    # Stats row
    if state["stats"].get("count", 0) > 0:
        stats_line = _stats_text(state["stats"], state["puzzle"], state["timer_hidden"])
        center(stdscr, timer_row + 2, stats_line)

    if state.get("message"):
        center(stdscr, h - 3, state["message"], curses.A_DIM)

    center(stdscr, h - 1, _hint_text(state), curses.A_DIM)
    stdscr.refresh()


# ---------------------------------------------------------------------------
# Key handlers
# ---------------------------------------------------------------------------


def _current_key(state: dict) -> str:
    return _csv_key(state["puzzle"], state["training"])


def _refresh_stats(state: dict) -> None:
    state["stats"] = compute_stats(load_records(_current_key(state)))


def _new_session(state: dict) -> None:
    """Reset after the puzzle or training mode changes."""
    state["scramble"] = _active_scramble_fn(state["puzzle"], state["training"])()
    state["phase"] = "idle"
    state["last_time"] = None
    state["last_dnf"] = False
    state["timer_hidden"] = state["puzzle"].hide_by_default
    _refresh_stats(state)


def _on_space(stdscr, state: dict) -> None:
    if state["phase"] == "idle":
        state["phase"] = "running"
        state["start"] = time.perf_counter()

    elif state["phase"] == "running":
        elapsed_ms = int((time.perf_counter() - state["start"]) * 1000)
        state["last_time"] = elapsed_ms
        state["last_dnf"] = False
        state["phase"] = "stopped"
        save_record(_current_key(state), state["scramble"], elapsed_ms)
        _refresh_stats(state)

    else:  # stopped
        state["scramble"] = _active_scramble_fn(state["puzzle"], state["training"])()
        state["phase"] = "idle"


def _on_dnf(stdscr, state: dict) -> None:
    updated = toggle_dnf_last_record(_current_key(state))
    if not updated:
        state["message"] = "nothing to DNF"
        return
    _refresh_stats(state)
    dnf = is_dnf(updated)
    if state["last_time"] is not None:
        state["last_dnf"] = dnf
    time_str = fmt_time(int(updated["time_ms"]))
    state["message"] = f"DNF: {time_str}" if dnf else f"DNF removed: {time_str}"


def _on_puzzle(stdscr, state: dict) -> None:
    new_key = select_puzzle(stdscr, state["puzzle"].key)
    state["puzzle"] = PUZZLE_KEYS[new_key]
    state["training"] = None  # clear training on puzzle change
    _new_session(state)
    stdscr.timeout(50)


def _on_training(stdscr, state: dict) -> None:
    result = select_training(
        stdscr, state["training"].key if state["training"] else None
    )
    if result != "cancel":
        # Revert to 3x3 as training is ONLY for that
        state["puzzle"] = PUZZLE_KEYS[DEFAULT_PUZZLE_KEY]
        state["training"] = result  # None = cleared, TrainingMode = active
        _new_session(state)
    stdscr.timeout(50)


def _on_stats(stdscr, state: dict) -> None:
    show_stats(
        stdscr,
        _current_key(state),
        _header(state["puzzle"], state["training"]).strip("[ ]"),
        blind=state["puzzle"].blind,
    )


def _on_delete(stdscr, state: dict) -> None:
    removed = delete_last_record(_current_key(state))
    if not removed:
        state["message"] = "nothing to delete"
        return
    _refresh_stats(state)
    state["message"] = (
        "deleted: DNF"
        if is_dnf(removed)
        else f"deleted: {fmt_time(int(removed['time_ms']))}"
    )


def _on_hide(stdscr, state: dict) -> None:
    state["timer_hidden"] = not state["timer_hidden"]


# key -> (handler, allowed while the timer is running)
_HANDLERS = {
    " ": (_on_space, True),
    "f": (_on_dnf, False),
    "p": (_on_puzzle, False),
    "t": (_on_training, False),
    "s": (_on_stats, False),
    "d": (_on_delete, False),
    "h": (_on_hide, True),
}


# ---------------------------------------------------------------------------
# Main timer loop
# ---------------------------------------------------------------------------


def run_timer(stdscr) -> None:
    curses.use_default_colors()
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.timeout(50)

    puzzle = PUZZLE_KEYS[DEFAULT_PUZZLE_KEY]
    migrate_schema()

    state: dict = {
        "phase": "idle",
        "puzzle": puzzle,
        "training": None,
        "scramble": puzzle.scramble_fn(),
        "start": None,
        "last_time": None,
        "last_dnf": False,
        "stats": compute_stats(load_records(puzzle.key)),
        "message": None,
        "timer_hidden": puzzle.hide_by_default,
    }

    while True:
        _draw_timer(stdscr, state)
        key = stdscr.getch()
        if key == -1:
            continue

        state["message"] = None
        char = chr(key).lower() if 0 <= key < 256 else ""
        if char == "q":
            break
        handler, while_running = _HANDLERS.get(char, (None, False))
        if handler and (while_running or state["phase"] != "running"):
            handler(stdscr, state)


def main():
    curses.wrapper(run_timer)


if __name__ == "__main__":
    main()
