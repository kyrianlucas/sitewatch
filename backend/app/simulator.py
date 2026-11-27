"""Pretend gas monitors: one for every confined space, sending readings every 2 seconds.

Run it with:  python -m app.simulator
(Docker Compose already runs it for you, as the "simulator" service.)

It needs two settings, from environment variables:
- SENSOR_API_KEY: the same key the backend has
- BACKEND_URL: where the backend is, for example http://backend:8000

For now every reading is normal, safe air. Phase 6 adds danger events.
"""

import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

SEND_EVERY_SECONDS = 2.0
REQUEST_TIMEOUT_SECONDS = 5.0


@dataclass(frozen=True)
class GasModel:
    """How one gas behaves in normal, safe air."""

    usual: float  # the level it drifts back towards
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

# Each step, move this share of the way back towards the usual level
PULL_BACK = 0.2


class Monitor:
    """The gas monitor in one space. Remembers its last levels, so readings drift smoothly."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.levels = {gas: model.usual for gas, model in NORMAL_AIR.items()}

    def next_reading(self) -> dict[str, float]:
        for gas, model in NORMAL_AIR.items():
            level = self.levels[gas]
            level += PULL_BACK * (model.usual - level) + self.rng.gauss(0, model.wobble)
            self.levels[gas] = min(max(level, model.lowest), model.highest)
        # One decimal place, like a real monitor's display
        return {gas: round(level, 1) for gas, level in self.levels.items()}


class Backend:
    """Talks to the backend's sensor API."""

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

    def space_ids(self) -> list[int]:
        return [space["id"] for space in self._call("/spaces")]

    def send(self, space_id: int, reading: dict[str, float]) -> None:
        self._call("/readings", {"space_id": space_id, **reading})


def describe(problem: Exception) -> str:
    if isinstance(problem, urllib.error.HTTPError) and problem.code == 401:
        return "the backend refused the sensor key. Check SENSOR_API_KEY in .env."
    return f"cannot reach the backend ({problem})."


def run(backend: Backend, rng: random.Random) -> None:
    monitors: dict[int, Monitor] = {}
    last_problem = None
    next_send = time.monotonic()
    while True:
        try:
            for space_id in backend.space_ids():
                monitor = monitors.setdefault(space_id, Monitor(rng))
                backend.send(space_id, monitor.next_reading())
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


def main() -> None:
    key = os.environ.get("SENSOR_API_KEY", "")
    if not key:
        sys.exit("SENSOR_API_KEY is not set. Add it to .env (see .env.example).")
    base_url = os.environ.get("BACKEND_URL", "http://localhost:8000")
    print(f"Simulator sending normal readings to {base_url} every {SEND_EVERY_SECONDS:g}s", flush=True)
    try:
        run(Backend(base_url, key), random.Random())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
