from flask import Blueprint, jsonify

from backend.industries import industry_registry

industry_bp = Blueprint("industry", __name__)


@industry_bp.route("/", methods=["GET"])
def list_industries():
    return jsonify([module.serialize_config() for module in industry_registry.all()])


@industry_bp.route("/<string:industry_key>", methods=["GET"])
def get_industry(industry_key):
    module = industry_registry.get(industry_key)
    if module is None:
        return jsonify({"error": "Industry not found"}), 404
    return jsonify(module.serialize_config())
