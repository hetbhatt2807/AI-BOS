from flask import Blueprint, request, jsonify
from sqlalchemy.exc import IntegrityError
from backend.database import SessionLocal
from backend.services.auth_service.models.user import User
from backend.core.models.business_profile import BusinessProfile
import bcrypt
import jwt
from datetime import datetime, timedelta, timezone
from backend.shared.utils.logger import logger
from backend.shared.utils.auth_middleware import configured_jwt_secret

from backend.services.inventory_service.models.outlet import Outlet

auth = Blueprint("auth", __name__)
REGISTRATION_ROLES = {
    "admin": "Admin",
    "pharmacist": "Pharmacist",
    "warehouse": "Warehouse Manager",
}


def _registration_business(db):
    return db.query(BusinessProfile).filter(
        BusinessProfile.industry == "pharmacy"
    ).order_by(BusinessProfile.id).first()


@auth.route("/registration-options", methods=["GET"])
def registration_options():
    db = SessionLocal()
    try:
        business = _registration_business(db)
        if business is None:
            return jsonify({"error": "Medical store branches are not configured"}), 503
        outlets = db.query(Outlet).filter(
            Outlet.business_id == business.id
        ).order_by(Outlet.id).all()
        return jsonify({
            "roles": [{"value": value, "label": label} for value, label in REGISTRATION_ROLES.items()],
            "outlets": [{
                "id": outlet.id,
                "name": outlet.name,
                "location": outlet.location,
                "label": f"{outlet.name} ({outlet.location})" if outlet.location else outlet.name,
            } for outlet in outlets if (outlet.type or "").lower() != "warehouse"],
            "warehouses": [{
                "id": outlet.id,
                "name": outlet.name,
                "location": outlet.location,
                "label": f"{outlet.name} ({outlet.location})" if outlet.location else outlet.name,
            } for outlet in outlets if (outlet.type or "").lower() == "warehouse"],
        })
    finally:
        db.close()

# REGISTER
@auth.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    username = data.get("username")
    password = data.get("password")
    role = data.get("role")
    outlet_id = data.get("outlet_id")
    if not isinstance(username, str) or not username.strip():
        return jsonify({"error": "username is required"}), 400
    if not isinstance(password, str) or len(password) < 8:
        return jsonify({"error": "password must contain at least 8 characters"}), 400
    if role not in REGISTRATION_ROLES:
        return jsonify({"error": "Select a supported pharmacy staff role"}), 400
    if type(outlet_id) is not int:
        return jsonify({"error": "outlet_id is required"}), 400

    db = SessionLocal()
    try:
        existing_user = db.query(User).filter(User.username == username.strip()).first()
        if existing_user:
            return jsonify({"error": "User already exists"}), 409

        profile = _registration_business(db)
        if profile is None:
            return jsonify({"error": "Medical store branches are not configured"}), 503
        outlet = db.query(Outlet).filter(
            Outlet.id == outlet_id,
            Outlet.business_id == profile.id,
        ).first()
        if outlet is None:
            return jsonify({"error": "Select a valid MedixCare branch"}), 404
        if role == "warehouse" and (outlet.type or "").lower() != "warehouse":
            return jsonify({"error": "Warehouse Manager accounts must select a source warehouse"}), 400

        hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())
        new_user = User(
            username=username.strip(),
            password=hashed_pw.decode('utf-8'),
            role=role,
            outlet_id=outlet.id,
            business_id=profile.id,
        )
        db.add(new_user)
        db.commit()
        logger.info("New pharmacy user registered: business_id=%s outlet_id=%s role=%s", profile.id, outlet.id, role)

        return jsonify({
            "message": "Pharmacy account registered successfully",
            "user": {"id": new_user.id, "username": new_user.username, "role": new_user.role},
            "outlet": {"id": outlet.id, "name": outlet.name, "location": outlet.location},
        }), 201
    except IntegrityError:
        db.rollback()
        return jsonify({"error": "Username is already registered"}), 409
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

# LOGIN
@auth.route("/login", methods=["POST"])
def login():
    data = request.json or {}

    username = data.get("username")
    password = data.get("password")
    selected_outlet_raw = data.get("outlet_id")

    secret = configured_jwt_secret()
    if secret is None:
        return jsonify({"error": "Authentication service is unavailable"}), 503

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()

        if not user:
            return jsonify({"error": "User not found, please register"}), 404

        if not bcrypt.checkpw(password.encode('utf-8'), user.password.encode('utf-8')):
            return jsonify({"error": "Invalid password"}), 401

        if user.role == "finance":
            user.role = "pharmacist"
            db.commit()

        # Determine effective active outlet
        active_outlet_id = None
        if user.role == "admin":
            if selected_outlet_raw and str(selected_outlet_raw).isdigit():
                active_outlet_id = int(selected_outlet_raw)
            else:
                active_outlet_id = user.outlet_id
        else:
            active_outlet_id = user.outlet_id

        outlet_name = "All Outlets"
        if active_outlet_id:
            outlet = db.query(Outlet).filter(
                Outlet.id == active_outlet_id,
                Outlet.business_id == user.business_id,
            ).first()
            if not outlet:
                return jsonify({"error": "Outlet not found"}), 404
            outlet_name = outlet.name

        token = jwt.encode({
            "user_id": user.id,
            "role": user.role,
            "outlet_id": active_outlet_id,
            "exp": datetime.now(timezone.utc) + timedelta(hours=2)
        }, secret, algorithm="HS256")

        logger.info(f"User logged in: {username} (Outlet: {outlet_name})")

        return jsonify({
            "message": "Login successful",
            "token": token,
            "user": {
                "id": user.id,
                "username": user.username,
                "role": user.role,
                "outlet_id": active_outlet_id,
                "outlet_name": outlet_name
            }
        })
    finally:
        db.close()

