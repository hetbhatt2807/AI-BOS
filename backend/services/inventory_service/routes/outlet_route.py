from flask import Blueprint, request, jsonify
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
        new_outlet = Outlet(name=data.get("name"), location=data.get("location"), type=data.get("type"), business_id=user.business_id)
        db.add(new_outlet); db.commit()
        return jsonify({"message": "Outlet created", "id": new_outlet.id})
    finally:
        db.close()

def _ensure_default_outlets(db):
    user, error = load_business_context(db)
    if error:
        return []
    query = db.query(Outlet).filter(Outlet.business_id == user.business_id)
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
        outlets = db.query(Outlet).filter(Outlet.business_id == user.business_id).all()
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
