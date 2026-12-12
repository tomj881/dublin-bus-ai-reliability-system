"""
Feature and label definitions shared by training and live scoring.

The model predicts whether a bus will be bunched PREDICTION_HORIZON_STOPS stops
from now, using only what is known at the current stop. The label is never
computed from the same row's headway, so the model cannot simply learn the
detection threshold.
"""

from __future__ import annotations

import pandas as pd

from .config import BUNCHING_THRESHOLD_MIN, PREDICTION_HORIZON_STOPS

FEATURES = [
    "headway_min",          # gap to the bus in front right now
    "headway_change_min",   # how that gap changed since the previous stop
    "delay_sec",            # lateness against timetable
    "waiting_passengers",   # crowd at this stop
    "dwell_time_sec",       # time spent at this stop
    "stops_remaining",      # how much route is left for the gap to close
    "hour",                 # time of day
]

TARGET = "bunching_ahead"


def add_training_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add features and the future-bunching label to a historical dataset."""
    df = df.sort_values(["service_date", "route_id", "bus_id", "stop_sequence"]).copy()
    trip = df.groupby(["service_date", "route_id", "bus_id"], sort=False)

    df["headway_change_min"] = trip["headway_min"].diff().fillna(0.0)
    df["stops_remaining"] = trip["stop_sequence"].transform("max") - df["stop_sequence"]

    future_headway = trip["headway_min"].shift(-PREDICTION_HORIZON_STOPS)
    df["future_headway_min"] = future_headway
    df[TARGET] = (future_headway < BUNCHING_THRESHOLD_MIN).astype("Int64")
    df.loc[future_headway.isna(), TARGET] = pd.NA
    return df


class LiveFeatureState:
    """Remembers each bus's previous headway so live events get the same features."""

    def __init__(self):
        self._last_headway: dict[tuple, float] = {}

    def build(self, record: dict, route_length: int | None = None) -> dict:
        key = (record.get("route_id"), record.get("bus_id"))
        headway = float(record.get("headway_min") or 0.0)
        prev = self._last_headway.get(key)
        self._last_headway[key] = headway

        stop_seq = int(record.get("stop_sequence") or 0)
        if route_length is None:
            route_length = int(record.get("route_length") or stop_seq)

        return {
            "headway_min": headway,
            "headway_change_min": 0.0 if prev is None else headway - prev,
            "delay_sec": float(record.get("delay_sec") or 0.0),
            "waiting_passengers": float(record.get("waiting_passengers") or 0.0),
            "dwell_time_sec": float(record.get("dwell_time_sec") or 0.0),
            "stops_remaining": max(0, route_length - stop_seq),
            "hour": int(record.get("hour") or 0),
        }
