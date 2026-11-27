import random

from app.limits import LIMIT_RULES
from app.schemas import ReadingIn
from app.simulator import Monitor


def readings(count=5000, seed=1):
    """A fixed seed makes the "random" readings the same every run."""
    monitor = Monitor(random.Random(seed))
    return [monitor.next_reading() for _ in range(count)]


def test_normal_air_stays_below_the_strictest_limits_allowed():
    """Whatever limits a supervisor sets, normal air must never set off an alarm."""
    for reading in readings():
        assert reading["h2s"] < LIMIT_RULES["h2s_max"].lowest
        assert reading["lel"] < LIMIT_RULES["lel_max"].lowest
        assert reading["co"] < LIMIT_RULES["co_max"].lowest
        assert LIMIT_RULES["o2_min"].highest < reading["o2"] < LIMIT_RULES["o2_max"].lowest


def test_the_backend_accepts_every_reading():
    for reading in readings(500):
        ReadingIn(space_id=1, **reading)  # raises an error if anything is invalid


def test_levels_drift_smoothly():
    oxygen = [reading["o2"] for reading in readings()]

    biggest_step = max(abs(after - before) for before, after in zip(oxygen, oxygen[1:]))

    assert biggest_step < 0.5
    assert len(set(oxygen)) > 3  # but they do move
