from flask import Blueprint, request, jsonify
from sqlalchemy import func
from backend.database import SessionLocal
from backend.services.inventory_service.models.outlet import Outlet
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.role_middleware import role_required
from backend.shared.utils.business_context import load_business_context

outlet_bp = Blueprint("outlet", __name__)

@outlet_bp.route("/add", methods=["POST"])
@token_required
@role_required(["admin"])
def add_outlet():
    data = request.json

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        outlet_type = data.get("type")
        if outlet_type and outlet_type.lower() == "warehouse":
            return jsonify({"error": "Source warehouses are configured separately"}), 400
        new_outlet = Outlet(name=data.get("name"), location=data.get("location"), type=outlet_type, business_id=user.business_id)
        db.add(new_outlet); db.commit()
        return jsonify({"message": "Outlet created", "id": new_outlet.id})
    finally:
        db.close()

def _ensure_default_outlets(db):
    user, error = load_business_context(db)
    if error:
        return []
    query = db.query(Outlet).filter(
        Outlet.business_id == user.business_id,
        func.lower(func.coalesce(Outlet.type, "")) != "warehouse",
    )
    if user.role != "admin": query = query.filter(Outlet.id == user.outlet_id)
    outlets = query.all()
    if not outlets:
        store_a = Outlet(name="Store A - MedixCare Main Branch", location="Ambawadi", type="Retail & Wholesale", business_id=user.business_id)
        store_b = Outlet(name="Store B - MedixCare Bopal Branch", location="Bopal", type="Retail Branch", business_id=user.business_id)
        db.add(store_a)
        db.add(store_b)
        db.commit()
        outlets = query.all()
    return outlets

@outlet_bp.route("/public-list", methods=["GET"])
def public_outlets():
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        outlets = db.query(Outlet).filter(
            Outlet.business_id == user.business_id,
            func.lower(func.coalesce(Outlet.type, "")) != "warehouse",
        ).all()
        if user.role != "admin": outlets = [o for o in outlets if o.id == user.outlet_id]
        result = [{"id": o.id, "name": o.name, "location": o.location, "type": o.type} for o in outlets]
        return jsonify(result)
    finally:
        db.close()

@outlet_bp.route("/all", methods=["GET"])
@token_required
def get_outlets():
    db = SessionLocal()
    try:
        outlets = _ensure_default_outlets(db)
        result = [{"id": o.id, "name": o.name, "location": o.location, "type": o.type} for o in outlets]
        return jsonify(result)
    finally:
        db.close()


@outlet_bp.route("/warehouses", methods=["GET"])
@token_required
@role_required(["admin", "pharmacist"])
def get_source_warehouses():
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        warehouses = db.query(Outlet).filter(
            Outlet.business_id == user.business_id,
            func.lower(func.coalesce(Outlet.type, "")) == "warehouse",
            Outlet.name.in_(["MedSupply Central", "PharmaHub"]),
        ).order_by(Outlet.id).all()
        return jsonify([{
            "id": outlet.id,
            "name": outlet.name,
            "location": outlet.location,
            "type": outlet.type,
        } for outlet in warehouses])
    finally:
        db.close()
