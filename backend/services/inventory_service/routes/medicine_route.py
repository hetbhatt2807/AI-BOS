from flask import Blueprint, request, jsonify
from sqlalchemy.exc import IntegrityError
from backend.database import SessionLocal
from backend.services.inventory_service.models.medicine import Medicine
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.role_middleware import role_required
from backend.shared.utils.business_context import load_business_context


medicine_bp = Blueprint("medicine", __name__)

# ADD MEDICINE
@medicine_bp.route("/add", methods=["POST"])
@token_required
def add_medicine():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    name = data.get("name")
    try:
        price = float(data.get("price"))
        cost_price = float(data.get("cost_price"))
    except (TypeError, ValueError):
        return jsonify({"error": "Price and cost price must be numbers"}), 400
    if not isinstance(name, str) or not name.strip():
        return jsonify({"error": "Medicine name is required"}), 400
    if price < 0 or cost_price < 0:
        return jsonify({"error": "Prices cannot be negative"}), 400
    reorder_level = data.get("reorder_level", 10)
    minimum_stock = data.get("minimum_stock")
    if type(reorder_level) is not int or reorder_level < 0:
        return jsonify({"error": "reorder_level must be a non-negative integer"}), 400
    if minimum_stock is not None and (type(minimum_stock) is not int or minimum_stock < 0):
        return jsonify({"error": "minimum_stock must be a non-negative integer"}), 400
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        new_med = Medicine(
            name=name.strip(),
            description=data.get("description"),
            price=price,
            cost_price=cost_price,
            category=data.get("category"),
            unit=data.get("unit") if isinstance(data.get("unit"), str) and data.get("unit").strip() else "unit",
            reorder_level=reorder_level,
            minimum_stock=minimum_stock,
            business_id=user.business_id,
        )
        db.add(new_med)
        db.commit()
        return jsonify({"message": "Medicine added", "id": new_med.id}), 201
    except IntegrityError:
        db.rollback()
        return jsonify({"error": "Unable to add medicine"}), 409
    finally:
        db.close()

# GET ALL MEDICINES
@medicine_bp.route("/all", methods=["GET"])
@token_required
def get_all_medicines():
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        meds = db.query(Medicine).filter(Medicine.business_id == user.business_id).order_by(Medicine.id).all()
        return jsonify([{
            "id": m.id,
            "name": m.name,
            "description": m.description,
            "price": m.price,
            "cost_price": m.cost_price,
            "category": m.category,
            "reorder_level": m.reorder_level,
            "minimum_stock": m.minimum_stock,
        } for m in meds])
    finally:
        db.close()


@medicine_bp.route("/<int:medicine_id>/reorder-level", methods=["PUT"])
@token_required
@role_required(["admin", "warehouse", "pharmacist"])
def update_reorder_level(medicine_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    reorder_level = data.get("reorder_level")
    if type(reorder_level) is not int or reorder_level < 0:
        return jsonify({"error": "reorder_level must be a non-negative integer"}), 400

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        medicine = db.query(Medicine).filter(
            Medicine.id == medicine_id,
            Medicine.business_id == user.business_id,
        ).first()
        if not medicine:
            return jsonify({"error": "Medicine not found"}), 404
        medicine.reorder_level = reorder_level
        db.commit()
        return jsonify({"message": "Low-stock alert level updated", "medicine_id": medicine.id,
                        "reorder_level": medicine.reorder_level})
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
