"""Default settings for a space, and how far a supervisor may change them.

The alarm limits can always be made stricter. They cannot be loosened past the
"highest"/"lowest" values here, so a typing mistake (say 100 instead of 10)
cannot quietly switch an alarm off.

Where the outer values come from (OSHA general industry rules):
- O2 below 19.5% or above 23.5%, or gas above 10% LEL, is a "hazardous
  atmosphere" in a permit-required confined space (29 CFR 1910.146).
- H2S ceiling of 20 ppm and CO limit of 50 ppm (29 CFR 1910.1000).

Normal air is about 20.9% oxygen, so the O2 limits must leave that value safe.
Your own site or regulator may be stricter. Check before relying on these.
"""

from decimal import Decimal

from pydantic import BaseModel


class LimitRule(BaseModel):
    label: str
    unit: str
    # "int | float" keeps whole numbers whole: 2 people, not 2.0
    default: int | float
    lowest: int | float
    highest: int | float
    step: int | float


LIMIT_RULES: dict[str, LimitRule] = {
    "max_entrants": LimitRule(
        label="Max entrants", unit="people", default=2, lowest=1, highest=50, step=1
    ),
    "check_in_minutes": LimitRule(
        label="Check-in interval", unit="minutes", default=15, lowest=1, highest=60, step=1
    ),
    "h2s_max": LimitRule(
        label="H2S alarm at or above", unit="ppm", default=10, lowest=1, highest=20, step=0.1
    ),
    "o2_min": LimitRule(
        label="O2 alarm below", unit="%", default=19.5, lowest=19.5, highest=20.5, step=0.1
    ),
    "o2_max": LimitRule(
        label="O2 alarm above", unit="%", default=23.5, lowest=21.5, highest=23.5, step=0.1
    ),
    "lel_max": LimitRule(
        label="LEL alarm at or above", unit="%", default=10, lowest=1, highest=10, step=0.1
    ),
    "co_max": LimitRule(
        label="CO alarm at or above", unit="ppm", default=35, lowest=1, highest=50, step=0.1
    ),
}


def exact(number: float) -> Decimal:
    """Turn 19.5 into exactly 19.5."""
    return Decimal(str(number))
