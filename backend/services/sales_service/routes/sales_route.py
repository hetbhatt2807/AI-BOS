from datetime import datetime, timezone
import uuid

from flask import Blueprint, jsonify, request

from backend.database import SessionLocal
from backend.core.models.business_profile import BusinessProfile
from backend.services.inventory_service.models.batch import Batch
from backend.services.inventory_service.models.inventory import Inventory
from backend.services.inventory_service.models.medicine import Medicine
from backend.services.inventory_service.models.outlet import Outlet
from backend.services.sales_service.models.customer import Customer
from backend.services.sales_service.models.invoice import Invoice
from backend.services.sales_service.models.customer import Customer
from backend.services.sales_service.models.sale import Sale
from backend.shared.utils.audit import log_action
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.business_context import authorized_outlet, load_business_context
from backend.shared.utils.logger import logger
from backend.shared.utils.role_middleware import role_required
from backend.services.notification_service.sms import notify_if_stock_is_low

sales_bp = Blueprint("sales", __name__)


def _sale_items(data):
    raw_items = data.get("items")
    if raw_items is not None:
        if not isinstance(raw_items, list) or not raw_items:
            return None, "items must be a non-empty array"
        items = []
        for item in raw_items:
            if not isinstance(item, dict):
                return None, "Each item must be an object"
            medicine_id = item.get("medicine_id")
            quantity = item.get("quantity")
            if type(medicine_id) is not int or type(quantity) is not int or quantity <= 0:
                return None, "Each item requires an integer medicine_id and positive integer quantity"
            items.append({"medicine_id": medicine_id, "quantity": quantity})
    else:
        medicine_id = data.get("medicine_id")
        quantity = data.get("quantity")
        if type(medicine_id) is not int or type(quantity) is not int or quantity <= 0:
            return None, "medicine_id and a positive integer quantity are required"
        items = [{"medicine_id": medicine_id, "quantity": quantity}]

    merged = {}
    for item in items:
        merged[item["medicine_id"]] = merged.get(item["medicine_id"], 0) + item["quantity"]
    return [
        {"medicine_id": medicine_id, "quantity": quantity}
        for medicine_id, quantity in merged.items()
    ], None


@sales_bp.route("/sell", methods=["POST"])
@token_required
@role_required(["admin", "pharmacist"])
def sell_medicine():
    if not request.is_json:
        return jsonify({"error": "Request must be JSON"}), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    outlet_id = data.get("outlet_id")
    items, item_error = _sale_items(data)
    if item_error:
        return jsonify({"error": item_error}), 400
    if type(outlet_id) is not int:
        return jsonify({"error": "outlet_id is required"}), 400

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        outlet = authorized_outlet(db, user, outlet_id)
        if not outlet:
            return jsonify({"error": "Outlet not found"}), 404

        customer_id = data.get("customer_id")
        customer = None
        if customer_id is not None:
            if type(customer_id) is not int:
                return jsonify({"error": "customer_id must be an integer"}), 400
            customer = db.query(Customer).filter(
                Customer.id == customer_id,
                Customer.business_id == user.business_id,
            ).first()
            if not customer:
                return jsonify({"error": "Customer not found"}), 404

        now = datetime.now(timezone.utc)
        transaction_id = uuid.uuid4().hex
        sale_rows = []
        invoice_items = []
        notifications = []
        total_price = 0
        total_profit = 0

        for item in items:
            medicine = db.query(Medicine).filter(
                Medicine.id == item["medicine_id"],
                Medicine.business_id == user.business_id,
            ).first()
            if not medicine:
                db.rollback()
                return jsonify({"error": "Medicine not found"}), 404

            batches = db.query(Batch).join(
                Medicine, Medicine.id == Batch.medicine_id
            ).join(Outlet, Outlet.id == Batch.outlet_id).filter(
                Batch.medicine_id == medicine.id,
                Batch.outlet_id == outlet.id,
                Medicine.business_id == user.business_id,
                Outlet.business_id == user.business_id,
            ).with_for_update().order_by(Batch.expiry_date, Batch.id).all()
            sellable_batches = [
                batch for batch in batches if batch.expiry_date >= now.date()
            ]
            remaining_qty = item["quantity"]
            item_total = 0
            for batch in sellable_batches:
                if batch.quantity <= 0:
                    continue
                taken = min(batch.quantity, remaining_qty)
                batch.quantity -= taken
                item_total += taken * medicine.price
                remaining_qty -= taken
                if remaining_qty == 0:
                    break
            if remaining_qty > 0:
                db.rollback()
                return jsonify({
                    "error": f"Not enough stock for {medicine.name}",
                    "medicine_id": medicine.id,
                }), 400

            sale = Sale(
                medicine_id=medicine.id,
                quantity=item["quantity"],
                total_price=item_total,
                outlet_id=outlet.id,
                timestamp=now,
                customer_id=customer.id if customer else None,
                transaction_id=transaction_id,
            )
            db.add(sale)
            sale_rows.append(sale)
            total_price += item_total
            total_profit += item_total - item["quantity"] * medicine.cost_price
            invoice_items.append({
                "medicine_id": medicine.id,
                "medicine_name": medicine.name,
                "quantity": item["quantity"],
                "price_per_unit": medicine.price,
                "total_price": item_total,
                "remaining_stock": sum(max(0, batch.quantity) for batch in sellable_batches),
            })

            configured_levels = [
                level for level in (
                    medicine.reorder_level,
                    medicine.minimum_stock,
                    db.query(Inventory.reorder_level).filter_by(
                        business_id=user.business_id,
                        outlet_id=outlet.id,
                        product_id=medicine.id,
                    ).scalar(),
                )
                if type(level) is int and level > 0
            ]
            reorder_level = max(configured_levels) if configured_levels else None
            notifications.append((
                medicine.name,
                sum(max(0, batch.quantity) for batch in sellable_batches),
                reorder_level,
            ))

        db.flush()
        invoice_number = f"INV-{uuid.uuid4().hex[:8]}"
        invoice = Invoice(invoice_number=invoice_number, sale_id=sale_rows[0].id)
        db.add(invoice)
        # Commit stock, sale, and invoice together so a failed invoice write
        # cannot leave consumed stock or a sale without its invoice.
        db.commit()

        for medicine_name, remaining_stock, reorder_level in notifications:
            if reorder_level is None:
                continue
            notify_if_stock_is_low(
                medicine_name=medicine_name,
                outlet_name=outlet.name,
                current_stock=remaining_stock,
                reorder_level=reorder_level,
            )

        user_id = user.id
        business = db.query(BusinessProfile).filter(
            BusinessProfile.id == user.business_id
        ).first()
        for item, sale in zip(items, sale_rows):
            log_action(
                user_id=user_id,
                action="SALE",
                entity="Medicine",
                entity_id=item["medicine_id"],
                description=f"Sold {item['quantity']} units from outlet {outlet.id}",
            )
            logger.info(
                "User %s made sale - Medicine ID: %s, Quantity: %s, Outlet: %s",
                user_id, item["medicine_id"], item["quantity"], outlet.id,
            )
        log_action(user_id=user_id, action="INVOICE_CREATED", entity="Invoice", entity_id=invoice.id,
                   description=f"Invoice {invoice_number} created")

        first = invoice_items[0]
        return jsonify({
            "message": "Sale completed",
            "invoice": {
                "invoice_id": invoice_number,
                "shop_name": business.business_name if business else "AI-BOS Pharmacy",
                "transaction_id": transaction_id,
                "medicine_id": first["medicine_id"],
                "medicine_name": first["medicine_name"],
                "outlet_id": outlet.id,
                "outlet_name": outlet.name,
                "outlet_location": outlet.location,
                "quantity": first["quantity"],
                "price_per_unit": first["price_per_unit"],
                "total_price": total_price,
                "profit": total_profit,
                "remaining_stock": first["remaining_stock"],
                "items": invoice_items,
                "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
            },
        })
    except Exception:
        logger.exception("Error during sale - Outlet: %s", outlet_id)
        db.rollback()
        return jsonify({"error": "An error occurred during the sale process"}), 500
    finally:
        db.close()


@sales_bp.route("/all", methods=["GET"])
@token_required
@role_required(["admin", "pharmacist"])
def get_all_sales():
    raw_outlet = request.args.get("outlet_id")
    if raw_outlet and not raw_outlet.isdigit():
        return jsonify({"error": "outlet_id must be an integer"}), 400
    outlet_id = int(raw_outlet) if raw_outlet else None

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        query = db.query(Sale, Medicine, Outlet).join(
            Medicine, Medicine.id == Sale.medicine_id
        ).join(Outlet, Outlet.id == Sale.outlet_id).filter(
            Medicine.business_id == user.business_id,
            Outlet.business_id == user.business_id,
        )
        if user.role != "admin":
            query = query.filter(Outlet.id == user.outlet_id)
        if outlet_id is not None:
            query = query.filter(Outlet.id == outlet_id)

        result = []
        for sale, medicine, outlet in query.order_by(Sale.timestamp.desc()).all():
            customer = db.query(Customer).filter(
                Customer.id == sale.customer_id,
                Customer.business_id == user.business_id,
            ).first() if sale.customer_id else None
            invoice = db.query(Invoice).filter(Invoice.sale_id == sale.id).first()
            result.append({
                "id": sale.id,
                "medicine_id": sale.medicine_id,
                "medicine_name": medicine.name,
                "quantity": sale.quantity,
                "total_price": sale.total_price,
                "outlet_id": sale.outlet_id,
                "outlet_name": outlet.name,
                "customer_name": customer.name if customer else "Walk-in",
                "invoice_number": invoice.invoice_number if invoice else f"INV-{sale.id}",
                "transaction_id": sale.transaction_id,
                "timestamp": sale.timestamp.strftime("%Y-%m-%d %H:%M:%S") if sale.timestamp else "",
            })
        return jsonify(result)
    finally:
        db.close()
