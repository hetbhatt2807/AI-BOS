from flask import Blueprint, jsonify, request

from backend.database import SessionLocal
from backend.core.models.business_profile import BusinessProfile
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.role_middleware import role_required
from backend.shared.utils.business_context import load_business_context
from backend.industries import industry_registry

business_bp = Blueprint("business", __name__)


def serialize_profile(profile):
    return {
        "id": profile.id,
        "business_name": profile.business_name,
        "industry": profile.industry,
        "business_description": profile.business_description,
    }


@business_bp.route("/profile", methods=["GET"])
@token_required
def get_business_profile():
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        profile = db.query(BusinessProfile).filter(BusinessProfile.id == user.business_id).first()
        if profile is None:
            return jsonify({"configured": False, "profile": None}), 200
        return jsonify({"configured": True, "profile": serialize_profile(profile)}), 200
    finally:
        db.close()


@business_bp.route("/profile", methods=["PUT"])
@token_required
@role_required(["admin"])
def save_business_profile():
    data = request.get_json(silent=True) or {}
    business_name = str(data.get("business_name", "")).strip()
    industry = str(data.get("industry", "")).strip().lower()
    description = str(data.get("business_description", "")).strip() or None

    if not business_name:
        return jsonify({"error": "business_name is required"}), 400
    if not industry:
        return jsonify({"error": "industry is required"}), 400
    if industry_registry.get(industry) is None:
        return jsonify({"error": "Unsupported industry. See GET /industries for registered modules."}), 400
    if len(business_name) > 150:
        return jsonify({"error": "business_name must be 150 characters or fewer"}), 400
    if len(industry) > 80:
        return jsonify({"error": "industry must be 80 characters or fewer"}), 400

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        profile = db.query(BusinessProfile).filter(BusinessProfile.id == user.business_id).first()
        if profile is None:
            return jsonify({"error": "Business profile not found"}), 404
        profile.business_name = business_name
        profile.industry = industry
        profile.business_description = description

        db.commit()
        db.refresh(profile)
        return jsonify({
            "message": "Business profile saved",
            "profile": serialize_profile(profile),
        }), 200
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
