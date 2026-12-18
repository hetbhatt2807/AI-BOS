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


@sales_bp.route("/sell", methods=["POST"])
@token_required
@role_required(["admin", "pharmacist"])
def sell_medicine():
    if not request.is_json:
        return jsonify({"error": "Request must be JSON"}), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    medicine_id = data.get("medicine_id")
    quantity_needed = data.get("quantity")
    outlet_id = data.get("outlet_id")
    if type(quantity_needed) is not int:
        return jsonify({"error": "Quantity must be an integer"}), 400
    if type(medicine_id) is not int or type(outlet_id) is not int:
        return jsonify({"error": "Medicine and outlet are required"}), 400
    if quantity_needed <= 0:
        return jsonify({"error": "Quantity must be greater than 0"}), 400

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        medicine = db.query(Medicine).filter(
            Medicine.id == medicine_id,
            Medicine.business_id == user.business_id,
        ).first()
        outlet = authorized_outlet(db, user, outlet_id)
        if not medicine or not outlet:
            return jsonify({"error": "Medicine or outlet not found"}), 404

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

        # Ownership is verified through both parent records for every batch.
        batches = db.query(Batch).join(
            Medicine, Medicine.id == Batch.medicine_id
        ).join(Outlet, Outlet.id == Batch.outlet_id).filter(
            Batch.medicine_id == medicine.id,
            Batch.outlet_id == outlet.id,
            Medicine.business_id == user.business_id,
            Outlet.business_id == user.business_id,
        ).with_for_update().order_by(Batch.expiry_date, Batch.id).all()

        sellable_batches = [batch for batch in batches if batch.expiry_date >= datetime.now(timezone.utc).date()]
        configured_levels = [
            level for level in (
                medicine.reorder_level,
                medicine.minimum_stock,
                db.query(Inventory.reorder_level).filter_by(
                    business_id=user.business_id, outlet_id=outlet.id, product_id=medicine.id
                ).scalar(),
            )
            if type(level) is int and level > 0
        ]
        reorder_level = max(configured_levels) if configured_levels else None

        now = datetime.now(timezone.utc)
        total_price = 0
        remaining_qty = quantity_needed
        for batch in sellable_batches:
            if batch.expiry_date < now.date() or batch.quantity <= 0:
                continue
            taken = min(batch.quantity, remaining_qty)
            batch.quantity -= taken
            total_price += taken * medicine.price
            remaining_qty -= taken
            if remaining_qty == 0:
                break
        if remaining_qty > 0:
            db.rollback()
            return jsonify({"error": "Not enough stock"}), 400

        sale = Sale(
            medicine_id=medicine.id,
            quantity=quantity_needed,
            total_price=total_price,
            outlet_id=outlet.id,
            timestamp=now,
            customer_id=customer.id if customer else None,
        )
        db.add(sale)
        db.flush()
        invoice_number = f"INV-{uuid.uuid4().hex[:8]}"
        invoice = Invoice(invoice_number=invoice_number, sale_id=sale.id)
        db.add(invoice)
        # Commit stock, sale, and invoice together so a failed invoice write
        # cannot leave consumed stock or a sale without its invoice.
        db.commit()

        if reorder_level is not None:
            notify_if_stock_is_low(
                medicine_name=medicine.name,
                outlet_name=outlet.name,
                current_stock=sum(max(0, batch.quantity) for batch in sellable_batches),
                reorder_level=reorder_level,
            )

        user_id = user.id
        business = db.query(BusinessProfile).filter(
            BusinessProfile.id == user.business_id
        ).first()
        log_action(user_id=user_id, action="SALE", entity="Medicine", entity_id=medicine.id,
                   description=f"Sold {quantity_needed} units from outlet {outlet.id}")
        logger.info("User %s made sale - Medicine ID: %s, Quantity: %s, Outlet: %s",
                    user_id, medicine.id, quantity_needed, outlet.id)
        profit = total_price - (quantity_needed * medicine.cost_price)
        log_action(user_id=user_id, action="INVOICE_CREATED", entity="Invoice", entity_id=invoice.id,
                   description=f"Invoice {invoice_number} created")

        return jsonify({
            "message": "Sale completed",
            "invoice": {
                "invoice_id": invoice_number,
                "shop_name": business.business_name if business else "AI-BOS Pharmacy",
                "medicine_id": medicine.id,
                "medicine_name": medicine.name,
                "outlet_id": outlet.id,
                "outlet_name": outlet.name,
                "outlet_location": outlet.location,
                "quantity": quantity_needed,
                "price_per_unit": medicine.price,
                "total_price": total_price,
                "profit": profit,
                "remaining_stock": sum(max(0, batch.quantity) for batch in sellable_batches),
                "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
            },
        })
    except Exception:
        logger.exception("Error during sale - Medicine ID: %s, Outlet: %s", medicine_id, outlet_id)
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
                "timestamp": sale.timestamp.strftime("%Y-%m-%d %H:%M:%S") if sale.timestamp else "",
            })
        return jsonify(result)
    finally:
        db.close()
