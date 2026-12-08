# Rideau Canal Sensor Simulation

Part of the CST8916 Final Project, Real-time Monitoring System for Rideau Canal Skateway. Main documentation: [rideau-canal-monitoring](https://github.com/peng2026-cloud/rideau-canal-monitoring).

## 1. Overview

The simulator acts as three IoT sensors on the Rideau Canal Skateway: **Dow's Lake**, **Fifth Avenue** and **NAC**. Each sensor is a separate IoT Hub device and sends one JSON reading every 10 seconds with ice thickness, surface temperature, snow accumulation and external temperature.

Technologies: Python 3.12, Azure IoT Device SDK for Python (`azure-iot-device`), `python-dotenv`.

## 2. Prerequisites

- Python 3.10 or later
- An Azure IoT Hub with three registered devices: `dows-lake`, `fifth-avenue`, `nac`
- The primary connection string of each device (IoT Hub > Devices > device > Primary connection string)

## 3. Installation

```bash
git clone https://github.com/peng2026-cloud/rideau-canal-sensor-simulation.git
cd rideau-canal-sensor-simulation
python -m venv .venv
.venv\Scripts\activate          # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## 4. Configuration

Copy `.env.example` to `.env` and paste the three device connection strings:

```
DOWS_LAKE_CONNECTION_STRING=HostName=<hub>.azure-devices.net;DeviceId=dows-lake;SharedAccessKey=<key>
FIFTH_AVENUE_CONNECTION_STRING=HostName=<hub>.azure-devices.net;DeviceId=fifth-avenue;SharedAccessKey=<key>
NAC_CONNECTION_STRING=HostName=<hub>.azure-devices.net;DeviceId=nac;SharedAccessKey=<key>
```

`config/sensor_config.json` holds the send interval, each sensor's device ID, location name and baseline values, the noise level per metric and the allowed range per metric. The baselines are set so that Dow's Lake is usually Safe, Fifth Avenue usually Caution and NAC moves between Caution and Unsafe.

`.env` is listed in `.gitignore`, so the keys never reach GitHub.

## 5. Usage

```bash
python sensor_simulator.py               # run until Ctrl+C
python sensor_simulator.py --duration 30 # stop after 30 minutes
```

Each line of output is one message sent to IoT Hub:

```
[dows-lake] connected, sending every 10 s
[dows-lake] sent {"deviceId": "dows-lake", "location": "Dow's Lake", "timestamp": "2026-12-08T17:24:02Z", "iceThickness": 34.1, ...}
```

## 6. Code Structure

| Part | What it does |
|---|---|
| `load_config()` | Reads `config/sensor_config.json`. |
| `SensorState.next_reading()` | Produces the next reading as a random walk that is pulled back towards the baseline (10% per step) and clipped to the allowed range, so values drift like real ice and weather data. |
| `build_message()` | Adds `deviceId`, `location` and a UTC `timestamp`, then wraps the reading in an IoT Hub `Message` with `content_type = application/json` and `content_encoding = utf-8`, so Stream Analytics reads the body as JSON. |
| `run_sensor()` | One thread per sensor: connects with that device's connection string and sends a message every interval until stopped. |
| `main()` | Starts the three threads, handles Ctrl+C and the optional `--duration` limit. |

## 7. Sensor Data Format

| Field | Type | Unit | Example |
|---|---|---|---|
| `deviceId` | string | | `dows-lake` |
| `location` | string | | `Dow's Lake` |
| `timestamp` | string (ISO 8601, UTC) | | `2026-12-08T17:24:02Z` |
| `iceThickness` | number | cm | `34.1` |
| `surfaceTemperature` | number | °C | `-5.83` |
| `snowAccumulation` | number | cm | `3.17` |
| `externalTemperature` | number | °C | `-11.12` |

Example message:

```json
{
  "deviceId": "fifth-avenue",
  "location": "Fifth Avenue",
  "timestamp": "2026-12-08T17:24:13Z",
  "iceThickness": 28.68,
  "surfaceTemperature": -0.16,
  "snowAccumulation": 6.27,
  "externalTemperature": -8.21
}
```

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `missing ..._CONNECTION_STRING in .env, sensor skipped` | `.env` is missing or a variable name is misspelled; compare with `.env.example`. |
| `Unauthorized` or `IotHub has DisableLocalAuth flag set to true` | New IoT Hubs can have shared access keys disabled. Turn local authentication back on: `az iot hub update -n <hub> --set properties.disableLocalAuth=false`. |
| Messages sent but Stream Analytics shows no input | Check that the Stream Analytics input uses the same consumer group and that the job is Running. |
| Free tier stops accepting messages | The F1 tier allows 8,000 messages a day; three sensors every 10 seconds send 25,920 a day, so run the simulator only when needed (`--duration`). |
