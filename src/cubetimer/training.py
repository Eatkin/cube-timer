"""
training.py — training mode picker
Same scrollable pattern as the puzzle picker.
"""

from .common import TRAINING_MODES
from .common import TrainingMode
from .utils import pick_from_list


def select_training(stdscr, current_key: str | None) -> TrainingMode | str | None:
    """
    Full-screen training mode picker.
    Returns the chosen TrainingMode, None for "no training", or "cancel" on ESC.
    """
    # "no training" is index 0, actual modes start at 1
    items: list[TrainingMode | None] = [None, *TRAINING_MODES]
    idx = next((i for i, t in enumerate(items) if t and t.key == current_key), 0)
    labels = [t.label if t else "— no training (full solve) —" for t in items]
    chosen = pick_from_list(stdscr, "training mode", labels, idx)
    return "cancel" if chosen is None else items[chosen]
