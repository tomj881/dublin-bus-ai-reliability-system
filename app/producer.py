"""
Replay the historical dataset as if it were a live feed, in arrival order.

    python -m app.producer --delay 0.5
"""

import argparse
import time

import pandas as pd

from .config import RAW_DATASET_PATH
from .database import create_db
from .processor import process_event

TIME_COLUMNS = ["scheduled_arrival", "actual_arrival", "actual_departure"]


def stream_from_csv(delay_seconds: float = 0.5, use_ai: bool = True):
    df = pd.read_csv(RAW_DATASET_PATH, parse_dates=TIME_COLUMNS)
    df = df.sort_values("actual_arrival")

    create_db()
    print("Streaming events from CSV...")

    for _, row in df.iterrows():
        record = row.to_dict()
        for col in TIME_COLUMNS:
            record[col] = record[col].to_pydatetime() if pd.notna(record[col]) else None
        if pd.isna(record.get("headway_min")):
            record["headway_min"] = None

        processed = process_event(record, use_ai=use_ai)
        print(
            f"[{processed['route_id']}] {processed['stop_name']} | "
            f"status={processed['status']} | "
            f"p(bunch ahead)={processed['bunching_probability']:.3f} | "
            f"action={processed['recommended_action']}"
        )
        time.sleep(delay_seconds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--delay", type=float, default=0.5)
    parser.add_argument("--no-ai", action="store_true")
    args = parser.parse_args()
    stream_from_csv(args.delay, use_ai=not args.no_ai)
