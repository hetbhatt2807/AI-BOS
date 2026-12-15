from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError

from backend.core.models.product import Product
from backend.database import SessionLocal
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.business_context import load_business_context

product_bp = Blueprint("products", __name__)


def _product_json(product):
    return {
        "id": product.id,
        "name": product.name,
        "product_name": product.name,
        "description": product.description,
        "sku": product.sku,
        "product_code": product.sku,
        "category": product.category,
        "price": product.price,
        "selling_price": product.price,
        "cost_price": product.cost_price,
        "unit": product.unit,
        "status": product.status,
        "industry_classification": product.industry_classification,
        "created_at": product.created_at.isoformat() if product.created_at else None,
        "updated_at": product.updated_at.isoformat() if product.updated_at else None,
    }


def _validated_data(data):
    if not isinstance(data, dict):
        return None, "Request body must be a JSON object"
    name = data.get("name", data.get("product_name"))
    price = data.get("selling_price", data.get("price"))
    cost_price = data.get("cost_price")
    if not isinstance(name, str) or not name.strip():
        return None, "Product name is required"
    try:
        price = float(price)
        cost_price = float(cost_price)
    except (TypeError, ValueError):
        return None, "Selling price and cost price must be numbers"
    if price < 0 or cost_price < 0:
        return None, "Prices cannot be negative"
    sku = data.get("sku", data.get("product_code"))
    if sku is not None and (not isinstance(sku, str) or not sku.strip()):
        return None, "SKU must be a non-empty string when provided"
    return {
        "name": name.strip(),
        "description": data.get("description"),
        "price": price,
        "cost_price": cost_price,
        "category": data.get("category"),
        "sku": sku.strip() if sku else None,
        "unit": (data.get("unit") or "unit").strip() if isinstance(data.get("unit", "unit"), str) else None,
        "status": (data.get("status") or "active").strip().lower() if isinstance(data.get("status", "active"), str) else None,
        "industry_classification": data.get("industry_classification"),
    }, None


@product_bp.route("/add", methods=["POST"])
@token_required
def add_product():
    data, error = _validated_data(request.get_json(silent=True))
    if error:
        return jsonify({"error": error}), 400
    if not data["unit"] or not data["status"] or data["status"] not in {"active", "inactive", "discontinued"}:
        return jsonify({"error": "Unit is required and status must be active, inactive, or discontinued"}), 400

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        if data["sku"] and db.query(Product).filter(Product.business_id == user.business_id, Product.sku == data["sku"]).first():
            return jsonify({"error": "A product with this SKU already exists"}), 409
        product = Product(**data, business_id=user.business_id)
        db.add(product)
        db.commit()
        db.refresh(product)
        return jsonify({"message": "Product added", "product": _product_json(product)}), 201
    except IntegrityError:
        db.rollback()
        return jsonify({"error": "A product with this SKU already exists"}), 409
    finally:
        db.close()


@product_bp.route("/all", methods=["GET"])
@token_required
def get_products():
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        return jsonify([_product_json(product) for product in db.query(Product).filter(Product.business_id == user.business_id).order_by(Product.id).all()])
    finally:
        db.close()


@product_bp.route("/<int:product_id>", methods=["GET"])
@token_required
def get_product(product_id):
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        product = db.query(Product).filter(Product.id == product_id, Product.business_id == user.business_id).first()
        if not product:
            return jsonify({"error": "Product not found"}), 404
        return jsonify(_product_json(product))
    finally:
        db.close()
