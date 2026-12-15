from flask import jsonify, request

from backend.database import SessionLocal
from backend.services.auth_service.models.user import User
from backend.services.inventory_service.models.outlet import Outlet


def load_business_context(db):
    claims = getattr(request, "user", {})
    user_id = claims.get("user_id")
    if not user_id:
        return None, (jsonify({"error": "Authenticated user is missing"}), 401)
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.business_id:
        return None, (jsonify({"error": "User is not assigned to a business"}), 403)
    return user, None


def authorized_outlet(db, user, outlet_id):
    outlet = db.query(Outlet).filter(
        Outlet.id == outlet_id,
        Outlet.business_id == user.business_id,
    ).first()
    if not outlet:
        return None
    if user.role != "admin" and user.outlet_id != outlet.id:
        return None
    return outlet
