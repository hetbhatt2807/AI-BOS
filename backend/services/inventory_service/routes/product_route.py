from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError

from backend.core.models.product import Product
from backend.database import SessionLocal
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.business_context import load_business_context
from backend.core.models.business_profile import BusinessProfile
from backend.industries import industry_registry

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
        "barcode": product.barcode,
        "brand_name": product.brand_name,
        "generic_name": product.generic_name,
        "manufacturer": product.manufacturer,
        "active_ingredient": product.active_ingredient,
        "strength": product.strength,
        "dosage_form": product.dosage_form,
        "prescription_required": bool(product.prescription_required),
        "storage_requirements": product.storage_requirements,
        "schedule_classification": product.schedule_classification,
        "hsn_code": product.hsn_code,
        "mrp": product.mrp,
        "pack_size": product.pack_size,
        "strip_size": product.strip_size,
        "minimum_stock": product.minimum_stock,
        "maximum_stock": product.maximum_stock,
        "reorder_level": product.reorder_level,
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
    integer_fields = ("pack_size", "strip_size", "minimum_stock", "maximum_stock", "reorder_level")
    for field in integer_fields:
        value = data.get(field)
        if value is not None and (type(value) is not int or value < 0):
            return None, f"{field} must be a non-negative integer"
    mrp = data.get("mrp")
    if mrp is not None:
        try:
            mrp = float(mrp)
        except (TypeError, ValueError):
            return None, "mrp must be a non-negative number"
        if mrp < 0:
            return None, "mrp must be a non-negative number"

    prescription_required = data.get("prescription_required", False)
    if type(prescription_required) is not bool:
        return None, "prescription_required must be a boolean"

    text_fields = (
        "description", "category", "unit", "status", "industry_classification", "barcode",
        "brand_name", "generic_name", "manufacturer", "active_ingredient", "strength",
        "dosage_form", "storage_requirements", "schedule_classification", "hsn_code",
    )
    fields = {field: data.get(field) for field in text_fields}
    if any(value is not None and not isinstance(value, str) for value in fields.values()):
        return None, "Product descriptive fields must be strings"
    fields = {key: value.strip() if isinstance(value, str) else value for key, value in fields.items()}

    return {
        "name": name.strip(),
        "price": price,
        "cost_price": cost_price,
        "sku": sku.strip() if sku else None,
        **fields,
        "status": (fields["status"] or "active").lower() if fields["status"] is not None else "active",
        "unit": fields["unit"] or "unit",
        "prescription_required": prescription_required,
        "mrp": mrp,
        **{field: data.get(field) for field in integer_fields},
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
        profile = db.query(BusinessProfile).filter(BusinessProfile.id == user.business_id).first()
        industry = industry_registry.get(profile.industry) if profile else None
        if industry is None:
            return jsonify({"error": "Business industry is not registered"}), 409
        valid, validation_error = industry.validate_product(data)
        if not valid:
            return jsonify({"error": validation_error}), 400
        if data["sku"] and db.query(Product).filter(Product.business_id == user.business_id, Product.sku == data["sku"]).first():
            return jsonify({"error": "A product with this SKU already exists"}), 409
        if data["barcode"] and db.query(Product).filter(Product.business_id == user.business_id, Product.barcode == data["barcode"]).first():
            return jsonify({"error": "A product with this barcode already exists"}), 409
        product = Product(**data, business_id=user.business_id)
        db.add(product)
        db.commit()
        db.refresh(product)
        return jsonify({"message": "Product added", "product": _product_json(product)}), 201
    except IntegrityError:
        db.rollback()
        return jsonify({"error": "A product with this SKU or barcode already exists"}), 409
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
