from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError

from backend.database import SessionLocal
from backend.core.models.product import Product
from backend.services.inventory_service.models.inventory import Inventory, StockMovement
from backend.services.inventory_service.models.outlet import Outlet
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.business_context import authorized_outlet, load_business_context
from backend.shared.utils.role_middleware import role_required
from backend.services.notification_service.sms import notify_if_stock_is_low

inventory_bp = Blueprint("inventory", __name__)
MOVEMENT_TYPES = {"PURCHASE", "SALE", "SALE_RETURN", "PURCHASE_RETURN", "ADJUSTMENT_IN", "ADJUSTMENT_OUT", "TRANSFER_IN", "TRANSFER_OUT", "OPENING_STOCK"}


def _record(business_id, outlet_id, product_id, movement_type, quantity, previous, new, user_id, notes=None, reference_id=None):
    return StockMovement(
        business_id=business_id, outlet_id=outlet_id, product_id=product_id,
        movement_type=movement_type, quantity=quantity, previous_quantity=previous,
        new_quantity=new, created_by=user_id, notes=notes, reference_id=reference_id,
    )


def _item_json(item):
    return {"id": item.id, "business_id": item.business_id, "outlet_id": item.outlet_id,
            "product_id": item.product_id, "quantity": item.quantity,
            "reserved_quantity": item.reserved_quantity, "available_quantity": item.quantity-item.reserved_quantity,
            "reorder_level": item.reorder_level}


@inventory_bp.route("/initialize", methods=["POST"])
@token_required
@role_required(["admin", "warehouse", "pharmacist"])
def initialize_inventory():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        outlet = authorized_outlet(db, user, data.get("outlet_id"))
        product = db.query(Product).filter(Product.id == data.get("product_id"), Product.business_id == user.business_id).first()
        if not outlet or not product: return jsonify({"error": "Product or authorized outlet not found"}), 404
        qty, reorder = data.get("quantity", 0), data.get("reorder_level", 0)
        if type(qty) is not int or qty < 0 or type(reorder) is not int or reorder < 0:
            return jsonify({"error": "quantity and reorder_level must be non-negative integers"}), 400
        item = Inventory(business_id=user.business_id, outlet_id=outlet.id, product_id=product.id,
                         quantity=qty, reorder_level=reorder, reserved_quantity=0)
        db.add(item); db.flush()
        if qty:
            db.add(_record(user.business_id, outlet.id, product.id, "OPENING_STOCK", qty, 0, qty, user.id, data.get("notes")))
        db.commit()
        return jsonify({"inventory": _item_json(item)}), 201
    except IntegrityError:
        db.rollback(); return jsonify({"error": "Inventory is already initialized for this product and outlet"}), 409
    finally: db.close()


@inventory_bp.route("/all", methods=["GET"])
@token_required
def inventory_all():
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        query = db.query(Inventory).join(Product, Product.id == Inventory.product_id).join(
            Outlet, Outlet.id == Inventory.outlet_id
        ).filter(
            Inventory.business_id == user.business_id,
            Product.business_id == user.business_id,
            Outlet.business_id == user.business_id,
        )
        if user.role != "admin": query = query.filter(Inventory.outlet_id == user.outlet_id)
        return jsonify([_item_json(x) for x in query.order_by(Inventory.id).all()])
    finally: db.close()


@inventory_bp.route("/product/<int:product_id>", methods=["GET"])
@token_required
def inventory_product(product_id):
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        query = db.query(Inventory).join(Product, Product.id == Inventory.product_id).join(
            Outlet, Outlet.id == Inventory.outlet_id
        ).filter(
            Inventory.business_id == user.business_id,
            Inventory.product_id == product_id,
            Product.business_id == user.business_id,
            Outlet.business_id == user.business_id,
        )
        if user.role != "admin": query = query.filter(Inventory.outlet_id == user.outlet_id)
        return jsonify([_item_json(x) for x in query.all()])
    finally: db.close()


@inventory_bp.route("/outlet/<int:outlet_id>", methods=["GET"])
@token_required
def inventory_outlet(outlet_id):
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        outlet = authorized_outlet(db, user, outlet_id)
        if not outlet: return jsonify({"error": "Outlet not found"}), 404
        rows = db.query(Inventory).join(Product, Product.id == Inventory.product_id).filter(
            Inventory.business_id == user.business_id,
            Inventory.outlet_id == outlet_id,
            Product.business_id == user.business_id,
        ).all()
        return jsonify([_item_json(x) for x in rows])
    finally: db.close()


@inventory_bp.route("/adjust/<int:product_id>", methods=["PUT"])
@token_required
@role_required(["admin", "warehouse", "pharmacist"])
def adjust_inventory(product_id):
    data = request.get_json(silent=True) or {}
    qty, movement_type = data.get("quantity"), data.get("movement_type")
    if type(qty) is not int or qty <= 0 or movement_type not in {"ADJUSTMENT_IN", "ADJUSTMENT_OUT"}:
        return jsonify({"error": "quantity must be a positive integer and movement_type must be ADJUSTMENT_IN or ADJUSTMENT_OUT"}), 400
    outlet_id = data.get("outlet_id")
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        outlet = authorized_outlet(db, user, outlet_id)
        if not outlet: return jsonify({"error": "Outlet not found"}), 404
        item = db.query(Inventory).join(Product, Product.id == Inventory.product_id).filter(
            Inventory.business_id == user.business_id,
            Inventory.outlet_id == outlet_id,
            Inventory.product_id == product_id,
            Product.business_id == user.business_id,
        ).with_for_update().first()
        if not item: return jsonify({"error": "Inventory not found"}), 404
        previous = item.quantity
        new = previous + qty if movement_type == "ADJUSTMENT_IN" else previous - qty
        if new < item.reserved_quantity: return jsonify({"error": "Adjustment would make available stock negative"}), 409
        item.quantity = new
        db.add(_record(user.business_id, outlet_id, product_id, movement_type, qty, previous, new, user.id, data.get("notes")))
        db.commit()
        if movement_type == "ADJUSTMENT_OUT":
            product = db.query(Product).filter(Product.id == product_id, Product.business_id == user.business_id).first()
            configured_levels = [
                level for level in (
                    product.reorder_level if product else None,
                    product.minimum_stock if product else None,
                    item.reorder_level,
                ) if type(level) is int and level > 0
            ]
            if configured_levels:
                notify_if_stock_is_low(
                    medicine_name=product.name if product else f"Medicine {product_id}",
                    outlet_name=outlet.name,
                    current_stock=new,
                    reorder_level=max(configured_levels),
                )
        return jsonify({"inventory": _item_json(item)})
    except Exception:
        db.rollback(); raise
    finally: db.close()


@inventory_bp.route("/movements", methods=["GET"])
@token_required
def movements():
    return _get_movements(None)


@inventory_bp.route("/movements/<int:product_id>", methods=["GET"])
@token_required
def product_movements(product_id):
    return _get_movements(product_id)


def _get_movements(product_id):
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        query = db.query(StockMovement).join(Product, Product.id == StockMovement.product_id).join(
            Outlet, Outlet.id == StockMovement.outlet_id
        ).filter(
            StockMovement.business_id == user.business_id,
            Product.business_id == user.business_id,
            Outlet.business_id == user.business_id,
        )
        if product_id is not None: query = query.filter(StockMovement.product_id == product_id)
        if user.role != "admin": query = query.filter(StockMovement.outlet_id == user.outlet_id)
        return jsonify([{"id": m.id, "outlet_id": m.outlet_id, "product_id": m.product_id, "movement_type": m.movement_type,
                        "quantity": m.quantity, "previous_quantity": m.previous_quantity, "new_quantity": m.new_quantity,
                        "reference_id": m.reference_id, "notes": m.notes, "created_by": m.created_by,
                        "created_at": m.created_at.isoformat() if m.created_at else None}
                       for m in query.order_by(StockMovement.created_at.desc()).all()])
    finally: db.close()


@inventory_bp.route("/transfer", methods=["POST"])
@token_required
@role_required(["admin", "warehouse"])
def transfer():
    data = request.get_json(silent=True) or {}
    product_id, source_id, target_id, qty = data.get("product_id"), data.get("source_outlet_id"), data.get("target_outlet_id"), data.get("quantity")
    if type(qty) is not int or qty <= 0 or source_id == target_id: return jsonify({"error": "Valid distinct outlets and positive quantity are required"}), 400
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        source, target = authorized_outlet(db, user, source_id), authorized_outlet(db, user, target_id)
        if not source or not target: return jsonify({"error": "Outlet not found"}), 404
        rows = db.query(Inventory).join(Product, Product.id == Inventory.product_id).filter(
            Inventory.business_id == user.business_id,
            Product.business_id == user.business_id,
            Inventory.product_id == product_id,
            Inventory.outlet_id.in_([source_id, target_id]),
        ).with_for_update().all()
        by_outlet = {r.outlet_id: r for r in rows}
        if source_id not in by_outlet or target_id not in by_outlet: return jsonify({"error": "Initialize stock at both outlets before transfer"}), 409
        src, dst = by_outlet[source_id], by_outlet[target_id]
        if src.quantity - qty < src.reserved_quantity: return jsonify({"error": "Insufficient available stock"}), 409
        src_before, dst_before = src.quantity, dst.quantity
        src.quantity -= qty; dst.quantity += qty
        ref = data.get("reference_id")
        db.add(_record(user.business_id, source_id, product_id, "TRANSFER_OUT", qty, src_before, src.quantity, user.id, data.get("notes"), ref))
        db.add(_record(user.business_id, target_id, product_id, "TRANSFER_IN", qty, dst_before, dst.quantity, user.id, data.get("notes"), ref))
        db.commit()
        return jsonify({"source": _item_json(src), "target": _item_json(dst)})
    except Exception:
        db.rollback(); raise
    finally: db.close()


@inventory_bp.route("/summary", methods=["GET"])
@token_required
def summary():
    return _stock_filter(low_only=False)


@inventory_bp.route("/low-stock", methods=["GET"])
@token_required
def low_stock():
    return _stock_filter(low_only=True)


def _stock_filter(low_only):
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error: return error
        query = db.query(Inventory, Product.name).join(Product, Product.id == Inventory.product_id).join(
            Outlet, Outlet.id == Inventory.outlet_id
        ).filter(
            Inventory.business_id == user.business_id,
            Product.business_id == user.business_id,
            Outlet.business_id == user.business_id,
        )
        if user.role != "admin": query = query.filter(Inventory.outlet_id == user.outlet_id)
        result = []
        for item, name in query.all():
            if low_only and item.quantity - item.reserved_quantity > item.reorder_level: continue
            result.append({**_item_json(item), "product_name": name})
        return jsonify(result)
    finally: db.close()
