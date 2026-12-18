"""Transparent short-term demand estimate from recent pharmacy sales."""

from datetime import datetime, timedelta, timezone
from math import ceil

from backend.database import SessionLocal
from backend.services.ai_service.modules.tenant_scope import scoped_sales
from backend.services.sales_service.models.sale import Sale


# Retained for compatibility with callers that inspect the former capability flag.
HAS_ML = False
FORECAST_DAYS = 7
HISTORY_DAYS = 28


def predict_demand(medicine_id, scope, outlet_id=None):
    db = SessionLocal()
    try:
        today = datetime.now(timezone.utc).date()
        history_start = today - timedelta(days=HISTORY_DAYS - 1)
        sales = scoped_sales(db, scope).filter(
            Sale.medicine_id == medicine_id,
            Sale.timestamp >= datetime.combine(history_start, datetime.min.time()),
            Sale.timestamp < datetime.combine(today + timedelta(days=1), datetime.min.time()),
        ).order_by(Sale.timestamp).all()
        if outlet_id is not None:
            sales = [sale for sale in sales if sale.outlet_id == outlet_id]

        valid_sales = [sale for sale in sales if sale.timestamp and type(sale.quantity) is int and sale.quantity > 0]
        sale_days = {sale.timestamp.date() for sale in valid_sales}
        observed_span = (max(sale_days) - min(sale_days)).days + 1 if sale_days else 0
        if len(valid_sales) < 3 or len(sale_days) < 3 or observed_span < 14:
            return {
                "predicted_demand": None,
                "status": "insufficient_data",
                "forecast_days": FORECAST_DAYS,
                "observations": len(valid_sales),
                "observed_days": observed_span,
                "message": "A useful 7-day estimate needs at least 3 sales across 14 or more recent calendar days.",
            }

        recent_start = today - timedelta(days=6)
        recent_units = sum(sale.quantity for sale in valid_sales if sale.timestamp.date() >= recent_start)
        history_units = sum(sale.quantity for sale in valid_sales)
        recent_daily_rate = recent_units / FORECAST_DAYS
        history_daily_rate = history_units / HISTORY_DAYS

        # Give the last week more weight so changes in demand affect the estimate,
        # while retaining a 28-day baseline to smooth one unusually busy week.
        blended_daily_rate = (recent_daily_rate * 0.65) + (history_daily_rate * 0.35)
        forecast = ceil(blended_daily_rate * FORECAST_DAYS)
        return {
            "predicted_demand": forecast,
            "status": "estimated",
            "method": "weighted_recent_7_day_and_28_day_sales_rate",
            "forecast_days": FORECAST_DAYS,
            "history_days": HISTORY_DAYS,
            "observed_units": history_units,
            "recent_7_day_units": recent_units,
            "observations": len(valid_sales),
            "observed_days": observed_span,
            "message": "7-day estimate weighted toward the latest week; this is a sales-based estimate, not a clinical or machine-learning forecast.",
        }
    finally:
        db.close()
