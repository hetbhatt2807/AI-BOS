"""Role-scoped pharmacy replenishment requests and delivery tracking."""

import os
import uuid
from datetime import date, datetime, timezone

from flask import Blueprint, jsonify, request

from backend.database import SessionLocal
from backend.services.inventory_service.models.batch import Batch
from backend.services.inventory_service.models.medicine import Medicine
from backend.services.inventory_service.models.outlet import Outlet
from backend.services.inventory_service.models.supply_order import SupplyOrder, SupplyOrderEvent
from backend.services.notification_service.sms import send_admin_sms
from backend.services.auth_service.models.user import User
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.business_context import load_business_context
from backend.shared.utils.logger import logger
from backend.shared.utils.role_middleware import role_required


orders_bp = Blueprint("supply_orders", __name__)
ORDER_ROLES = ["admin", "warehouse", "pharmacist"]
WAREHOUSE_TRANSITIONS = {
    "requested": {"dispatched", "rejected"},
    "sent": {"dispatched", "rejected"},
    "processing": {"dispatched", "rejected"},
    "dispatched": {"arrived"},
}
STATUS_LABELS = {
    "requested": "requested by pharmacist",
    "sent": "sent by Admin",
    "processing": "legacy processing status",
    "dispatched": "dispatched",
    "arrived": "arrived and awaiting Admin confirmation",
    "delivered": "delivery confirmed by Admin",
    "rejected": "rejected by Warehouse",
    "cancelled": "cancelled by Admin",
}


def _sms_configured():
    return bool(
        os.environ.get("AI_BOS_ADMIN_PHONE", "").strip()
        and os.environ.get("AI_BOS_SMS_WEBHOOK_URL", "").strip()
    )


def _parse_datetime(value):
    if not isinstance(value, str) or not value.strip():
        return None, "estimated_delivery_at must be an ISO 8601 datetime"
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None, "estimated_delivery_at must be an ISO 8601 datetime"
    if parsed.tzinfo is None:
        return None, "estimated_delivery_at must include a timezone"
    return parsed.astimezone(timezone.utc).replace(tzinfo=None), None


def _valid_message(value):
    if value is None:
        return None, None
    if not isinstance(value, str) or len(value) > 500:
        return None, "message must be a string up to 500 characters"
    return value.strip() or None, None


def _order_items(data):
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


def _serialize_datetime(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def _order_json(db, order):
    medicine = db.query(Medicine).filter(
        Medicine.id == order.medicine_id,
        Medicine.business_id == order.business_id,
    ).first()
    outlet = db.query(Outlet).filter(
        Outlet.id == order.outlet_id,
        Outlet.business_id == order.business_id,
    ).first()
    source_outlet = db.query(Outlet).filter(
        Outlet.id == order.source_outlet_id,
        Outlet.business_id == order.business_id,
    ).first() if order.source_outlet_id else None
    creator = db.query(User).filter(User.id == order.created_by).first()
    events = db.query(SupplyOrderEvent, User.username).join(
        User, User.id == SupplyOrderEvent.actor_id
    ).filter(
        SupplyOrderEvent.order_id == order.id
    ).order_by(SupplyOrderEvent.created_at, SupplyOrderEvent.id).all()
    return {
        "id": order.id,
        "order_type": order.order_type,
        "status": order.status,
        "status_label": STATUS_LABELS.get(order.status, order.status),
        "group_id": order.group_id,
        "medicine_id": order.medicine_id,
        "medicine_name": medicine.name if medicine else "Unknown medicine",
        "outlet_id": order.outlet_id,
        "outlet_name": outlet.name if outlet else "Unknown outlet",
        "outlet_location": outlet.location if outlet else None,
        "source_outlet_id": order.source_outlet_id,
        "source_outlet_name": source_outlet.name if source_outlet else None,
        "quantity": order.quantity,
        "created_by": creator.username if creator else "Unknown",
        "message": order.message,
        "estimated_delivery_at": _serialize_datetime(order.estimated_delivery_at),
        "batch_number": order.batch_number,
        "expiry_date": order.expiry_date.isoformat() if order.expiry_date else None,
        "created_at": _serialize_datetime(order.created_at),
        "updated_at": _serialize_datetime(order.updated_at),
        "delivered_at": _serialize_datetime(order.delivered_at),
        "tracking": [{
            "status": event.status,
            "status_label": STATUS_LABELS.get(event.status, event.status),
            "message": event.message,
            "actor": username,
            "created_at": _serialize_datetime(event.created_at),
        } for event, username in events],
    }


def _record_event(db, order, user, message=None):
    db.add(SupplyOrderEvent(
        order_id=order.id,
        actor_id=user.id,
        status=order.status,
        message=message,
    ))


def _notify_admin(order, db, event_message):
    medicine = db.query(Medicine.name).filter(
        Medicine.id == order.medicine_id,
        Medicine.business_id == order.business_id,
    ).scalar() or "Medicine"
    outlet = db.query(Outlet.name).filter(
        Outlet.id == order.outlet_id,
        Outlet.business_id == order.business_id,
    ).scalar() or "Outlet"
    message = (
        f"AI-BOS order #{order.id}: {medicine}, {order.quantity} units for {outlet}; "
        f"{event_message}. Status: {STATUS_LABELS.get(order.status, order.status)}."
    )
    return send_admin_sms(message)


@orders_bp.route("", methods=["GET"])
@token_required
@role_required(ORDER_ROLES)
def list_orders():
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        query = db.query(SupplyOrder).filter(SupplyOrder.business_id == user.business_id)
        if user.role == "pharmacist":
            query = query.filter(SupplyOrder.outlet_id == user.outlet_id)
        elif user.role == "warehouse":
            query = query.filter(
                (SupplyOrder.source_outlet_id == user.outlet_id)
                | (
                    (SupplyOrder.source_outlet_id.is_(None))
                    & (SupplyOrder.order_type == "pharmacist_request")
                )
            )
        orders = query.order_by(SupplyOrder.updated_at.desc(), SupplyOrder.id.desc()).all()
        return jsonify({
            "orders": [_order_json(db, order) for order in orders],
            "sms_configured": _sms_configured(),
        })
    finally:
        db.close()


@orders_bp.route("", methods=["POST"])
@token_required
@role_required(["admin"])
def create_admin_order():
    return _create_order("admin_order", "sent")


@orders_bp.route("/request", methods=["POST"])
@token_required
@role_required(["pharmacist"])
def request_order():
    return _create_order("pharmacist_request", "requested")


def _create_order(order_type, initial_status):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    items, item_error = _order_items(data)
    if item_error:
        return jsonify({"error": item_error}), 400
    message, message_error = _valid_message(data.get("message"))
    if message_error:
        return jsonify({"error": message_error}), 400

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        outlet_id = user.outlet_id if user.role == "pharmacist" else data.get("outlet_id")
        if type(outlet_id) is not int:
            return jsonify({"error": "A destination outlet is required"}), 400
        outlet = db.query(Outlet).filter(
            Outlet.id == outlet_id,
            Outlet.business_id == user.business_id,
        ).first()
        if not outlet:
            return jsonify({"error": "Outlet not found"}), 404

        source_outlet_id = data.get("source_outlet_id")
        if user.role == "admin" or source_outlet_id is not None:
            if type(source_outlet_id) is not int:
                return jsonify({"error": "A source warehouse is required"}), 400
            source_outlet = db.query(Outlet).filter(
                Outlet.id == source_outlet_id,
                Outlet.business_id == user.business_id,
            ).first()
            if not source_outlet or (source_outlet.type or "").lower() != "warehouse":
                return jsonify({"error": "Source warehouse not found"}), 404

        group_id = uuid.uuid4().hex
        orders = []
        for item in items:
            medicine = db.query(Medicine).filter(
                Medicine.id == item["medicine_id"],
                Medicine.business_id == user.business_id,
            ).first()
            if not medicine:
                db.rollback()
                return jsonify({"error": "Medicine not found"}), 404
            order = SupplyOrder(
                business_id=user.business_id,
                medicine_id=medicine.id,
                outlet_id=outlet.id,
                source_outlet_id=source_outlet_id,
                created_by=user.id,
                order_type=order_type,
                quantity=item["quantity"],
                status=initial_status,
                message=message,
                group_id=group_id,
            )
            db.add(order)
            orders.append(order)

        db.flush()
        for order in orders:
            _record_event(db, order, user, message)
        db.commit()
        for order in orders:
            db.refresh(order)

        notification_results = [
            _notify_admin(order, db, STATUS_LABELS[initial_status])
            for order in orders
        ]
        notification_sent = all(notification_results)
        if _sms_configured() and not notification_sent:
            logger.warning("Admin SMS notification failed for supply order group=%s", group_id)
        return jsonify({
            "order": _order_json(db, orders[0]),
            "orders": [_order_json(db, order) for order in orders],
            "group_id": group_id,
            "notification_sent": notification_sent,
            "sms_configured": _sms_configured(),
        }), 201
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@orders_bp.route("/<int:order_id>/status", methods=["PATCH"])
@token_required
@role_required(["warehouse"])
def update_order_status(order_id):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    next_status = data.get("status")
    message, message_error = _valid_message(data.get("message"))
    if message_error:
        return jsonify({"error": message_error}), 400

    estimated_delivery_at = None
    if "estimated_delivery_at" in data and data["estimated_delivery_at"] is not None:
        estimated_delivery_at, eta_error = _parse_datetime(data["estimated_delivery_at"])
        if eta_error:
            return jsonify({"error": eta_error}), 400

    batch_number = data.get("batch_number")
    expiry_date = None
    if next_status == "arrived":
        if not isinstance(batch_number, str) or not batch_number.strip() or len(batch_number) > 100:
            return jsonify({"error": "A batch_number is required when the order arrives"}), 400
        try:
            expiry_date = date.fromisoformat(data.get("expiry_date", ""))
        except (TypeError, ValueError):
            return jsonify({"error": "expiry_date must use YYYY-MM-DD format"}), 400
        if expiry_date < date.today():
            return jsonify({"error": "expiry_date must not be in the past"}), 400

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        order = db.query(SupplyOrder).filter(
            SupplyOrder.id == order_id,
            SupplyOrder.business_id == user.business_id,
        ).with_for_update().first()
        if not order:
            return jsonify({"error": "Order not found"}), 404
        is_direct_request = (
            order.order_type == "pharmacist_request"
            and order.source_outlet_id is None
        )
        if order.source_outlet_id != user.outlet_id and not is_direct_request:
            return jsonify({"error": "Order is assigned to a different source warehouse"}), 404
        if next_status not in WAREHOUSE_TRANSITIONS.get(order.status, set()):
            return jsonify({"error": f"Cannot move order from {order.status} to {next_status}"}), 409

        order.status = next_status
        if estimated_delivery_at is not None:
            order.estimated_delivery_at = estimated_delivery_at
        if next_status == "arrived":
            order.batch_number = batch_number.strip()
            order.expiry_date = expiry_date
        order.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        _record_event(db, order, user, message)
        db.commit()
        db.refresh(order)

        notification_sent = _notify_admin(order, db, message or STATUS_LABELS[next_status])
        if _sms_configured() and not notification_sent:
            logger.warning("Admin SMS notification failed for supply order id=%s", order.id)
        return jsonify({
            "order": _order_json(db, order),
            "notification_sent": notification_sent,
            "sms_configured": _sms_configured(),
        })
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@orders_bp.route("/<int:order_id>/confirm-delivery", methods=["POST"])
@token_required
@role_required(["admin"])
def confirm_delivery(order_id):
    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        order = db.query(SupplyOrder).filter(
            SupplyOrder.id == order_id,
            SupplyOrder.business_id == user.business_id,
        ).with_for_update().first()
        if not order:
            return jsonify({"error": "Order not found"}), 404
        if order.status != "arrived":
            return jsonify({"error": "Warehouse must mark the order arrived before delivery can be confirmed"}), 409
        if not order.batch_number or not order.expiry_date:
            return jsonify({"error": "The received batch number and expiry date are required"}), 409

        batch = Batch(
            medicine_id=order.medicine_id,
            batch_number=order.batch_number,
            expiry_date=order.expiry_date,
            quantity=order.quantity,
            outlet_id=order.outlet_id,
        )
        db.add(batch)
        order.status = "delivered"
        order.delivered_at = datetime.now(timezone.utc).replace(tzinfo=None)
        order.updated_at = order.delivered_at
        _record_event(db, order, user, "Admin confirmed delivery; outlet stock is now available.")
        db.commit()
        db.refresh(order)

        notification_sent = _notify_admin(order, db, "delivery confirmed; outlet stock updated")
        if _sms_configured() and not notification_sent:
            logger.warning("Admin SMS notification failed for supply order id=%s", order.id)
        return jsonify({
            "order": _order_json(db, order),
            "notification_sent": notification_sent,
            "sms_configured": _sms_configured(),
        })
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@orders_bp.route("/<int:order_id>/cancel", methods=["POST"])
@token_required
@role_required(["admin"])
def cancel_order(order_id):
    data = request.get_json(silent=True) or {}
    message, message_error = _valid_message(data.get("message"))
    if message_error:
        return jsonify({"error": message_error}), 400

    db = SessionLocal()
    try:
        user, error = load_business_context(db)
        if error:
            return error
        order = db.query(SupplyOrder).filter(
            SupplyOrder.id == order_id,
            SupplyOrder.business_id == user.business_id,
        ).with_for_update().first()
        if not order:
            return jsonify({"error": "Order not found"}), 404
        if order.status in {"delivered", "cancelled"}:
            return jsonify({"error": f"Cannot cancel an order with status {order.status}"}), 409
        order.status = "cancelled"
        order.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        _record_event(db, order, user, message or "Cancelled by Admin.")
        db.commit()
        db.refresh(order)

        notification_sent = _notify_admin(order, db, message or STATUS_LABELS["cancelled"])
        if _sms_configured() and not notification_sent:
            logger.warning("Admin SMS notification failed for supply order id=%s", order.id)
        return jsonify({
            "order": _order_json(db, order),
            "notification_sent": notification_sent,
            "sms_configured": _sms_configured(),
        })
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
