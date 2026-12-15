from flask import Blueprint, request, jsonify
from backend.database import SessionLocal
from backend.services.sales_service.models.customer import Customer
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.role_middleware import role_required
from backend.shared.utils.business_context import load_business_context

customer_bp = Blueprint("customer", __name__)

@customer_bp.route("/add", methods=["POST"])
@token_required
@role_required(["admin", "pharmacist"])
def add_customer():
    data = request.json
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        if not isinstance(data, dict) or not data.get("name") or not data.get("type"):
            return jsonify({"error": "Customer name and type are required"}), 400
        customer = Customer(name=data.get("name"), type=data.get("type"),
                            contact=data.get("contact"), business_id=user.business_id)
        db.add(customer)
        db.commit()
        return jsonify({"message": "Customer added", "id": customer.id})
    finally:
        db.close()

@customer_bp.route("/all", methods=["GET"])
@token_required
def get_customers():
    db = SessionLocal()

    try:
        user, error = load_business_context(db)
        if error: return error
        customers = db.query(Customer).filter(Customer.business_id == user.business_id).order_by(Customer.id).all()
        return jsonify([{"id": c.id, "name": c.name, "type": c.type, "contact": c.contact} for c in customers])
    finally:
        db.close()
