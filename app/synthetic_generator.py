"""
Live synthetic feed for the dashboard demo.

Simulates a fresh service day with the same bus-by-bus model used for training
and replays its stop events in arrival order, so each route's buses and
headways stay consistent (no mixing of routes).

    python -m app.synthetic_generator               # 1 event per second
    python -m app.synthetic_generator --delay 0.2
"""

import argparse
import time
from datetime import datetime

import numpy as np

from .database import create_db
from .processor import process_event
from .simulation import ROUTES, simulate_route_day


def live_events(seed: int | None = None):
    rng = np.random.default_rng(seed)
    day = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    events = []
    for route_id in ROUTES:
        events.extend(simulate_route_day(route_id, day, rng))
    events.sort(key=lambda e: e["actual_arrival"])
    yield from events


def stream_live(generator_delay: float = 1.0, use_ai: bool = True):
    create_db()
    print("Starting LIVE synthetic stream...")

    for event in live_events():
        processed = process_event(event, use_ai=use_ai)
        headway = processed["headway_min"]
        headway_txt = "first bus" if headway is None else f"{headway:.1f} min"
        print(
            f"[{processed['route_id']}] {processed['stop_name']:<20} "
            f"headway={headway_txt:<10} status={processed['status']:<9} "
            f"p(bunch ahead)={processed['bunching_probability']:.2f} "
            f"action={processed['recommended_action']}"
        )
        time.sleep(generator_delay)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delay", type=float, default=1.0, help="seconds between events")
    parser.add_argument("--no-ai", action="store_true", help="skip Gemini explanations")
    args = parser.parse_args()
    stream_live(args.delay, use_ai=not args.no_ai)
