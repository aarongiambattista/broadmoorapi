import os
import json
import logging
import pyodbc
from pywebpush import webpush, WebPushException

# Environment / App Settings
SQL_SERVER = os.environ.get("SQL_SERVER_NAME")
SQL_DB = os.environ.get("SQL_DB_NAME")
SQL_USER = os.environ.get("SQL_USERNAME")
SQL_PASS = os.environ.get("SQL_PASSWORD")
SQL_CONN_STR = os.environ.get("SqlConnectionString")

# VAPID Keys for Web Push
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "")
VAPID_CLAIMS_SUB = os.environ.get("VAPID_CLAIMS_SUB", "mailto:admin@broadmoorweather.giambattista.io")

def get_db_connection():
    """Returns a pyodbc connection object using either connection string or parts."""
    if SQL_CONN_STR:
        return pyodbc.connect(SQL_CONN_STR, timeout=30)
    
    conn_str = (
        f"DRIVER={{ODBC Driver 18 for SQL Server}};"
        f"SERVER={SQL_SERVER};"
        f"DATABASE={SQL_DB};"
        f"UID={SQL_USER};"
        f"PWD={SQL_PASS};"
        f"Encrypt=yes;"
        f"TrustServerCertificate=no;"
        f"Connection Timeout=30;"
    )
    return pyodbc.connect(conn_str)

def send_web_push(subscription_info, payload_data):
    """
    Sends a push notification to a single Web Push subscription.
    Returns (success: bool, status_code: int, error_msg: str)
    """
    if not VAPID_PRIVATE_KEY or not VAPID_PUBLIC_KEY:
        logging.warning("VAPID keys not configured in environment variables.")
        return False, 500, "VAPID keys not configured"

    try:
        response = webpush(
            subscription_info=subscription_info,
            data=json.dumps(payload_data),
            vapid_private_key=VAPID_PRIVATE_KEY,
            vapid_claims={"sub": VAPID_CLAIMS_SUB}
        )
        return True, response.status_code, ""
    except WebPushException as ex:
        status_code = ex.response.status_code if ex.response is not None else 500
        logging.error(f"WebPushException: {ex}")
        return False, status_code, str(ex)
    except Exception as ex:
        logging.error(f"Failed to send web push: {ex}")
        return False, 500, str(ex)

def broadcast_alert(alert_type, title, message, url="/", data=None):
    """
    Broadcasts an alert to all active subscribers with appropriate preferences.
    Removes invalid/expired endpoints (HTTP 404 / 410).
    Returns count of successfully notified devices.
    """
    conn = None
    notified_count = 0
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Query subscribers based on alert type
        if alert_type == 'HEAVY_RAIN':
            query = "SELECT id, endpoint, p256dh_key, auth_key FROM dbo.PushSubscriptions WHERE rain_alerts_enabled = 1"
        elif alert_type == 'THUNDERSTORM':
            query = "SELECT id, endpoint, p256dh_key, auth_key FROM dbo.PushSubscriptions WHERE lightning_alerts_enabled = 1"
        else:
            query = "SELECT id, endpoint, p256dh_key, auth_key FROM dbo.PushSubscriptions"

        cursor.execute(query)
        subscribers = cursor.fetchall()

        payload = {
            "title": title,
            "body": message,
            "icon": "/pwa-192x192.png",
            "badge": "/pwa-192x192.png",
            "url": url,
            "tag": f"weather-alert-{alert_type.lower()}",
            "data": data or {}
        }

        expired_ids = []
        for sub in subscribers:
            sub_id, endpoint, p256dh, auth = sub
            sub_info = {
                "endpoint": endpoint,
                "keys": {
                    "p256dh": p256dh,
                    "auth": auth
                }
            }
            success, status_code, _ = send_web_push(sub_info, payload)
            if success:
                notified_count += 1
            elif status_code in (404, 410):
                # Subscription expired or unsubscribed on browser side
                expired_ids.append(sub_id)

        # Cleanup expired subscriptions
        if expired_ids:
            placeholders = ",".join(["?" for _ in expired_ids])
            cursor.execute(f"DELETE FROM dbo.PushSubscriptions WHERE id IN ({placeholders})", expired_ids)
            conn.commit()
            logging.info(f"Cleaned up {len(expired_ids)} expired subscriptions.")

        return notified_count

    except Exception as e:
        logging.error(f"Error in broadcast_alert: {e}")
        return notified_count
    finally:
        if conn:
            conn.close()
