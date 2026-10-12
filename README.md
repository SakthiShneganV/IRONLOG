# IRONLOG — Gym Fitness Tracker

A full-stack gym fitness tracker: log workouts, track body measurements,
monitor calorie burn, set goals, and view a simulated IoT wearable feed
(heart rate + steps) — all on one dashboard.

**Stack:** HTML / CSS / JavaScript (frontend) · Python + Flask + SQLite (backend) · Python IoT simulator (wearable device)

---

## Features

- **Workout logging** — pick from 18 preset exercises (each with a MET
  value for calorie calculation) or extend the list; log sets, reps,
  weight, and duration.
- **Automatic calorie burn** — calories are computed server-side from
  `MET × body weight × duration`, using your most recently logged body
  weight.
- **Body measurements** — track weight, body fat %, chest, waist, hips,
  arms, and thighs over time, charted on the Progress tab.
- **Goals** — set daily calorie, weekly workout, daily step, or target
  weight goals; each is tracked live against real data and rendered as a
  progress dial on the dashboard.
- **IoT wearable feed** — `iot/iot_simulator.py` mimics a Bluetooth
  fitness band, posting heart rate and step readings to the backend every
  few seconds. The dashboard polls and displays them live, with a pulsing
  heart-rate indicator and a rolling chart.
- **Progress charts** — weight over time, calories burned over the last
  14 days, and a breakdown of sessions by muscle-group category.

---

## Project structure

```
gym-fitness-tracker/
├── app.py                  # Flask backend (REST API + page route)
├── requirements.txt
├── gym_tracker.db          # SQLite database (created on first run)
├── templates/
│   └── index.html          # Single-page dashboard UI
├── static/
│   ├── css/style.css       # Visual design (scoreboard/athletic theme)
│   └── js/script.js        # Frontend logic: views, API calls, charts
└── iot/
    └── iot_simulator.py    # Simulated wearable device data source
```

---

## Setup

1. **Install dependencies** (Python 3.9+):

   ```bash
   cd gym-fitness-tracker
   pip install -r requirements.txt
   ```

2. **Run the backend:**

   ```bash
   python app.py
   ```

   This initializes `gym_tracker.db` on first run and starts the server at
   `http://localhost:5000`.

3. **Open the dashboard** in your browser at `http://localhost:5000`.

4. **(Optional) Start the IoT simulator** in a second terminal to see the
   live heart-rate / step feed populate on the dashboard:

   ```bash
   cd iot
   pip install requests   # already in requirements.txt if installed together
   python iot_simulator.py
   ```

   It will POST a new reading every 3 seconds. Adjust with
   `--interval` and point it at a different backend with `--url` if
   deployed elsewhere.

---

## Connecting a real wearable instead of the simulator

The simulator exists only to stand in for hardware. Any real device
(a WiFi-connected microcontroller such as an ESP32 with a heart-rate
sensor, or a phone relaying data from a Bluetooth band) can feed the
same dashboard by POSTing JSON to `/api/iot/data`:

```json
POST /api/iot/data
{
  "timestamp": "2026-08-22T10:15:00",
  "device_id": "my-real-band",
  "heart_rate": 132,
  "steps": 4820,
  "calories_iot": 210.5
}
```

No other code changes are required — the dashboard reads whatever the
most recent row in `iot_readings` says.

---

## API reference

| Method | Endpoint                | Purpose                                   |
|--------|--------------------------|--------------------------------------------|
| GET    | `/api/exercises`         | List preset exercises + MET values         |
| GET    | `/api/workouts`          | List logged workouts                       |
| POST   | `/api/workouts`          | Log a new workout (calories auto-computed) |
| DELETE | `/api/workouts/<id>`     | Delete a workout                           |
| GET    | `/api/measurements`      | List body measurement history              |
| POST   | `/api/measurements`      | Log a new measurement entry                |
| GET    | `/api/goals`             | List goals with live progress              |
| POST   | `/api/goals`             | Create a goal                              |
| DELETE | `/api/goals/<id>`        | Delete a goal                              |
| POST   | `/api/iot/data`          | Push a wearable reading (device → server)  |
| GET    | `/api/iot/latest`        | Most recent wearable reading               |
| GET    | `/api/iot/history`       | Recent wearable readings (for charting)    |
| GET    | `/api/dashboard`         | Aggregated summary for the home screen     |

---

## Notes on the calorie calculation

Calories burned use the standard MET formula:

```
calories = MET × body_weight_kg × (duration_hours)
```

If a workout's duration isn't provided, it's estimated at ~40 seconds per
rep (`sets × reps × 40 / 60` minutes) — a reasonable default for strength
training that includes rest between reps. Body weight is pulled from your
most recently logged measurement, defaulting to 70 kg if none exists yet.
