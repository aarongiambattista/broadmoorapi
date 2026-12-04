import azure.functions as func
import json
import time
import os
import logging
from push_service import VAPID_PUBLIC_KEY, get_db_connection, broadcast_alert
from weather_timer import bp as timer_bp

app = func.FunctionApp()
app.register_functions(timer_bp)

@app.route(route="GetWeather", auth_level=func.AuthLevel.ANONYMOUS)
@app.sql_input(arg_name="weatherData",
               command_text="SELECT * FROM dbo.WeatherData WHERE dateutc >= DATEDIFF_BIG(MILLISECOND, '1970-01-01', DATEADD(DAY, -30, GETUTCDATE())) ORDER BY dateutc DESC",
               connection_string_setting="SqlConnectionString")
def GetWeather(req: func.HttpRequest, weatherData: func.SqlRowList) -> func.HttpResponse:
    hours_str = req.params.get("hours")
    try:
        hours = int(hours_str) if hours_str else 24
    except ValueError:
        hours = 24

    cutoff_ms = int(time.time() * 1000) - (hours * 3600 * 1000)
    
    rows = []
    for row in weatherData:
        row_dict = dict(row)
        if row_dict.get('dateutc', 0) >= cutoff_ms:
            rows.append(row_dict)

    return func.HttpResponse(json.dumps(rows), mimetype="application/json")

@app.route(route="GetWeatherStats", auth_level=func.AuthLevel.ANONYMOUS)
@app.sql_input(arg_name="stats30d",
               command_text="SELECT MIN(tempf) AS temp_low, MAX(tempf) AS temp_high, MIN(humidity) AS humidity_low, MAX(humidity) AS humidity_high, MIN(windspeedmph) AS wind_low, MAX(windspeedmph) AS wind_high, MIN(baromrelin) AS pressure_low, MAX(baromrelin) AS pressure_high FROM dbo.WeatherData WHERE dateutc >= DATEDIFF_BIG(MILLISECOND, '1970-01-01', DATEADD(DAY, -30, GETUTCDATE()))",
               connection_string_setting="SqlConnectionString")
@app.sql_input(arg_name="statsAllTime",
               command_text="SELECT MIN(tempf) AS temp_low, MAX(tempf) AS temp_high, MIN(humidity) AS humidity_low, MAX(humidity) AS humidity_high, MIN(windspeedmph) AS wind_low, MAX(windspeedmph) AS wind_high, MIN(baromrelin) AS pressure_low, MAX(baromrelin) AS pressure_high FROM dbo.WeatherData",
               connection_string_setting="SqlConnectionString")
def GetWeatherStats(req: func.HttpRequest, stats30d: func.SqlRowList, statsAllTime: func.SqlRowList) -> func.HttpResponse:
    result = {
        "stats30d": dict(list(stats30d)[0]) if stats30d else {},
        "statsAllTime": dict(list(statsAllTime)[0]) if statsAllTime else {}
    }
    return func.HttpResponse(json.dumps(result), mimetype="application/json")

@app.route(route="GetWeatherYearAgo", auth_level=func.AuthLevel.ANONYMOUS)
@app.sql_input(arg_name="weatherData",
               command_text="SELECT * FROM dbo.WeatherData WHERE dateutc >= DATEDIFF_BIG(MILLISECOND, '1970-01-01', DATEADD(DAY, -1, DATEADD(YEAR, -1, GETUTCDATE()))) AND dateutc <= DATEDIFF_BIG(MILLISECOND, '1970-01-01', DATEADD(YEAR, -1, GETUTCDATE())) ORDER BY dateutc DESC",
               connection_string_setting="SqlConnectionString")
def GetWeatherYearAgo(req: func.HttpRequest, weatherData: func.SqlRowList) -> func.HttpResponse:
    rows = [dict(row) for row in weatherData]
    return func.HttpResponse(json.dumps(rows), mimetype="application/json")

@app.route(route="PushPublicKey", auth_level=func.AuthLevel.ANONYMOUS, methods=["GET"])
def PushPublicKey(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps({"publicKey": VAPID_PUBLIC_KEY}),
        mimetype="application/json"
    )

@app.route(route="PushSubscribe", auth_level=func.AuthLevel.ANONYMOUS, methods=["POST"])
def PushSubscribe(req: func.HttpRequest) -> func.HttpResponse:
    try:
        req_body = req.get_json()
        subscription = req_body.get("subscription", {})
        preferences = req_body.get("preferences", {})

        endpoint = subscription.get("endpoint")
        keys = subscription.get("keys", {})
        p256dh = keys.get("p256dh")
        auth = keys.get("auth")

        if not endpoint or not p256dh or not auth:
            return func.HttpResponse(
                json.dumps({"error": "Missing endpoint or keys"}),
                status_code=400,
                mimetype="application/json"
            )

        rain_alerts = 1 if preferences.get("rainAlerts", True) else 0
        lightning_alerts = 1 if preferences.get("lightningAlerts", True) else 0
        user_agent = req.headers.get("User-Agent", "")[:500]

        conn = get_db_connection()
        cursor = conn.cursor()

        # Upsert subscription
        sql = """
        IF EXISTS (SELECT 1 FROM dbo.PushSubscriptions WHERE endpoint = ?)
        BEGIN
            UPDATE dbo.PushSubscriptions
            SET p256dh_key = ?, auth_key = ?, user_agent = ?,
                rain_alerts_enabled = ?, lightning_alerts_enabled = ?
            WHERE endpoint = ?;
        END
        ELSE
        BEGIN
            INSERT INTO dbo.PushSubscriptions (endpoint, p256dh_key, auth_key, user_agent, rain_alerts_enabled, lightning_alerts_enabled)
            VALUES (?, ?, ?, ?, ?, ?);
        END
        """
        cursor.execute(sql, (
            endpoint, p256dh, auth, user_agent, rain_alerts, lightning_alerts, endpoint,
            endpoint, p256dh, auth, user_agent, rain_alerts, lightning_alerts
        ))
        conn.commit()
        conn.close()

        return func.HttpResponse(
            json.dumps({"success": True, "message": "Subscription registered successfully"}),
            mimetype="application/json"
        )
    except Exception as e:
        logging.error(f"PushSubscribe error: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )

@app.route(route="PushUnsubscribe", auth_level=func.AuthLevel.ANONYMOUS, methods=["POST"])
def PushUnsubscribe(req: func.HttpRequest) -> func.HttpResponse:
    try:
        req_body = req.get_json()
        endpoint = req_body.get("endpoint")

        if not endpoint:
            return func.HttpResponse(
                json.dumps({"error": "Missing endpoint"}),
                status_code=400,
                mimetype="application/json"
            )

        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM dbo.PushSubscriptions WHERE endpoint = ?", (endpoint,))
        conn.commit()
        conn.close()

        return func.HttpResponse(
            json.dumps({"success": True, "message": "Subscription removed"}),
            mimetype="application/json"
        )
    except Exception as e:
        logging.error(f"PushUnsubscribe error: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )

@app.route(route="TestPushAlert", auth_level=func.AuthLevel.ANONYMOUS, methods=["POST"])
def TestPushAlert(req: func.HttpRequest) -> func.HttpResponse:
    try:
        req_body = req.get_json() if req.get_body() else {}
        alert_type = req_body.get("type", "TEST")
        title = req_body.get("title", "⚡ Broadmoor Weather Alert Test")
        message = req_body.get("message", "This is a test notification from Broadmoor Weather Station.")

        count = broadcast_alert(alert_type, title, message)
        return func.HttpResponse(
            json.dumps({"success": True, "subscribersNotified": count}),
            mimetype="application/json"
        )
    except Exception as e:
        logging.error(f"TestPushAlert error: {e}")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )
