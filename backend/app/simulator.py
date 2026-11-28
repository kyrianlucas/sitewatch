"""Pretend gas monitors: one for every confined space, sending readings every 2 seconds.

Docker Compose runs it for you, as the "simulator" service. It needs:
- SENSOR_API_KEY: the same key the backend has
- BACKEND_URL: where the backend is, for example http://backend:8000

Normally every reading is safe air. To test the alarms, start a danger event
from another terminal (leave out --space to affect every space):

    docker compose exec simulator python -m app.simulator danger h2s --space "Tank 7"
    docker compose exec simulator python -m app.simulator silence --space "Tank 7"
    docker compose exec simulator python -m app.simulator calm
    docker compose exec simulator python -m app.simulator status

Those commands write to a small state file, which the running simulator reads
before each round of readings.
"""

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

SEND_EVERY_SECONDS = 2.0
REQUEST_TIMEOUT_SECONDS = 5.0
STATE_FILE = Path(os.environ.get("SIMULATOR_STATE_FILE", "/tmp/sitewatch-simulator.json"))
EVERY_SPACE = "*"


@dataclass(frozen=True)
class GasModel:
    """How one gas behaves."""

    usual: float  # the level it drifts towards
    wobble: float  # how much it moves at random each step
    lowest: float
    highest: float


# Normal levels stay below the strictest limit a supervisor is allowed to set
# (see limits.py), so normal air never sets off an alarm, whatever the limits.
NORMAL_AIR = {
    "h2s": GasModel(usual=0.2, wobble=0.15, lowest=0.0, highest=0.9),  # ppm
    "o2": GasModel(usual=20.9, wobble=0.05, lowest=20.6, highest=21.4),  # %
    "lel": GasModel(usual=0.3, wobble=0.2, lowest=0.0, highest=0.9),  # %
    "co": GasModel(usual=0.4, wobble=0.2, lowest=0.0, highest=0.9),  # ppm
}

# Each danger event pushes one gas towards a dangerous level, and holds it there.
# Every target is past the loosest limit a supervisor is allowed to set.
DANGER_EVENTS = {
    "h2s": ("h2s", GasModel(usual=30.0, wobble=1.0, lowest=0.0, highest=60.0)),
    "o2-low": ("o2", GasModel(usual=17.5, wobble=0.1, lowest=15.0, highest=21.4)),
    "o2-high": ("o2", GasModel(usual=24.5, wobble=0.1, lowest=20.6, highest=26.0)),
    "lel": ("lel", GasModel(usual=25.0, wobble=1.0, lowest=0.0, highest=60.0)),
    "co": ("co", GasModel(usual=70.0, wobble=2.0, lowest=0.0, highest=150.0)),
}

# Each step, move this share of the way towards the usual level. Levels take a
# few readings to rise and fall, like real gas.
PULL = 0.2


class Monitor:
    """The gas monitor in one space. Remembers its last levels, so readings drift smoothly."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.levels = {gas: model.usual for gas, model in NORMAL_AIR.items()}

    def next_reading(self, event: str | None = None) -> dict[str, float]:
        models = dict(NORMAL_AIR)
        if event:
            gas, model = DANGER_EVENTS[event]
            models[gas] = model
        for gas, model in models.items():
            level = self.levels[gas]
            new_level = level + PULL * (model.usual - level) + self.rng.gauss(0, model.wobble)
            # Stay inside the model's range, but if we are outside it (an event just
            # ended), only drift back towards it, rather than jumping straight back
            low, high = min(model.lowest, level), max(model.highest, level)
            self.levels[gas] = min(max(new_level, low), high)
        # One decimal place, like a real monitor's display
        return {gas: round(level, 1) for gas, level in self.levels.items()}


# The state file: which spaces have danger events or silent monitors


def load_state() -> dict:
    try:
        state = json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        state = {}
    return {"events": state.get("events", {}), "silent": state.get("silent", [])}


def save_state(state: dict) -> None:
    # Write a new file, then swap it in, so the simulator never reads half a file
    temporary = STATE_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state))
    temporary.replace(STATE_FILE)


def event_for(state: dict, space_name: str) -> str | None:
    events = state["events"]
    return events.get(space_name.lower()) or events.get(EVERY_SPACE)


def is_silent(state: dict, space_name: str) -> bool:
    return space_name.lower() in state["silent"] or EVERY_SPACE in state["silent"]


def describe_state(state: dict) -> str:
    parts = [
        f"{event} danger in {'every space' if key == EVERY_SPACE else key}"
        for key, event in sorted(state["events"].items())
    ] + [
        f"no readings from {'every space' if key == EVERY_SPACE else key}"
        for key in sorted(state["silent"])
    ]
    return "; ".join(parts) or "normal air everywhere"


# Talking to the backend


class Backend:
    def __init__(self, base_url: str, key: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.key = key

    def _call(self, path: str, body: dict | None = None):
        request = urllib.request.Request(
            f"{self.base_url}/api/sensors{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers={"X-Sensor-Key": self.key, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return json.load(response)

    def spaces(self) -> list[dict]:
        return self._call("/spaces")

    def send(self, space_id: int, reading: dict[str, float]) -> None:
        self._call("/readings", {"space_id": space_id, **reading})


def describe(problem: Exception) -> str:
    if isinstance(problem, urllib.error.HTTPError) and problem.code == 401:
        return "the backend refused the sensor key. Check SENSOR_API_KEY in .env."
    return f"cannot reach the backend ({problem})."


def run(backend: Backend, rng: random.Random) -> None:
    monitors: dict[int, Monitor] = {}
    last_problem = None
    last_situation = None
    next_send = time.monotonic()
    while True:
        state = load_state()
        situation = describe_state(state)
        if situation != last_situation:
            print(f"Now: {situation}.", flush=True)
            last_situation = situation
        try:
            for space in backend.spaces():
                monitor = monitors.setdefault(space["id"], Monitor(rng))
                # Still work out the levels while silent, so they carry on smoothly after
                reading = monitor.next_reading(event_for(state, space["name"]))
                if not is_silent(state, space["name"]):
                    backend.send(space["id"], reading)
            if last_problem:
                print("Sending readings again.", flush=True)
                last_problem = None
        except (urllib.error.URLError, OSError, ValueError) as problem:
            # Say it once, not every 2 seconds, then keep trying
            message = describe(problem)
            if message != last_problem:
                print(f"Paused: {message} Trying again…", flush=True)
                last_problem = message

        # Keep a steady beat, even though sending takes a little time
        next_send += SEND_EVERY_SECONDS
        delay = next_send - time.monotonic()
        if delay < 0:  # we fell behind (the backend was slow), so start a fresh beat
            next_send = time.monotonic()
            delay = 0
        time.sleep(delay)


# Commands


def change_state(command: str, space: str | None, event: str | None = None) -> dict:
    """Apply a command to the saved state, and return the new state."""
    state = load_state()
    key = space.strip().lower() if space else EVERY_SPACE
    if command == "danger":
        state["events"][key] = event
    elif command == "silence":
        if key not in state["silent"]:
            state["silent"].append(key)
    elif command == "calm":
        if key == EVERY_SPACE:
            state = {"events": {}, "silent": []}  # back to normal everywhere
        else:
            state["events"].pop(key, None)
            state["silent"] = [name for name in state["silent"] if name != key]
    save_state(state)
    return state


def main(arguments: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.simulator", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command")
    danger = commands.add_parser("danger", help="push one gas to a dangerous level")
    danger.add_argument("event", choices=sorted(DANGER_EVENTS))
    for name, help_text in [
        ("silence", "stop sending readings, as if the monitor had failed"),
        ("calm", "end danger events and silence"),
    ]:
        commands.add_parser(name, help=help_text)
    for command in (danger, commands.choices["silence"], commands.choices["calm"]):
        command.add_argument("--space", help='a space name, such as "Tank 7" (default: all)')
    commands.add_parser("status", help="show what is happening now")
    options = parser.parse_args(arguments)

    if options.command in ("danger", "silence", "calm"):
        state = change_state(options.command, options.space, getattr(options, "event", None))
        print(f"Done. Now: {describe_state(state)}.")
        print("The simulator picks this up within 2 seconds.")
        return
    if options.command == "status":
        print(f"Now: {describe_state(load_state())}.")
        return

    key = os.environ.get("SENSOR_API_KEY", "")
    if not key:
        sys.exit("SENSOR_API_KEY is not set. Add it to .env (see .env.example).")
    base_url = os.environ.get("BACKEND_URL", "http://localhost:8000")
    print(f"Simulator sending readings to {base_url} every {SEND_EVERY_SECONDS:g}s", flush=True)
    try:
        run(Backend(base_url, key), random.Random())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
