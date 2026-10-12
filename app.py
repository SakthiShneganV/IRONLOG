"""
Gym Fitness Tracker - Backend API
----------------------------------
Flask + SQLite backend that powers the fitness tracker dashboard.

Responsibilities:
  * Persist workouts (exercise, sets, reps, weight, duration)
  * Persist body measurements over time
  * Persist and evaluate progress against personal goals
  * Receive simulated IoT wearable data (heart rate / steps) and
    expose the latest reading + a short history to the dashboard
  * Compute calorie burn using MET (Metabolic Equivalent of Task) values
"""

import sqlite3
import os
from datetime import datetime, timedelta
from flask import Flask, jsonify, request, g, render_template

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "gym_tracker.db")

app = Flask(__name__)

# ---------------------------------------------------------------------------
# Exercise presets with MET (Metabolic Equivalent of Task) values.
# Calories burned = MET * weight_kg * (duration_minutes / 60)
# ---------------------------------------------------------------------------
EXERCISE_PRESETS = {
    "Bench Press":        {"category": "Chest",     "met": 5.0},
    "Squat":              {"category": "Legs",      "met": 6.0},
    "Deadlift":           {"category": "Back",      "met": 6.0},
    "Overhead Press":     {"category": "Shoulders", "met": 4.5},
    "Pull Up":            {"category": "Back",      "met": 5.5},
    "Barbell Row":        {"category": "Back",      "met": 5.0},
    "Bicep Curl":         {"category": "Arms",      "met": 3.5},
    "Tricep Extension":   {"category": "Arms",      "met": 3.5},
    "Lat Pulldown":       {"category": "Back",      "met": 4.0},
    "Leg Press":          {"category": "Legs",      "met": 5.0},
    "Lunges":             {"category": "Legs",      "met": 4.5},
    "Plank":              {"category": "Core",      "met": 3.0},
    "Crunches":           {"category": "Core",      "met": 3.0},
    "Treadmill Run":      {"category": "Cardio",    "met": 9.0},
    "Cycling":            {"category": "Cardio",    "met": 7.5},
    "Rowing Machine":     {"category": "Cardio",    "met": 7.0},
    "Jump Rope":          {"category": "Cardio",    "met": 10.0},
    "Yoga":               {"category": "Mobility",  "met": 2.5},
}

DEFAULT_BODY_WEIGHT_KG = 70.0  # fallback used if no measurement has been logged yet


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS workouts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            exercise_name TEXT NOT NULL,
            category TEXT,
            sets INTEGER,
            reps INTEGER,
            weight_kg REAL,
            duration_min REAL,
            calories_burned REAL,
            notes TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS measurements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            weight_kg REAL,
            body_fat_pct REAL,
            chest_cm REAL,
            waist_cm REAL,
            hips_cm REAL,
            arms_cm REAL,
            thighs_cm REAL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            goal_type TEXT NOT NULL,
            label TEXT NOT NULL,
            target_value REAL NOT NULL,
            unit TEXT,
            deadline TEXT,
            created_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS iot_readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            device_id TEXT,
            heart_rate INTEGER,
            steps INTEGER,
            calories_iot REAL
        )
    """)

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Page route
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------------------
# Exercise presets (used by the front-end to populate the exercise dropdown
# and to auto-calculate calories client-side before submitting)
# ---------------------------------------------------------------------------
@app.route("/api/exercises")
def get_exercises():
    return jsonify(EXERCISE_PRESETS)


# ---------------------------------------------------------------------------
# Workouts
# ---------------------------------------------------------------------------
def latest_body_weight(db):
    row = db.execute(
        "SELECT weight_kg FROM measurements WHERE weight_kg IS NOT NULL ORDER BY date DESC, id DESC LIMIT 1"
    ).fetchone()
    return row["weight_kg"] if row and row["weight_kg"] else DEFAULT_BODY_WEIGHT_KG


@app.route("/api/workouts", methods=["GET"])
def get_workouts():
    db = get_db()
    limit = request.args.get("limit", default=200, type=int)
    rows = db.execute(
        "SELECT * FROM workouts ORDER BY date DESC, id DESC LIMIT ?", (limit,)
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/workouts", methods=["POST"])
def add_workout():
    data = request.get_json(force=True)
    db = get_db()

    exercise_name = data.get("exercise_name", "").strip()
    if not exercise_name:
        return jsonify({"error": "exercise_name is required"}), 400

    sets = float(data.get("sets") or 0)
    reps = float(data.get("reps") or 0)
    weight_kg = float(data.get("weight_kg") or 0)
    duration_min = float(data.get("duration_min") or 0)
    date = data.get("date") or datetime.now().strftime("%Y-%m-%d")
    notes = data.get("notes", "")

    preset = EXERCISE_PRESETS.get(exercise_name)
    met = preset["met"] if preset else float(data.get("met", 4.0))
    category = preset["category"] if preset else data.get("category", "Other")

    # If no explicit duration was given, estimate ~40 seconds per rep as a
    # rough basis for calorie calculation on strength work.
    effective_duration = duration_min if duration_min > 0 else (sets * reps * 40 / 60.0)
    body_weight = latest_body_weight(db)
    calories = round(met * body_weight * (effective_duration / 60.0), 1)

    cur = db.execute(
        """INSERT INTO workouts
           (date, exercise_name, category, sets, reps, weight_kg, duration_min, calories_burned, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (date, exercise_name, category, sets, reps, weight_kg, effective_duration, calories, notes),
    )
    db.commit()
    new_row = db.execute("SELECT * FROM workouts WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(dict(new_row)), 201


@app.route("/api/workouts/<int:workout_id>", methods=["DELETE"])
def delete_workout(workout_id):
    db = get_db()
    db.execute("DELETE FROM workouts WHERE id = ?", (workout_id,))
    db.commit()
    return jsonify({"deleted": workout_id})


# ---------------------------------------------------------------------------
# Body measurements
# ---------------------------------------------------------------------------
@app.route("/api/measurements", methods=["GET"])
def get_measurements():
    db = get_db()
    rows = db.execute("SELECT * FROM measurements ORDER BY date ASC, id ASC").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/measurements", methods=["POST"])
def add_measurement():
    data = request.get_json(force=True)
    db = get_db()
    date = data.get("date") or datetime.now().strftime("%Y-%m-%d")

    fields = ["weight_kg", "body_fat_pct", "chest_cm", "waist_cm", "hips_cm", "arms_cm", "thighs_cm"]
    values = [float(data[f]) if data.get(f) not in (None, "") else None for f in fields]

    cur = db.execute(
        f"""INSERT INTO measurements (date, {", ".join(fields)})
            VALUES (?, {", ".join(["?"] * len(fields))})""",
        (date, *values),
    )
    db.commit()
    new_row = db.execute("SELECT * FROM measurements WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(dict(new_row)), 201


# ---------------------------------------------------------------------------
# Goals
# ---------------------------------------------------------------------------
@app.route("/api/goals", methods=["GET"])
def get_goals():
    db = get_db()
    rows = db.execute("SELECT * FROM goals ORDER BY id DESC").fetchall()
    goals = [dict(r) for r in rows]
    for goal in goals:
        goal["current_value"] = compute_goal_progress(db, goal)
    return jsonify(goals)


def compute_goal_progress(db, goal):
    """Compute current progress for a goal based on live data in other tables."""
    today = datetime.now().strftime("%Y-%m-%d")
    week_start = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

    if goal["goal_type"] == "daily_calories":
        row = db.execute(
            "SELECT COALESCE(SUM(calories_burned),0) AS total FROM workouts WHERE date = ?",
            (today,),
        ).fetchone()
        return row["total"]

    if goal["goal_type"] == "weekly_workouts":
        row = db.execute(
            "SELECT COUNT(DISTINCT date) AS cnt FROM workouts WHERE date >= ?",
            (week_start,),
        ).fetchone()
        return row["cnt"]

    if goal["goal_type"] == "target_weight":
        row = db.execute(
            "SELECT weight_kg FROM measurements WHERE weight_kg IS NOT NULL ORDER BY date DESC, id DESC LIMIT 1"
        ).fetchone()
        return row["weight_kg"] if row else None

    if goal["goal_type"] == "daily_steps":
        row = db.execute(
            "SELECT COALESCE(SUM(steps),0) AS total FROM iot_readings WHERE substr(timestamp,1,10) = ?",
            (today,),
        ).fetchone()
        return row["total"]

    return None


@app.route("/api/goals", methods=["POST"])
def add_goal():
    data = request.get_json(force=True)
    db = get_db()
    cur = db.execute(
        """INSERT INTO goals (goal_type, label, target_value, unit, deadline, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (
            data["goal_type"],
            data["label"],
            float(data["target_value"]),
            data.get("unit", ""),
            data.get("deadline"),
            datetime.now().strftime("%Y-%m-%d"),
        ),
    )
    db.commit()
    new_row = db.execute("SELECT * FROM goals WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(dict(new_row)), 201


@app.route("/api/goals/<int:goal_id>", methods=["DELETE"])
def delete_goal(goal_id):
    db = get_db()
    db.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
    db.commit()
    return jsonify({"deleted": goal_id})


# ---------------------------------------------------------------------------
# IoT wearable data
# A companion script (iot/iot_simulator.py) periodically POSTs readings here,
# the way a real Bluetooth/WiFi fitness band or heart-rate strap would push
# data to a paired app's backend.
# ---------------------------------------------------------------------------
@app.route("/api/iot/data", methods=["POST"])
def receive_iot_data():
    data = request.get_json(force=True)
    db = get_db()
    timestamp = data.get("timestamp") or datetime.now().isoformat(timespec="seconds")
    db.execute(
        """INSERT INTO iot_readings (timestamp, device_id, heart_rate, steps, calories_iot)
           VALUES (?, ?, ?, ?, ?)""",
        (
            timestamp,
            data.get("device_id", "sim-band-01"),
            data.get("heart_rate"),
            data.get("steps"),
            data.get("calories_iot"),
        ),
    )
    db.commit()
    return jsonify({"status": "ok"}), 201


@app.route("/api/iot/latest")
def get_latest_iot():
    db = get_db()
    row = db.execute("SELECT * FROM iot_readings ORDER BY id DESC LIMIT 1").fetchone()
    return jsonify(dict(row) if row else {})


@app.route("/api/iot/history")
def get_iot_history():
    db = get_db()
    limit = request.args.get("limit", default=30, type=int)
    rows = db.execute(
        "SELECT * FROM iot_readings ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return jsonify([dict(r) for r in rows][::-1])


# ---------------------------------------------------------------------------
# Dashboard summary (aggregated stats for the home screen)
# ---------------------------------------------------------------------------
@app.route("/api/dashboard")
def dashboard_summary():
    db = get_db()
    today = datetime.now().strftime("%Y-%m-%d")
    week_start = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

    today_calories = db.execute(
        "SELECT COALESCE(SUM(calories_burned),0) AS v FROM workouts WHERE date = ?", (today,)
    ).fetchone()["v"]

    week_workouts = db.execute(
        "SELECT COUNT(DISTINCT date) AS v FROM workouts WHERE date >= ?", (week_start,)
    ).fetchone()["v"]

    week_calories = db.execute(
        "SELECT COALESCE(SUM(calories_burned),0) AS v FROM workouts WHERE date >= ?", (week_start,)
    ).fetchone()["v"]

    total_sets = db.execute(
        "SELECT COALESCE(SUM(sets),0) AS v FROM workouts WHERE date = ?", (today,)
    ).fetchone()["v"]

    latest_weight_row = db.execute(
        "SELECT weight_kg, date FROM measurements WHERE weight_kg IS NOT NULL ORDER BY date DESC, id DESC LIMIT 1"
    ).fetchone()

    latest_iot = db.execute("SELECT * FROM iot_readings ORDER BY id DESC LIMIT 1").fetchone()

    today_steps = db.execute(
        "SELECT COALESCE(SUM(steps),0) AS v FROM iot_readings WHERE substr(timestamp,1,10) = ?", (today,)
    ).fetchone()["v"]

    return jsonify({
        "today_calories": round(today_calories, 1),
        "week_workouts": week_workouts,
        "week_calories": round(week_calories, 1),
        "today_sets": total_sets,
        "latest_weight": dict(latest_weight_row) if latest_weight_row else None,
        "latest_iot": dict(latest_iot) if latest_iot else None,
        "today_steps": today_steps,
    })


if __name__ == "__main__":
    init_db()
    app.run(debug=True, host="0.0.0.0", port=5000)
