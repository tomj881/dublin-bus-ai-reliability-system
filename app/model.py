"""
Train and use the early-warning model.

Question the model answers: "Given what this bus looks like at the current
stop, will it be bunched with the bus in front PREDICTION_HORIZON_STOPS stops
from now?"

Evaluation is done honestly:
  * the split is by service day (train on earlier days, test on later days),
    so trips from the same day never appear on both sides;
  * the model is compared with a simple persistence rule ("if it's bunched
    now, it will be bunched later"), which is what a controller watching the
    live map would already know;
  * the most important number is how many NEW bunching events are caught,
    meaning buses that look fine now but will be bunched two stops later.
"""

from __future__ import annotations

import json
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .config import (
    BUNCHING_THRESHOLD_MIN,
    METRICS_PATH,
    MODEL_PATH,
    PREDICTION_HORIZON_STOPS,
    RAW_DATASET_PATH,
    SEED,
)
from .features import FEATURES, TARGET, add_training_columns

# Matches the MONITOR level in control.py: the point where a controller is alerted.
ALERT_THRESHOLD = 0.4


def load_training_frame() -> pd.DataFrame:
    if not RAW_DATASET_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {RAW_DATASET_PATH}\n"
            "Create it first with:  python -m app.generate_data"
        )
    df = pd.read_csv(RAW_DATASET_PATH)
    df = add_training_columns(df)
    # Rows with no bus in front (first trip of the day) or no stop
    # PREDICTION_HORIZON_STOPS ahead (end of route) cannot be labelled.
    df = df.dropna(subset=["headway_min", TARGET]).copy()
    df[TARGET] = df[TARGET].astype(int)
    return df


def split_by_day(df: pd.DataFrame, test_share: float = 0.25):
    days = sorted(df["service_date"].unique())
    n_test = max(1, int(round(len(days) * test_share)))
    test_days = set(days[-n_test:])
    is_test = df["service_date"].isin(test_days)
    return df[~is_test], df[is_test], sorted(test_days)


def _scores(y_true, y_pred, y_prob=None) -> dict:
    out = {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 3),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 3),
    }
    if y_prob is not None:
        out["roc_auc"] = round(float(roc_auc_score(y_true, y_prob)), 3)
        out["pr_auc"] = round(float(average_precision_score(y_true, y_prob)), 3)
    return out


def evaluate(model, test: pd.DataFrame) -> dict:
    y = test[TARGET].to_numpy()
    prob = model.predict_proba(test[FEATURES])[:, 1]
    pred = (prob >= ALERT_THRESHOLD).astype(int)

    bunched_now = (test["headway_min"] < BUNCHING_THRESHOLD_MIN).to_numpy()
    baseline_pred = bunched_now.astype(int)

    # New bunching: fine now, bunched PREDICTION_HORIZON_STOPS stops later.
    new_events = (~bunched_now) & (y == 1)
    caught_new = int((pred[new_events] == 1).sum())
    early_alerts = (~bunched_now) & (pred == 1)
    early_alerts_correct = int((y[early_alerts] == 1).sum())

    return {
        "test_rows": int(len(test)),
        "bunching_ahead_rate": round(float(y.mean()), 3),
        "model": _scores(y, pred, prob),
        "persistence_baseline": _scores(y, baseline_pred),
        "new_bunching_events": int(new_events.sum()),
        "new_bunching_caught_by_model": caught_new,
        "new_bunching_recall": round(caught_new / max(1, int(new_events.sum())), 3),
        "early_alerts_raised": int(early_alerts.sum()),
        "early_alert_precision": round(early_alerts_correct / max(1, int(early_alerts.sum())), 3),
    }


def train_and_save_model():
    df = load_training_frame()
    train, test, test_days = split_by_day(df)
    print(f"Training rows: {len(train):,}  |  Test rows: {len(test):,} (days {test_days[0]} to {test_days[-1]})")
    print(f"Predicting bunching {PREDICTION_HORIZON_STOPS} stops ahead "
          f"(headway < {BUNCHING_THRESHOLD_MIN:g} min)")

    candidates = {
        "logistic_regression": make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=1000, random_state=SEED),
        ),
        "gradient_boosting": HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.05, random_state=SEED
        ),
    }

    # Choose between models on the last training days, never on the test set.
    inner_train, inner_val, _ = split_by_day(train, test_share=0.2)
    best_name, best_pr_auc = None, -1.0
    for name, est in candidates.items():
        est.fit(inner_train[FEATURES], inner_train[TARGET])
        prob = est.predict_proba(inner_val[FEATURES])[:, 1]
        pr_auc = average_precision_score(inner_val[TARGET], prob)
        print(f"  validation PR-AUC  {name:<20} {pr_auc:.3f}")
        if pr_auc > best_pr_auc:
            best_name, best_pr_auc = name, pr_auc

    model = candidates[best_name]
    model.fit(train[FEATURES], train[TARGET])

    metrics = {"chosen_model": best_name, "horizon_stops": PREDICTION_HORIZON_STOPS,
               "features": FEATURES, **evaluate(model, test)}

    os.makedirs(MODEL_PATH.parent, exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    with open(METRICS_PATH, "w") as f:
        json.dump(metrics, f, indent=2)

    print(f"Model saved to: {MODEL_PATH}")
    return model, metrics


def load_model():
    if not MODEL_PATH.exists():
        model, _ = train_and_save_model()
        return model
    return joblib.load(MODEL_PATH)


def predict_probability(model, feature_vector: dict) -> float:
    X = pd.DataFrame([feature_vector], columns=FEATURES)
    return float(model.predict_proba(X)[:, 1][0])


def risk_band(prob: float) -> str:
    if prob >= 0.70:
        return "High"
    if prob >= 0.40:
        return "Medium"
    return "Low"
