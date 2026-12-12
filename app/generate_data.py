"""
Create the synthetic historical dataset used for training.

    python -m app.generate_data            # 21 days, default
    python -m app.generate_data --days 7
"""

import argparse

from .config import RAW_DATASET_PATH, SEED
from .detection import classify_status
from .simulation import simulate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=21)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()

    df = simulate(days=args.days, seed=args.seed)
    df["status"] = df["headway_min"].apply(classify_status)
    RAW_DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(RAW_DATASET_PATH, index=False)

    print(f"Wrote {len(df):,} stop events to {RAW_DATASET_PATH}")
    print(df["status"].value_counts().to_string())


if __name__ == "__main__":
    main()
