import azure.functions as func
import logging
import datetime
import os
import json
import requests
import pyodbc
import time
from push_service import get_db_connection, broadcast_alert

# Initialize the Function App
app = func.FunctionApp()

# --- CONFIGURATION (Load from Environment Variables) ---
API_URL = os.environ.get("AMBIENT_WEATHER_API_URL")
TABLE_NAME = 'WeatherData'

# Alert Cooldowns (in minutes)
ALERT_COOLDOWN_MINUTES = int(os.environ.get("ALERT_COOLDOWN_MINUTES", "45"))

# --- HELPER FUNCTIONS ---
def get_weather_data():
    try:
        response = requests.get(API_URL, timeout=15)
        response.raise_for_status()
        data = response.json()

        if data and isinstance(data, list) and len(data) > 0:
            if 'lastData' in data[0]:
                return data[0]['lastData']
            else:
                logging.error("ERROR: API response is missing the 'lastData' key.")
                return None
        else:
            logging.error("ERROR: API response was empty or not in the expected list format.")
            return None
    except Exception as e:
        logging.error(f"ERROR: Failed to fetch weather data. Details: {e}")
        return None

def check_and_send_alerts(data, conn):
    """
    Checks weather thresholds and dispatches push notifications if criteria are met:
    1. Heavy Rain: hourlyrainin >= 1.5 in/hr
    2. Thunderstorm: lightning_distance <= 10 miles and lightning_time within last 20 mins
    """
    try:
        cursor = conn.cursor()
        now_utc = datetime.datetime.utcnow()
        now_epoch_ms = int(time.time() * 1000)

        # Helper to check cooldown against dbo.AlertHistory
        def is_on_cooldown(alert_type):
            try:
                cursor.execute(
                    "SELECT TOP 1 triggered_at FROM dbo.AlertHistory WHERE alert_type = ? ORDER BY triggered_at DESC",
                    (alert_type,)
                )
                row = cursor.fetchone()
                if row and row[0]:
                    last_triggered = row[0]
                    if isinstance(last_triggered, str):
                        last_triggered = datetime.datetime.fromisoformat(last_triggered)
                    elapsed = (now_utc - last_triggered).total_seconds() / 60.0
                    return elapsed < ALERT_COOLDOWN_MINUTES
                return False
            except Exception as e:
                logging.warning(f"Could not check cooldown for {alert_type}: {e}")
                return False

        def record_alert(alert_type, value, details, notified_count):
            try:
                cursor.execute(
                    "INSERT INTO dbo.AlertHistory (alert_type, value_recorded, details, triggered_at, subscribers_notified) VALUES (?, ?, ?, ?, ?)",
                    (alert_type, value, details, now_utc, notified_count)
                )
                conn.commit()
            except Exception as e:
                logging.error(f"Failed to record alert in history: {e}")

        # --- 1. HEAVY RAIN ALERT (>= 1.5 in/hr) ---
        hourly_rain = float(data.get('hourlyrainin') or 0.0)
        event_rain = float(data.get('eventrainin') or 0.0)

        if hourly_rain >= 1.5:
            if not is_on_cooldown('HEAVY_RAIN'):
                title = "🌧️ Heavy Rain Alert — Broadmoor"
                body = f"Heavy rain detected: {hourly_rain:.2f}\"/hr rate. Total event rain: {event_rain:.2f}\"."
                logging.info(f"Triggering Heavy Rain Alert: {body}")
                count = broadcast_alert('HEAVY_RAIN', title, body, data={"rainRate": hourly_rain, "eventRain": event_rain})
                record_alert('HEAVY_RAIN', hourly_rain, body, count)
            else:
                logging.info(f"Heavy rain detected ({hourly_rain}\"/hr), but alert is currently on cooldown.")

        # --- 2. THUNDERSTORM / LIGHTNING ALERT (<= 10 miles, recent strike) ---
        light_dist = data.get('lightning_distance')
        light_time = data.get('lightning_time')
        light_hour = data.get('lightning_hour') or 0

        if light_dist is not None and light_dist != '':
            light_dist_val = float(light_dist)
            is_recent = False

            if light_time is not None and light_time != '':
                try:
                    # lightning_time may be epoch ms or ISO string
                    lt_epoch = int(light_time) if str(light_time).isdigit() else int(datetime.datetime.fromisoformat(str(light_time)).timestamp() * 1000)
                    if (now_epoch_ms - lt_epoch) <= (20 * 60 * 1000): # within 20 mins
                        is_recent = True
                except Exception as e:
                    logging.warning(f"Error parsing lightning_time ({light_time}): {e}")
                    is_recent = True # fallback if strike detected with valid distance
            else:
                is_recent = True

            if light_dist_val <= 10.0 and is_recent:
                if not is_on_cooldown('THUNDERSTORM'):
                    title = "⚡ Thunderstorm Alert — Broadmoor"
                    body = f"Lightning detected {light_dist_val:.1f} miles away! {light_hour} strike(s) in the past hour."
                    logging.info(f"Triggering Thunderstorm Alert: {body}")
                    count = broadcast_alert('THUNDERSTORM', title, body, data={"distance": light_dist_val, "strikes": light_hour})
                    record_alert('THUNDERSTORM', light_dist_val, body, count)
                else:
                    logging.info(f"Lightning detected ({light_dist_val} mi), but alert is currently on cooldown.")

    except Exception as e:
        logging.error(f"Error evaluating weather alerts: {e}")

def insert_data_into_sql(data):
    columns = [
        'dateutc', 'tempf', 'humidity', 'windspeedmph', 'windgustmph', 'maxdailygust',
        'winddir', 'winddir_avg10m', 'uv', 'solarradiation', 'hourlyrainin', 'eventrainin',
        'dailyrainin', 'weeklyrainin', 'monthlyrainin', 'yearlyrainin', 'battout',
        'tempinf', 'humidityin', 'baromrelin', 'baromabsin', 'battin', 'lightning_day',
        'lightning_time', 'lightning_distance', 'batt_lightning', 'feelsLike',
        'dewPoint', 'feelsLikein', 'dewPointin', 'lightning_hour', 'date'
    ]

    if 'dateutc' not in data:
        logging.error("ERROR: 'dateutc' key not found. Aborting.")
        return

    conn = None
    try:
        cols_for_sql = ", ".join([f"[{col}]" for col in columns])
        placeholders = ", ".join(["?" for _ in columns])
        sql = f"INSERT INTO {TABLE_NAME} ({cols_for_sql}) VALUES ({placeholders});"
        values = tuple(data.get(col) for col in columns)

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(sql, values)
        conn.commit()
        logging.info(f"SUCCESS: Inserted data for {data.get('date')}.")

        # Check and send storm & heavy rain push alerts
        check_and_send_alerts(data, conn)

    except Exception as e:
        logging.error(f"ERROR: Database insertion failed. Details: {e}")
    finally:
        if conn:
            conn.close()

# --- MAIN ENTRY POINT (Runs every 3 minutes for timely alert detection) ---
@app.schedule(schedule="0 */3 * * * *", arg_name="myTimer", run_on_startup=True,
              use_monitor=False) 
def weather_timer(myTimer: func.TimerRequest) -> None:
    utc_timestamp = datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc).isoformat()
    
    if myTimer.past_due:
        logging.info('The timer is past due!')

    logging.info(f'Weather timer triggered at {utc_timestamp}')

    weather_data = get_weather_data()
    if weather_data:
        insert_data_into_sql(weather_data)