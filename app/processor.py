from datetime import datetime, timezone

from .config import PREDICTION_HORIZON_STOPS
from .control import hold_time_sec, priority_level, recommended_action
from .database import insert_event
from .detection import detect_event
from .features import LiveFeatureState
from .gemini_explainer import explain
from .model import load_model, predict_probability, risk_band
from .simulation import ROUTES

_model = None
_state = LiveFeatureState()

DB_COLUMNS = {
    "route_id", "bus_id", "bus_name", "stop_sequence", "stop_name",
    "scheduled_arrival", "actual_arrival", "delay_sec", "waiting_passengers",
    "dwell_time_sec", "actual_departure", "hour", "headway_min", "status",
    "bunching_flag", "gap_flag", "reliability_score", "bunching_probability",
    "risk_band", "recommended_action", "hold_time_sec", "priority_level",
    "ai_explanation", "processed_at",
}


def get_model():
    global _model
    if _model is None:
        _model = load_model()
    return _model


def process_event(record: dict, use_ai: bool = True, save: bool = True) -> dict:
    model = get_model()

    # Step 1: rule-based detection of the CURRENT condition
    record = detect_event(record)

    # Step 2: predict bunching PREDICTION_HORIZON_STOPS stops ahead
    route_length = len(ROUTES.get(record.get("route_id"), [])) or None
    features = _state.build(record, route_length=route_length)
    if record["status"] == "first_bus" or features["stops_remaining"] < PREDICTION_HORIZON_STOPS:
        prob = 0.0
    else:
        prob = predict_probability(model, features)

    # Step 3: control outputs
    record["bunching_probability"] = prob
    record["risk_band"] = risk_band(prob)
    record["recommended_action"] = recommended_action(prob)
    record["hold_time_sec"] = hold_time_sec(prob)
    record["priority_level"] = priority_level(prob)

    # Step 4: plain-language explanation (Gemini if a key is set, otherwise a template)
    record["ai_explanation"] = explain(record) if use_ai else ""

    # Step 5: timestamp and save
    record["processed_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
    if save:
        insert_event({k: v for k, v in record.items() if k in DB_COLUMNS})

    return record
