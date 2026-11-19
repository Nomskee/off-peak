"""Switches for planted defects.

The BUGS environment variable is a comma-separated list of defect names, for example
BUGS=dst,tou_boundary. An empty or missing BUGS means the API behaves correctly.
"""

import os

KNOWN_BUGS = frozenset(
    {
        "dst",
        "tou_boundary",
        "energy_gap",
        "utc_day",
        "role",
        "chart_utc",
        "leak",
        "flaky",
        "slow_energy",
    }
)


def active_bugs() -> set[str]:
    """Return the known defect names switched on in the BUGS environment variable."""
    raw = os.getenv("BUGS", "")
    names = {name.strip() for name in raw.split(",") if name.strip()}
    return names & KNOWN_BUGS


def is_on(name: str) -> bool:
    """True if the planted defect called `name` is switched on."""
    return name in active_bugs()
