from flask import Blueprint, jsonify, request
from backend.database import SessionLocal
from backend.services.inventory_service.models.medicine import Medicine
from backend.shared.utils.business_context import load_business_context
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.role_middleware import role_required
from backend.services.ai_service.modules.demand_prediction import predict_demand
from backend.services.ai_service.modules.anomaly_detection import detect_anomalies
from flask import request
from backend.services.ai_service.modules.chat_engine import process_query
from backend.services.ai_service.modules.replenishment import get_replenishment
from backend.services.ai_service.modules.tenant_scope import TenantScope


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
@role_required(["admin", "warehouse"])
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
    finally:
        db.close()
    result = predict_demand(medicine_id, scope)
    return jsonify(result)


@ai_bp.route("/anomalies", methods=["GET"])
@token_required
@role_required(["admin", "finance"])
def anomalies():
    scope, error = _authenticated_scope()
    if error:
        return error
    result = detect_anomalies(scope)
    return jsonify(result)

@ai_bp.route("/chat", methods=["POST"])
@token_required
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


