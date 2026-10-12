"""
IoT Wearable Simulator
-----------------------
Mimics a Bluetooth/WiFi fitness band (heart-rate strap + pedometer) that
periodically pushes readings to the Gym Fitness Tracker's backend API.

In a real deployment, this logic would run on the wearable's microcontroller
(e.g. an ESP32 with a MAX30102 heart-rate sensor and an accelerometer for
step counting), pushing JSON payloads over WiFi to the same /api/iot/data
endpoint. This script fakes those readings so the dashboard's "Live Wearable
Feed" has something to display without needing real hardware.

Usage:
    python iot_simulator.py
    python iot_simulator.py --url http://localhost:5000/api/iot/data --interval 3
"""

import argparse
import random
import time
from datetime import datetime

import requests


class WearableState:
    """Keeps the simulation smooth: heart rate drifts instead of jumping
    randomly, and steps only ever go up during the session, like a real
    pedometer would."""

    def __init__(self):
        self.heart_rate = 78
        self.steps = 0
        self.calories = 0.0

    def tick(self, active_probability=0.5):
        # Simulate resting vs. active (mid-set) heart rate.
        is_active = random.random() < active_probability
        target = random.randint(120, 165) if is_active else random.randint(65, 90)
        self.heart_rate += int((target - self.heart_rate) * 0.35 + random.randint(-2, 2))
        self.heart_rate = max(55, min(190, self.heart_rate))

        new_steps = random.randint(15, 60) if is_active else random.randint(0, 8)
        self.steps += new_steps
        self.calories += new_steps * 0.045  # rough steps -> kcal estimate

        return {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "device_id": "sim-band-01",
            "heart_rate": self.heart_rate,
            "steps": self.steps,
            "calories_iot": round(self.calories, 1),
        }


def run(url: str, interval: float):
    state = WearableState()
    print(f"[iot_simulator] Streaming simulated wearable data to {url} every {interval}s. Ctrl+C to stop.")
    while True:
        payload = state.tick()
        try:
            resp = requests.post(url, json=payload, timeout=5)
            status = resp.status_code
        except requests.exceptions.RequestException as exc:
            status = f"ERROR ({exc})"
        print(f"[iot_simulator] HR={payload['heart_rate']:>3} bpm  steps={payload['steps']:>5}  -> {status}")
        time.sleep(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulate a wearable fitness band pushing IoT data.")
    parser.add_argument("--url", default="http://localhost:5000/api/iot/data", help="Backend endpoint to POST readings to")
    parser.add_argument("--interval", type=float, default=3.0, help="Seconds between readings")
    args = parser.parse_args()

    try:
        run(args.url, args.interval)
    except KeyboardInterrupt:
        print("\n[iot_simulator] Stopped.")
