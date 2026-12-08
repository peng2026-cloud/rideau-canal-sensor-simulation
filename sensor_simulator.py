# AI disclosure: drafted with Claude (Anthropic) and reviewed, run and tested by Peng Wang.
"""Simulate three Rideau Canal Skateway sensors and send their readings to Azure IoT Hub.

Each sensor runs in its own thread, connects with its own device connection string
and sends one JSON message every 10 seconds (configurable in config/sensor_config.json).
"""

import argparse
import json
import os
import random
import signal
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from azure.iot.device import IoTHubDeviceClient, Message
from dotenv import load_dotenv

CONFIG_PATH = Path(__file__).parent / "config" / "sensor_config.json"
METRICS = ("iceThickness", "surfaceTemperature", "snowAccumulation", "externalTemperature")

# Set by Ctrl+C or by --duration so every sensor thread stops cleanly.
stop_event = threading.Event()


def load_config(path: Path) -> dict:
    """Read the sensor list, baselines, noise levels and value limits."""
    with path.open(encoding="utf-8") as f:
        return json.load(f)


class SensorState:
    """Current readings of one sensor.

    Readings follow a random walk that is pulled back towards the sensor's baseline,
    so values drift slowly like real ice and weather data instead of jumping around.
    """

    def __init__(self, baseline: dict, noise: dict, limits: dict):
        self.baseline = baseline
        self.noise = noise
        self.limits = limits
        self.values = dict(baseline)

    def next_reading(self) -> dict:
        for metric in METRICS:
            current = self.values[metric]
            pull = 0.1 * (self.baseline[metric] - current)  # mean reversion
            step = random.gauss(0, self.noise[metric])
            low, high = self.limits[metric]
            self.values[metric] = min(high, max(low, current + pull + step))
        return {metric: round(value, 2) for metric, value in self.values.items()}


def build_message(device_id: str, location: str, reading: dict) -> Message:
    """Wrap one reading as a JSON IoT Hub message.

    content_type and content_encoding let Stream Analytics read the body as JSON.
    """
    payload = {
        "deviceId": device_id,
        "location": location,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        **reading,
    }
    message = Message(json.dumps(payload))
    message.content_type = "application/json"
    message.content_encoding = "utf-8"
    return message


def run_sensor(sensor: dict, config: dict) -> None:
    """Connect one device and send a reading every interval until stop_event is set."""
    connection_string = os.getenv(sensor["connection_string_env"])
    if not connection_string:
        print(f"[{sensor['device_id']}] missing {sensor['connection_string_env']} in .env, sensor skipped")
        return

    client = IoTHubDeviceClient.create_from_connection_string(connection_string)
    client.connect()
    state = SensorState(sensor["baseline"], config["noise"], config["limits"])
    interval = config["send_interval_seconds"]
    print(f"[{sensor['device_id']}] connected, sending every {interval} s")

    try:
        while not stop_event.is_set():
            message = build_message(sensor["device_id"], sensor["location"], state.next_reading())
            client.send_message(message)
            print(f"[{sensor['device_id']}] sent {message.data}")
            stop_event.wait(interval)  # sleeps, but wakes at once when stopping
    finally:
        client.shutdown()
        print(f"[{sensor['device_id']}] disconnected")


def main() -> None:
    parser = argparse.ArgumentParser(description="Rideau Canal Skateway sensor simulator")
    parser.add_argument("--duration", type=int, default=0,
                        help="stop after this many minutes (0 = run until Ctrl+C)")
    args = parser.parse_args()

    load_dotenv()
    config = load_config(CONFIG_PATH)
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())

    threads = [threading.Thread(target=run_sensor, args=(sensor, config), daemon=True)
               for sensor in config["sensors"]]
    for thread in threads:
        thread.start()

    deadline = time.monotonic() + args.duration * 60 if args.duration else None
    while any(t.is_alive() for t in threads):
        if deadline and time.monotonic() >= deadline:
            stop_event.set()
        time.sleep(0.5)
    print("Simulator stopped.")


if __name__ == "__main__":
    main()
