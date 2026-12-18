"""Provider-neutral SMS webhook for pharmacy stock threshold alerts.

The configured webhook receives JSON containing ``to`` and ``message`` and
may be a small adapter for the SMS provider selected by the deployment.
"""

import os
import time

import requests

from backend.shared.utils.logger import logger

_last_sent_by_alert = {}
_last_attempt_by_alert = {}
_ALERT_COOLDOWN_SECONDS = 4 * 60 * 60
_RETRY_COOLDOWN_SECONDS = 15 * 60


def send_admin_sms(message):
    phone = os.environ.get("AI_BOS_ADMIN_PHONE", "").strip()
    webhook_url = os.environ.get("AI_BOS_SMS_WEBHOOK_URL", "").strip()
    if not phone or not webhook_url:
        return False

    headers = {"Content-Type": "application/json"}
    token = os.environ.get("AI_BOS_SMS_WEBHOOK_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        response = requests.post(
            webhook_url,
            json={"to": phone, "message": message},
            headers=headers,
            timeout=5,
        )
        response.raise_for_status()
        return True
    except requests.RequestException:
        logger.exception("SMS webhook failed while delivering a low-stock alert")
        return False


def notify_if_stock_is_low(*, medicine_name, outlet_name, current_stock, reorder_level):
    if type(reorder_level) is not int or reorder_level <= 0 or current_stock > reorder_level:
        return False
    key = f"{outlet_name}:{medicine_name}"
    now = time.monotonic()
    if now - _last_sent_by_alert.get(key, 0) < _ALERT_COOLDOWN_SECONDS:
        return False
    if now - _last_attempt_by_alert.get(key, 0) < _RETRY_COOLDOWN_SECONDS:
        return False
    _last_attempt_by_alert[key] = now
    message = (
        f"Low stock at {outlet_name}: {medicine_name} has {current_stock} units left. "
        f"Restock threshold: {reorder_level}."
    )
    sent = send_admin_sms(message)
    if sent:
        _last_sent_by_alert[key] = now
    return sent
