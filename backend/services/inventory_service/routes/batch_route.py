from datetime import datetime

from flask import Blueprint, jsonify, request

from backend.database import SessionLocal
from backend.services.inventory_service.models.batch import Batch
from backend.services.inventory_service.models.medicine import Medicine
from backend.services.inventory_service.models.outlet import Outlet
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.business_context import authorized_outlet, load_business_context
from backend.shared.utils.role_middleware import role_required

batch_bp = Blueprint("batch", __name__)


@batch_bp.route("/add", methods=["POST"])
@token_required
@role_required(["admin", "warehouse", "pharmacist"])
def add_batch():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    medicine_id, outlet_id = data.get("medicine_id"), data.get("outlet_id")
    quantity, batch_number = data.get("quantity"), data.get("batch_number")
    if (type(medicine_id) is not int or type(outlet_id) is not int
            or type(quantity) is not int or quantity < 0
            or not isinstance(batch_number, str) or not batch_number.strip()):
        return jsonify({"error": "Valid medicine, outlet, batch number, and non-negative quantity are required"}), 400
    try:
        expiry_date = datetime.strptime(data.get("expiry_date", ""), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return jsonify({"error": "expiry_date must use YYYY-MM-DD format"}), 400

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        medicine = db.query(Medicine).filter(
            Medicine.id == medicine_id,
            Medicine.business_id == user.business_id,
        ).first()
        outlet = authorized_outlet(db, user, outlet_id)
        if not medicine or not outlet:
            return jsonify({"error": "Medicine or outlet not found"}), 404

        batch = Batch(
            medicine_id=medicine.id,
            batch_number=batch_number.strip(),
            expiry_date=expiry_date,
            quantity=quantity,
            outlet_id=outlet.id,
        )
        db.add(batch)
        db.commit()
        return jsonify({"message": "Batch added"}), 200
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@batch_bp.route("/all", methods=["GET"])
@token_required
def get_all_batches():
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        query = db.query(Batch, Medicine, Outlet).join(
            Medicine, Medicine.id == Batch.medicine_id
        ).join(Outlet, Outlet.id == Batch.outlet_id).filter(
            Medicine.business_id == user.business_id,
            Outlet.business_id == user.business_id,
        )
        if user.role != "admin":
            query = query.filter(Outlet.id == user.outlet_id)

        result = []
        for batch, medicine, outlet in query.order_by(Batch.id).all():
            result.append({
                "id": batch.id,
                "medicine_id": batch.medicine_id,
                "medicine_name": medicine.name,
                "batch_number": batch.batch_number,
                "expiry_date": batch.expiry_date.strftime("%Y-%m-%d") if batch.expiry_date else "",
                "quantity": batch.quantity,
                "outlet_id": batch.outlet_id,
                "outlet_name": outlet.name,
            })
        return jsonify(result)
    finally:
        db.close()
