import random

import pytest

from app import simulator
from app.limits import LIMIT_RULES
from app.schemas import ReadingIn
from app.simulator import DANGER_EVENTS, NORMAL_AIR, Monitor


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


# Danger events

LOOSEST_LIMIT = {  # the most lenient limit a supervisor may set, for each event
    "h2s": ("h2s", lambda level: level >= LIMIT_RULES["h2s_max"].highest),
    "lel": ("lel", lambda level: level >= LIMIT_RULES["lel_max"].highest),
    "co": ("co", lambda level: level >= LIMIT_RULES["co_max"].highest),
    "o2-low": ("o2", lambda level: level < LIMIT_RULES["o2_min"].lowest),
    "o2-high": ("o2", lambda level: level > LIMIT_RULES["o2_max"].highest),
}


@pytest.mark.parametrize("event", sorted(DANGER_EVENTS))
def test_danger_events_beat_even_the_loosest_limits_within_30_seconds(event):
    gas, is_dangerous = LOOSEST_LIMIT[event]
    monitor = Monitor(random.Random(1))

    levels = [monitor.next_reading(event)[gas] for _ in range(15)]  # 15 x 2s

    assert is_dangerous(levels[-1])
    assert not is_dangerous(levels[0])  # it rises over time, it does not jump


@pytest.mark.parametrize("event", sorted(DANGER_EVENTS))
def test_levels_drift_back_to_normal_after_an_event(event):
    gas, _ = LOOSEST_LIMIT[event]
    monitor = Monitor(random.Random(1))
    for _ in range(30):
        monitor.next_reading(event)

    after = [monitor.next_reading()[gas] for _ in range(40)]

    normal = NORMAL_AIR[gas]
    assert not normal.lowest <= after[0] <= normal.highest  # not straight back
    assert normal.lowest <= after[-1] <= normal.highest


@pytest.mark.parametrize("event", sorted(DANGER_EVENTS))
def test_danger_readings_are_accepted_by_the_backend(event):
    monitor = Monitor(random.Random(1))
    for _ in range(50):
        ReadingIn(space_id=1, **monitor.next_reading(event))


# Commands


@pytest.fixture
def state_file(tmp_path, monkeypatch):
    path = tmp_path / "state.json"
    monkeypatch.setattr(simulator, "STATE_FILE", path)
    return path


def test_danger_for_one_space(state_file):
    simulator.main(["danger", "h2s", "--space", "  Tank 7 "])

    state = simulator.load_state()
    assert simulator.event_for(state, "TANK 7") == "h2s"
    assert simulator.event_for(state, "Tank 8") is None


def test_danger_for_every_space(state_file):
    simulator.main(["danger", "co"])

    assert simulator.event_for(simulator.load_state(), "Tank 8") == "co"


def test_silence_and_calm(state_file):
    simulator.main(["silence", "--space", "Tank 7"])
    simulator.main(["danger", "lel"])
    assert simulator.is_silent(simulator.load_state(), "Tank 7")

    simulator.main(["calm", "--space", "Tank 7"])
    state = simulator.load_state()
    assert not simulator.is_silent(state, "Tank 7")
    assert simulator.event_for(state, "Tank 7") == "lel"  # the every-space event remains

    simulator.main(["calm"])
    assert simulator.load_state() == {"events": {}, "silent": []}


def test_unknown_event_is_refused(state_file):
    with pytest.raises(SystemExit):
        simulator.main(["danger", "radon"])


def test_a_broken_state_file_means_normal_air(state_file):
    state_file.write_text("{not json")

    assert simulator.load_state() == {"events": {}, "silent": []}
