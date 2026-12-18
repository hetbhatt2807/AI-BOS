from flask import Blueprint, jsonify, request
from sqlalchemy import func

from backend.database import SessionLocal
from backend.services.inventory_service.models.medicine import Medicine
from backend.services.inventory_service.models.outlet import Outlet
from backend.services.sales_service.models.sale import Sale
from backend.shared.utils.auth_middleware import token_required
from backend.shared.utils.business_context import authorized_outlet, load_business_context
from backend.shared.utils.role_middleware import role_required

report_bp = Blueprint("report", __name__)
REPORT_ROLES = ["admin", "pharmacist"]


def _context_and_outlet(db):
    user, error = load_business_context(db)
    if error:
        return None, None, error
    raw = request.args.get("outlet_id")
    if raw and not raw.isdigit():
        return None, None, (jsonify({"error": "outlet_id must be an integer"}), 400)
    outlet_id = int(raw) if raw else None
    if outlet_id is not None and not authorized_outlet(db, user, outlet_id):
        return None, None, (jsonify({"error": "Outlet not found"}), 404)
    if outlet_id is None and user.role != "admin":
        outlet_id = user.outlet_id
    return user, outlet_id, None


def _sales_query(db, user, outlet_id):
    query = db.query(Sale).join(
        Medicine, Medicine.id == Sale.medicine_id
    ).join(Outlet, Outlet.id == Sale.outlet_id).filter(
        Medicine.business_id == user.business_id,
        Outlet.business_id == user.business_id,
    )
    if user.role != "admin" or outlet_id is not None:
        query = query.filter(Outlet.id == outlet_id)
    return query


def _transaction_count(query):
    legacy_count = query.filter(Sale.transaction_id.is_(None)).count()
    transaction_count = query.filter(Sale.transaction_id.is_not(None)).with_entities(
        func.count(func.distinct(Sale.transaction_id))
    ).scalar() or 0
    return legacy_count + transaction_count


@report_bp.route("/revenue", methods=["GET"])
@token_required
@role_required(REPORT_ROLES)
def total_revenue():
    db = SessionLocal()
    try:
        user, outlet_id, error = _context_and_outlet(db)
        if error:
            return error
        query = db.query(func.sum(Sale.total_price)).select_from(Sale).join(
            Medicine, Medicine.id == Sale.medicine_id
        ).join(Outlet, Outlet.id == Sale.outlet_id).filter(
            Medicine.business_id == user.business_id, Outlet.business_id == user.business_id
        )
        if user.role != "admin" or outlet_id is not None:
            query = query.filter(Outlet.id == outlet_id)
        return jsonify({"total_revenue": query.scalar() or 0})
    finally:
        db.close()


@report_bp.route("/top-medicines", methods=["GET"])
@token_required
@role_required(REPORT_ROLES)
def top_medicines():
    db = SessionLocal()
    try:
        user, outlet_id, error = _context_and_outlet(db)
        if error:
            return error
        query = db.query(Sale.medicine_id, func.sum(Sale.quantity).label("total_sold")).join(
            Medicine, Medicine.id == Sale.medicine_id
        ).join(Outlet, Outlet.id == Sale.outlet_id).filter(
            Medicine.business_id == user.business_id, Outlet.business_id == user.business_id
        )
        if user.role != "admin" or outlet_id is not None:
            query = query.filter(Outlet.id == outlet_id)
        rows = query.group_by(Sale.medicine_id).order_by(func.sum(Sale.quantity).desc()).limit(5).all()
        return jsonify([{"medicine_name": name, "quantity_sold": quantity} for medicine_id, quantity in rows
                        for name in [db.query(Medicine.name).filter(
                            Medicine.id == medicine_id, Medicine.business_id == user.business_id
                        ).scalar()]])
    finally:
        db.close()


@report_bp.route("/sales-count", methods=["GET"])
@token_required
@role_required(REPORT_ROLES)
def sales_count():
    db = SessionLocal()
    try:
        user, outlet_id, error = _context_and_outlet(db)
        if error:
            return error
        return jsonify({"total_sales": _transaction_count(
            _sales_query(db, user, outlet_id)
        )})
    finally:
        db.close()


@report_bp.route("/profit", methods=["GET"])
@token_required
@role_required(REPORT_ROLES)
def total_profit():
    db = SessionLocal()
    try:
        user, outlet_id, error = _context_and_outlet(db)
        if error:
            return error
        sales = _sales_query(db, user, outlet_id).all()
        total = sum(sale.total_price - sale.quantity * (medicine.cost_price or 0)
                    for sale, medicine in ((row, db.query(Medicine).filter(
                        Medicine.id == row.medicine_id, Medicine.business_id == user.business_id
                    ).first()) for row in sales)
                    if medicine)
        return jsonify({"total_profit": total})
    finally:
        db.close()


@report_bp.route("/outlet-performance", methods=["GET"])
@token_required
@role_required(REPORT_ROLES)
def outlet_performance():
    db = SessionLocal()
    try:
        user, outlet_id, error = _context_and_outlet(db)
        if error:
            return error
        outlets_query = db.query(Outlet).filter(Outlet.business_id == user.business_id)
        if user.role != "admin" or outlet_id is not None:
            outlets_query = outlets_query.filter(Outlet.id == outlet_id)
        outlets = outlets_query.all()
        data = []
        for outlet in outlets:
            sales = _sales_query(db, user, outlet.id).all()
            total_revenue = sum(sale.total_price for sale in sales)
            total_cost = 0
            med_sales = {}
            for sale in sales:
                medicine = db.query(Medicine).filter(
                    Medicine.id == sale.medicine_id, Medicine.business_id == user.business_id
                ).first()
                if medicine:
                    total_cost += sale.quantity * (medicine.cost_price or 0)
                    med_sales[medicine.name] = med_sales.get(medicine.name, 0) + sale.quantity
            top_medicine = max(med_sales, key=med_sales.get) if med_sales else "N/A"
            profit = total_revenue - total_cost
            data.append({
                "outlet_id": outlet.id, "outlet_name": outlet.name,
                "location": outlet.location or "N/A", "type": outlet.type or "Retail",
                "total_revenue": round(total_revenue, 2), "total_cost": round(total_cost, 2),
                "total_profit": round(profit, 2),
                "profit_margin": round((profit / total_revenue) * 100, 1) if total_revenue else 0,
                "total_sales": _transaction_count(
                    _sales_query(db, user, outlet.id)
                ), "top_medicine": top_medicine,
                "top_medicine_qty": med_sales.get(top_medicine, 0),
            })
        return jsonify(sorted(data, key=lambda item: item["total_revenue"], reverse=True))
    finally:
        db.close()


@report_bp.route("/fast-moving", methods=["GET"])
@token_required
@role_required(REPORT_ROLES)
def fast_moving_items():
    db = SessionLocal()
    try:
        user, outlet_id, error = _context_and_outlet(db)
        if error:
            return error
        query = db.query(Sale.medicine_id, func.sum(Sale.quantity).label("total_sold")).join(
            Medicine, Medicine.id == Sale.medicine_id
        ).join(Outlet, Outlet.id == Sale.outlet_id).filter(
            Medicine.business_id == user.business_id, Outlet.business_id == user.business_id
        )
        if user.role != "admin" or outlet_id is not None:
            query = query.filter(Outlet.id == outlet_id)
        rows = query.group_by(Sale.medicine_id).order_by(func.sum(Sale.quantity).desc()).limit(5).all()
        return jsonify([{
            "medicine_id": medicine_id,
            "medicine_name": db.query(Medicine.name).filter(
                Medicine.id == medicine_id, Medicine.business_id == user.business_id
            ).scalar() or "Unknown",
            "total_sold": total_sold,
        } for medicine_id, total_sold in rows])
    finally:
        db.close()
