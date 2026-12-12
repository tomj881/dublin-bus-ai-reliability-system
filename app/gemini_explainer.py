import logging

from .config import GEMINI_API_KEY, PREDICTION_HORIZON_STOPS

log = logging.getLogger(__name__)


def template_explanation(record):
    action = record.get("recommended_action", "NO_ACTION")
    route = record.get("route_id", "unknown")
    stop = record.get("stop_name", "unknown")
    headway = float(record.get("headway_min", 0) or 0)
    prob = float(record.get("bunching_probability", 0) or 0)
    hold = int(record.get("hold_time_sec", 0) or 0)
    ahead = f"within the next {PREDICTION_HORIZON_STOPS} stops"

    if action == "HOLD_BUS":
        return (
            f"Route {route} at {stop}: headway to the bus in front is {headway:.1f} min and "
            f"the model gives a {prob:.0%} chance of bunching {ahead}. "
            f"Holding this bus for {hold} seconds is recommended to restore spacing."
        )
    if action == "MONITOR":
        return (
            f"Route {route} at {stop}: headway is {headway:.1f} min with a {prob:.0%} chance "
            f"of bunching {ahead}. Monitor this pair of buses."
        )
    return (
        f"Route {route} at {stop}: headway is {headway:.1f} min and the chance of bunching "
        f"{ahead} is {prob:.0%}. No action needed."
    )


def explain(record):
    if not GEMINI_API_KEY:
        return template_explanation(record)

    try:
        from google import genai

        client = genai.Client(api_key=GEMINI_API_KEY)

        prompt = f"""
You are an operations control assistant for a city bus network.

Explain the situation like a professional transport controller, in 2-3 sentences:
1. What is happening
2. Why it is likely happening
3. What action should be taken and why

The bunching probability is the model's estimate that this bus will be bunched
with the bus in front within the next {PREDICTION_HORIZON_STOPS} stops.

DATA:
Route: {record.get('route_id')}
Stop: {record.get('stop_name')}
Delay (sec): {record.get('delay_sec')}
Headway (min): {record.get('headway_min')}
Passengers waiting: {record.get('waiting_passengers')}
Dwell time (sec): {record.get('dwell_time_sec')}
Current status: {record.get('status')}
Bunching probability (next {PREDICTION_HORIZON_STOPS} stops): {record.get('bunching_probability')}
Risk band: {record.get('risk_band')}
Recommended action: {record.get('recommended_action')}
Hold time (sec): {record.get('hold_time_sec')}
Priority: {record.get('priority_level')}
"""

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        text = getattr(response, "text", None)
        if text and text.strip():
            return text.strip()
        return template_explanation(record)

    except Exception as e:  # network errors, quota, missing package
        log.warning("Gemini explanation failed, using template: %s", e)
        return template_explanation(record)
