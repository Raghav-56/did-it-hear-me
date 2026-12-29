"""When to ask again.

Five steps, each roughly doubling the wait. A good answer moves a card up one
step, a partial one keeps it where it is, and a blank sends it back to tomorrow.
"""

from __future__ import annotations

from datetime import date, timedelta

STEPS = (1, 3, 7, 16, 35)


def after(step: int, level: int, today: date) -> tuple[int, date]:
    """Next step and due day, from a recall level of 0 (nothing) to 3 (all of it).

    A new card starts at step -1.
    """
    if level >= 2:
        step = min(step + 1, len(STEPS) - 1)
    elif level == 1:
        step = max(step, 0)
    else:
        step = 0
    return step, today + timedelta(days=STEPS[step])
