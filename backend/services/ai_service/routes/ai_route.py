from flask import Blueprint, jsonify, request
from backend.database import SessionLocal
from backend.services.inventory_service.models.medicine import Medicine
from backend.shared.utils.business_context import load_business_context
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.role_middleware import role_required
from backend.services.ai_service.modules.demand_prediction import predict_demand
from backend.services.ai_service.modules.anomaly_detection import detect_anomalies
from flask import request
import os
from backend.services.ai_service.modules.chat_engine import process_query
from backend.services.ai_service.modules.replenishment import get_replenishment
from backend.services.ai_service.modules.tenant_scope import TenantScope
from backend.services.notification_service.sms import notify_if_stock_is_low


ai_bp = Blueprint("ai", __name__)


def _authenticated_scope():
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return None, error
        return TenantScope.from_user(user), None
    finally:
        db.close()

@ai_bp.route("/predict/<int:medicine_id>", methods=["GET"])
@token_required
@role_required(["admin", "pharmacist"])
def demand_prediction(medicine_id):
    scope, error = _authenticated_scope()
    if error:
        return error
    db = SessionLocal()
    try:
        medicine = db.query(Medicine).filter(
            Medicine.id == medicine_id,
            Medicine.business_id == scope.business_id,
        ).first()
        if not medicine:
            return jsonify({"error": "Medicine not found"}), 404
        raw_outlet = request.args.get("outlet_id")
        if raw_outlet is not None and not raw_outlet.isdigit():
            return jsonify({"error": "outlet_id must be an integer"}), 400
        # An admin's global outlet selection forecasts across the whole
        # business; staff always remain restricted to their assigned outlet.
        outlet_id = int(raw_outlet) if raw_outlet is not None else (
            scope.outlet_id if scope.restrict_outlet else None
        )
        if outlet_id is not None:
            from backend.shared.utils.business_context import authorized_outlet
            from backend.services.auth_service.models.user import User
            user = db.query(User).filter(User.id == request.user.get("user_id")).first()
            if not user or not authorized_outlet(db, user, outlet_id):
                return jsonify({"error": "Outlet not found"}), 404
    finally:
        db.close()
    result = predict_demand(medicine_id, scope, outlet_id)
    return jsonify(result)


@ai_bp.route("/anomalies", methods=["GET"])
@token_required
@role_required(["admin"])
def anomalies():
    scope, error = _authenticated_scope()
    if error:
        return error
    result = detect_anomalies(scope)
    return jsonify(result)

@ai_bp.route("/chat", methods=["POST"])
@token_required
@role_required(["admin"])
def chat():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("query"), str) or not data["query"].strip():
        return jsonify({"error": "query must be a non-empty string"}), 400
    scope, error = _authenticated_scope()
    if error:
        return error

    response = process_query(data["query"], scope)

    return {"response": response}


@ai_bp.route("/replenishment", methods=["GET"])
@token_required
@role_required(["admin", "warehouse"])
def replenishment():
    scope, error = _authenticated_scope()
    if error:
        return error
    result = get_replenishment(scope)
    return jsonify(result)


@ai_bp.route("/low-stock-notifications", methods=["POST"])
@token_required
@role_required(["admin"])
def low_stock_notifications():
    scope, error = _authenticated_scope()
    if error:
        return error
    alerts = get_replenishment(scope)
    for alert in alerts:
        threshold = max(alert.get("reorder_level") or 0, alert.get("predicted_demand") or 0)
        if threshold > 0:
            notify_if_stock_is_low(
                medicine_name=alert["medicine"],
                outlet_name=alert["outlet_name"],
                current_stock=alert["current_stock"],
                reorder_level=threshold,
            )
    return jsonify({
        "alerts": alerts,
        "sms_configured": bool(
            os.environ.get("AI_BOS_ADMIN_PHONE")
            and os.environ.get("AI_BOS_SMS_WEBHOOK_URL")
        ),
    })


