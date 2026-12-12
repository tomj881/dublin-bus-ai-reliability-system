"""
Bus-by-bus service simulation used for both the historical training set and
the live demo feed.

Every bus on a route runs stop by stop. The number of people waiting at a stop
grows with the time since the previous bus left it, and dwell time grows with
the number of people boarding. That feedback loop is what causes real bunching:
a late bus meets bigger crowds, falls further behind, and the bus behind it
(which now finds almost nobody waiting) catches up.

All data here is synthetic. Stop names are used for readability only.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

ROUTES = {
    "E1": [
        "Northwood", "Ballymun", "DCU", "Drumcondra", "Dorset_Street",
        "OConnell_Street", "Westmoreland_Street", "Dawson_Street",
        "St_Stephens_Green", "Leeson_Street", "Donnybrook", "Stillorgan_Road",
        "Foxrock", "Cabinteely", "Shankill", "Bray",
    ],
    "E2": [
        "Harristown", "Ballymun", "DCU", "Drumcondra", "Dorset_Street",
        "OConnell_Street", "Westmoreland_Street", "Dawson_Street",
        "St_Stephens_Green", "Leeson_Street", "Donnybrook", "Booterstown",
        "Blackrock", "Monkstown", "Dun_Laoghaire",
    ],
    "46A": [
        "Phoenix_Park", "Heuston", "Thomas_Street", "Christchurch",
        "College_Green", "Nassau_Street", "Merrion_Square", "Baggot_Street",
        "Donnybrook", "Stillorgan", "Kill_Lane", "Dun_Laoghaire",
    ],
    "39A": [
        "Blanchardstown", "Castleknock", "Ashtown", "Navan_Road", "Cabra",
        "Phibsborough", "Parnell_Square", "OConnell_Street", "College_Green",
        "Nassau_Street", "Merrion_Square", "Ranelagh", "Milltown", "UCD",
    ],
}

# Busier city-centre stops attract more passengers per minute.
BUSY_STOPS = {
    "OConnell_Street": 3.0, "College_Green": 2.6, "Westmoreland_Street": 2.4,
    "St_Stephens_Green": 2.2, "Dawson_Street": 1.8, "Heuston": 1.8,
    "DCU": 1.8, "Donnybrook": 1.5, "Dun_Laoghaire": 1.4, "UCD": 1.6,
    "Blanchardstown": 1.4, "Drumcondra": 1.4, "Phibsborough": 1.3,
}

SERVICE_START_HOUR = 6
SERVICE_END_HOUR = 23
BUS_CAPACITY = 90


def scheduled_headway_min(hour: int) -> float:
    """Timetabled gap between buses: tighter at peaks."""
    if 7 <= hour < 10 or 16 <= hour < 19:
        return 10.0
    if 10 <= hour < 16:
        return 12.0
    return 15.0


def congestion_factor(hour: int) -> float:
    """Traffic slows travel between stops at peak times."""
    if 7 <= hour < 10 or 16 <= hour < 19:
        return 1.35
    if 10 <= hour < 16:
        return 1.1
    return 0.9


def demand_factor(hour: int) -> float:
    """Passenger arrival rate multiplier by hour."""
    if 7 <= hour < 10 or 16 <= hour < 19:
        return 1.6
    if 10 <= hour < 16:
        return 1.0
    return 0.5


def simulate_route_day(route_id: str, day: datetime, rng: np.random.Generator) -> list[dict]:
    """Simulate every trip on one route for one service day."""
    stops = ROUTES[route_id]
    n_stops = len(stops)

    # Fixed per-route base travel time between consecutive stops (minutes).
    base_link_min = rng.uniform(1.8, 3.5, size=n_stops)
    base_rate = rng.uniform(0.25, 0.45)  # passengers per minute at a normal stop

    last_departure: list[datetime | None] = [None] * n_stops
    last_arrival: list[datetime | None] = [None] * n_stops
    records: list[dict] = []

    t = day.replace(hour=SERVICE_START_HOUR, minute=0, second=0, microsecond=0)
    end = day.replace(hour=SERVICE_END_HOUR, minute=0, second=0, microsecond=0)
    trip_no = 0

    while t < end:
        trip_no += 1
        bus_id = f"{route_id}_T{trip_no:03d}"
        sched = t
        # Terminus departure is not perfect.
        actual = t + timedelta(seconds=float(rng.normal(0, 60)))

        for i, stop in enumerate(stops):
            hour = actual.hour
            if i > 0:
                link = base_link_min[i] * congestion_factor(hour) * rng.lognormal(0, 0.18)
                # Rare incidents (roadworks, a breakdown ahead, a long wheelchair boarding).
                if rng.random() < 0.01:
                    link += rng.uniform(3, 8)
                actual = actual + timedelta(minutes=float(link))
                sched = sched + timedelta(minutes=float(base_link_min[i] * congestion_factor(sched.hour)))

            # Buses cannot pass each other at a stop: arrive no earlier than the bus in front.
            if last_arrival[i] is not None and actual < last_arrival[i]:
                actual = last_arrival[i] + timedelta(seconds=float(rng.uniform(10, 40)))

            if last_departure[i] is None:
                minutes_since_prev = scheduled_headway_min(hour)
            else:
                minutes_since_prev = max(0.0, (actual - last_departure[i]).total_seconds() / 60)

            rate = base_rate * BUSY_STOPS.get(stop, 1.0) * demand_factor(hour)
            waiting = int(rng.poisson(rate * minutes_since_prev))
            boarding = min(waiting, BUS_CAPACITY)
            dwell_sec = int(8 + 2.2 * boarding + rng.normal(0, 4))
            dwell_sec = max(5, dwell_sec)

            headway = None
            if last_arrival[i] is not None:
                headway = (actual - last_arrival[i]).total_seconds() / 60

            departure = actual + timedelta(seconds=dwell_sec)

            records.append({
                "route_id": route_id,
                "bus_id": bus_id,
                "bus_name": f"{route_id}_Bus",
                "trip_no": trip_no,
                "service_date": day.date().isoformat(),
                "stop_sequence": i + 1,
                "stop_name": stop,
                "scheduled_arrival": sched,
                "actual_arrival": actual,
                "delay_sec": round((actual - sched).total_seconds(), 1),
                "waiting_passengers": waiting,
                "dwell_time_sec": dwell_sec,
                "actual_departure": departure,
                "headway_min": None if headway is None else round(headway, 2),
                "hour": actual.hour,
            })

            last_arrival[i] = actual
            last_departure[i] = departure
            actual = departure

        t = t + timedelta(minutes=scheduled_headway_min(t.hour))

    return records


def simulate(days: int = 21, start: datetime | None = None, seed: int = 42) -> pd.DataFrame:
    """Simulate all routes for a number of consecutive days."""
    rng = np.random.default_rng(seed)
    start = start or datetime(2026, 3, 2)
    rows: list[dict] = []
    for d in range(days):
        day = start + timedelta(days=d)
        for route_id in ROUTES:
            rows.extend(simulate_route_day(route_id, day, rng))
    df = pd.DataFrame(rows)
    return df.sort_values(["actual_arrival"]).reset_index(drop=True)
