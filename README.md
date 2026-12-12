# 🚍 AI-Driven Bus Reliability System (Dublin Bus)

An early-warning prototype that predicts **bus bunching two stops before it happens**, recommends a control action, and explains it in plain language on a live dashboard.

Built for the **Dublin Bus Innovation Challenge** (Data & Visualisation pillar).

![Dashboard](Assets/Screen_shot_one.png)

---

## ⚠️ The problem

Bus bunching is self-reinforcing. A bus that falls a little behind meets a bigger crowd at the next stop, spends longer boarding, and falls further behind. The bus behind it finds nobody waiting and catches up. Passengers see two buses together, then a long gap.

A controller watching the live map can see bunching once it has happened. The useful question is **which buses are about to bunch**, while there is still time to hold one.

## 💡 What the system does

```
Live stop events → Detection (rules) → Early-warning model → Decision engine → Explanation → API + dashboard
```

| Step | What it does |
|---|---|
| Detection | Classifies the current headway as normal, bunching (< 8 min) or gap (> 18 min) |
| Early-warning model | Estimates the probability this bus will be bunched **2 stops from now** |
| Decision engine | Turns the probability into HOLD BUS / MONITOR / NO ACTION, with a hold time |
| Explanation | Gemini 2.5 Flash writes a controller-style explanation (template fallback with no API key) |
| API + dashboard | FastAPI serves results from SQLite, Gradio + Plotly show them live |

## 📈 Results (synthetic data, held-out days)

The model is trained on 16 simulated service days and tested on the following 5 days, so no trip appears in both.

| Predicting bunching 2 stops ahead | Precision | Recall |
|---|---|---|
| **Model** (gradient boosting, alert at p ≥ 0.4) | 0.82 | **0.81** |
| Persistence baseline ("bunched now → bunched later") | 0.89 | 0.73 |

ROC-AUC 0.96, PR-AUC 0.90. The probabilities are calibrated rather than inflated: when the model says 70% or more (HOLD BUS), 93% of those buses really are bunched two stops later.

The part that matters most for control is **new** bunching, meaning buses that look fine now but will be bunched two stops later. The baseline cannot catch these by definition.

* 1,149 new bunching events in the test days
* **The model flagged 32% of them two stops early**
* About half (51%) of these early alerts were followed by bunching. Lowering the alert threshold catches more at the cost of more false alarms.

Run `python -m app.train_model` to reproduce these numbers. They are also saved to `models/metrics.json`.

### A note on an earlier version

The first version of this model used the current headway both as an input and to define the label (`headway < 8 min`), so it effectively re-learned the detection rule and reported near-perfect scores. It now predicts a **future** label, is evaluated on unseen days, and is compared with a baseline.

## 🧪 Data

All data is **synthetic**, produced by `app/simulation.py`. Each bus is simulated stop by stop on four routes (E1, E2, 46A, 39A): passengers build up with the time since the last bus, dwell time grows with boardings, peak-hour traffic slows travel, buses cannot overtake at stops, and occasional incidents add delay. These dynamics reproduce the familiar pattern of bunching getting worse further along a route.

**Next step:** replace the simulator with the NTA's public GTFS-Realtime feed for Dublin Bus, to measure performance on real vehicles.

## ⚙️ Tech stack

Python · Pandas · NumPy · scikit-learn · FastAPI · SQLAlchemy/SQLite · Gradio · Plotly · Gemini 2.5 Flash

## 🚀 Run it

```bash
pip install -r requirements.txt

python -m app.generate_data          # create the synthetic history (~100k stop events)
python -m app.train_model            # train + print evaluation

uvicorn app.api:app --host 127.0.0.1 --port 8000      # terminal 1
python -m app.synthetic_generator --delay 0.5         # terminal 2: live feed
python -m app.dashboard                                # terminal 3: dashboard
```

Optional: set `GEMINI_API_KEY` for AI explanations (otherwise a template is used).

```bash
export GEMINI_API_KEY=your_key        # Mac/Linux
$env:GEMINI_API_KEY="your_key"        # PowerShell
```

## 📁 Project layout

```
app/
  simulation.py          bus-by-bus service simulator
  generate_data.py       writes the training dataset
  features.py            features + future-bunching label
  model.py               training, evaluation, prediction
  train_model.py         CLI for training
  detection.py           rule-based current status
  control.py             decision engine
  gemini_explainer.py    AI / template explanations
  processor.py           live pipeline for one event
  synthetic_generator.py live demo feed
  producer.py            replay the CSV as a feed
  database.py, api.py    storage and REST API
  dashboard.py           Gradio dashboard
```

## 🔭 Limitations

* Synthetic data only; real-world accuracy is untested.
* Holding recommendations are threshold rules. Whether holding actually restores spacing has not been simulated.
* Bunching is measured against the bus in front on the same route only, not shared corridors.
