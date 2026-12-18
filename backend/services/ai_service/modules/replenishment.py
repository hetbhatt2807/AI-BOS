"""Outlet-scoped low-stock alerts and short-term reorder suggestions."""

from dataclasses import replace
from datetime import date

from sqlalchemy import func

from backend.database import SessionLocal
from backend.services.inventory_service.models.batch import Batch
from backend.services.inventory_service.models.inventory import Inventory
from backend.services.inventory_service.models.medicine import Medicine
from backend.services.inventory_service.models.outlet import Outlet
from backend.services.ai_service.modules.demand_prediction import predict_demand
from backend.services.ai_service.modules.tenant_scope import scoped_medicines, scoped_outlets


def get_replenishment(scope):
    db = SessionLocal()
    try:
        medicines = scoped_medicines(db, scope).all()
        outlets_query = db.query(Outlet).filter(Outlet.business_id == scope.business_id)
        if scope.role == "warehouse":
            outlets_query = outlets_query.filter(func.lower(func.coalesce(Outlet.type, "")) != "warehouse")
        elif scope.restrict_outlet:
            outlets_query = scoped_outlets(db, scope)
        outlets = outlets_query.all()
        suggestions = []

        for outlet in outlets:
            for medicine in medicines:
                batches = db.query(Batch).filter(
                    Batch.medicine_id == medicine.id,
                    Batch.outlet_id == outlet.id,
                ).all()
                if batches:
                    # Pharmacy sales deduct batches directly. Expired units are
                    # excluded because they cannot be dispensed.
                    outlet_stock = sum(
                        max(0, batch.quantity)
                        for batch in batches
                        if batch.expiry_date and batch.expiry_date >= date.today()
                    )
                    stock_source = "batches"
                else:
                    # Keep compatibility with stock initialized through the
                    # newer inventory ledger before batch receipt is used.
                    inventory = db.query(Inventory).filter_by(
                        business_id=scope.business_id,
                        outlet_id=outlet.id,
                        product_id=medicine.id,
                    ).first()
                    outlet_stock = max(0, inventory.quantity - inventory.reserved_quantity) if inventory else 0
                    stock_source = "inventory" if inventory else "none"

                inventory = db.query(Inventory).filter_by(
                    business_id=scope.business_id,
                    outlet_id=outlet.id,
                    product_id=medicine.id,
                ).first()
                configured_levels = [
                    level for level in (
                        medicine.reorder_level,
                        medicine.minimum_stock,
                        inventory.reorder_level if inventory else None,
                    ) if type(level) is int and level > 0
                ]
                reorder_level = max(configured_levels) if configured_levels else None

                prediction_scope = replace(scope, outlet_id=outlet.id)
                prediction = predict_demand(medicine.id, prediction_scope, outlet.id)
                forecast = prediction.get("predicted_demand")
                target = max(reorder_level or 0, forecast or 0)
                if target <= 0 or outlet_stock > target:
                    continue

                basis = []
                if reorder_level is not None:
                    basis.append("configured_reorder_level")
                if forecast is not None and forecast >= (reorder_level or 0):
                    basis.append("7_day_demand_estimate")
                suggestions.append({
                    "medicine": medicine.name,
                    "product_id": medicine.id,
                    "outlet_id": outlet.id,
                    "outlet_name": outlet.name,
                    "outlet_location": outlet.location,
                    "current_stock": outlet_stock,
                    "target_stock": target,
                    "stock_source": stock_source,
                    "reorder_level": reorder_level,
                    "predicted_demand": forecast,
                    "prediction_status": prediction.get("status", "unavailable"),
                    "forecast_days": prediction.get("forecast_days", 7),
                    "suggested_reorder": max(0, target - outlet_stock),
                    "basis": "+".join(basis) if basis else "7_day_demand_estimate",
                    "message": (
                        f"Low stock: {medicine.name} has {outlet_stock} units at "
                        f"{outlet.name}; replenish {max(0, target - outlet_stock)} units."
                    ),
                })
        return suggestions
    finally:
        db.close()
