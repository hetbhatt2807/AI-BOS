import datetime
import os
import bcrypt
import jwt
import pytest
from sqlalchemy.orm import Session
from sqlalchemy import event

from backend.core.models.business_profile import BusinessProfile
from backend.core.models.product import Product
from backend.services.auth_service.models.user import User
from backend.services.inventory_service.models.outlet import Outlet
from backend.services.inventory_service.models.inventory import Inventory, StockMovement
from backend.services.sales_service.models.sale import Sale


@pytest.fixture
def tenants(db):
    businesses, outlets, products, users = [], [], [], []
    for label in ("A", "B"):
        business = BusinessProfile(business_name=f"Business {label}", industry="pharmacy")
        db.add(business); db.flush()
        outlet = Outlet(name=f"Outlet {label}", business_id=business.id)
        product = Product(name=f"Product {label}", price=12, cost_price=5, sku=f"SKU-{label}", business_id=business.id)
        db.add_all([outlet, product]); db.flush()
        user = User(username=f"user{label}", password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(), role="admin", outlet_id=outlet.id, business_id=business.id)
        db.add(user); db.flush()
        businesses.append(business); outlets.append(outlet); products.append(product); users.append(user)
    db.commit()
    return {"businesses": businesses, "outlets": outlets, "products": products, "users": users}


def login(client, username, password="pass"):
    return client.post("/auth/login", json={"username": username, "password": password})


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_pharmacy_registration_assigns_supported_role_and_selected_branch(api, db):
    business = BusinessProfile(business_name="MedixCare Medical Store", industry="pharmacy")
    db.add(business)
    db.flush()
    main = Outlet(name="MedixCare Main branch", location="Ambawadi", business_id=business.id)
    bopal = Outlet(name="MedixCare Bopal Branch", location="Bopal", business_id=business.id)
    med_supply = Outlet(name="MedSupply Central", location="Central", type="warehouse", business_id=business.id)
    pharma_hub = Outlet(name="PharmaHub", location="Main", type="warehouse", business_id=business.id)
    db.add_all([main, bopal, med_supply, pharma_hub])
    db.commit()

    options = api.get("/auth/registration-options")
    assert options.status_code == 200
    assert [branch["label"] for branch in options.json["outlets"]] == [
        "MedixCare Main branch (Ambawadi)",
        "MedixCare Bopal Branch (Bopal)",
    ]
    assert [warehouse["label"] for warehouse in options.json["warehouses"]] == [
        "MedSupply Central (Central)",
        "PharmaHub (Main)",
    ]
    assert {item["value"] for item in options.json["roles"]} == {"admin", "pharmacist", "warehouse"}

    response = api.post("/auth/register", json={
        "username": "new_staff",
        "password": "secure-pass-123",
        "role": "pharmacist",
        "outlet_id": bopal.id,
    })
    assert response.status_code == 201
    assert response.json["user"]["role"] == "pharmacist"
    assert response.json["outlet"]["name"] == "MedixCare Bopal Branch"

    token_response = login(api, "new_staff", "secure-pass-123")
    assert token_response.status_code == 200
    headers = auth(token_response.json["token"])
    assert api.get("/business/profile", headers=headers).json["profile"]["business_name"] == "MedixCare Medical Store"
    assert [row["name"] for row in api.get("/outlet/all", headers=headers).json] == ["MedixCare Bopal Branch"]
    medicine = api.post("/medicine/add", headers=headers, json={
        "name": "Pharmacist managed medicine",
        "price": 20,
        "cost_price": 10,
        "category": "Tablet",
    })
    assert medicine.status_code == 201
    medicine_id = medicine.json["id"]
    assert api.post("/batch/add", headers=headers, json={
        "medicine_id": medicine_id,
        "batch_number": "PHARM-1",
        "expiry_date": "2099-12-31",
        "quantity": 10,
        "outlet_id": bopal.id,
    }).status_code == 200
    assert api.put(
        f"/medicine/{medicine_id}/reorder-level",
        headers=headers,
        json={"reorder_level": 5},
    ).status_code == 200
    assert api.get("/report/revenue", headers=headers).status_code == 200
    assert api.get(f"/ai/predict/{medicine_id}", headers=headers).status_code == 200
    assert api.post("/auth/register", json={
        "username": "new_staff", "password": "secure-pass-123", "role": "pharmacist", "outlet_id": main.id,
    }).status_code == 409
    assert api.post("/auth/register", json={
        "username": "invalid_role", "password": "secure-pass-123", "role": "supplier", "outlet_id": main.id,
    }).status_code == 400
    assert api.post("/auth/register", json={
        "username": "invalid_branch", "password": "secure-pass-123", "role": "pharmacist", "outlet_id": 999,
    }).status_code == 404
    assert api.post("/auth/register", json={
        "username": "removed_finance_role",
        "password": "secure-pass-123",
        "role": "finance",
        "outlet_id": main.id,
    }).status_code == 400
    assert api.post("/auth/register", json={
        "username": "MedSupply_Central",
        "password": "secure-pass-123",
        "role": "warehouse",
        "outlet_id": med_supply.id,
    }).status_code == 201
    assert api.post("/auth/register", json={
        "username": "PharmaHub",
        "password": "secure-pass-123",
        "role": "warehouse",
        "outlet_id": pharma_hub.id,
    }).status_code == 201
    assert api.post("/auth/register", json={
        "username": "retail_warehouse",
        "password": "secure-pass-123",
        "role": "warehouse",
        "outlet_id": main.id,
    }).status_code == 400


def test_app_routes_authentication_and_business_identity(api, tenants):
    assert api.get("/").status_code == 200
    rules = {(rule.rule, method) for rule in api.application.url_map.iter_rules() for method in rule.methods}
    assert ("/inventory/initialize", "POST") in rules
    assert ("/inventory/summary", "GET") in rules
    assert ("/products/add", "POST") in rules
    assert ("/medicine/add", "POST") in rules

    missing = api.get("/inventory/all")
    assert missing.status_code == 401 and missing.json["error"] == "Token is missing"
    assert api.get("/inventory/all", headers=auth("bad")).status_code == 401
    secret = os.environ["AI_BOS_JWT_SECRET"]
    assert api.get("/protected", headers=auth(jwt.encode({"user_id": 1, "exp": datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(seconds=1)}, secret, algorithm="HS256"))).status_code == 401

    assert login(api, "missing").status_code == 404
    assert login(api, "userA", "wrong").status_code == 401
    response = login(api, "userA")
    assert response.status_code == 200 and response.json["token"]
    token = response.json["token"]
    protected = api.get("/protected", headers=auth(token))
    assert protected.status_code == 200
    assert [x["id"] for x in api.get("/products/all", headers=auth(token)).json] == [tenants["products"][0].id]
    # A forged business_id claim cannot switch the business; context is loaded
    # from the persistent authenticated user row.
    forged = jwt.encode({"user_id": tenants["users"][0].id, "business_id": tenants["businesses"][1].id, "role": "admin", "exp": datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(minutes=5)}, secret, algorithm="HS256")
    assert [x["id"] for x in api.get("/products/all", headers=auth(forged)).json] == [tenants["products"][0].id]


def test_inventory_routes_listing_summary_low_stock_movements_and_adjustments(api, tenants):
    a = tenants["users"][0]
    token = login(api, a.username).json["token"]
    headers = auth(token)
    p, outlet = tenants["products"][0], tenants["outlets"][0]
    init = api.post("/inventory/initialize", headers=headers, json={"outlet_id": outlet.id, "product_id": p.id, "quantity": 10, "reorder_level": 8})
    assert init.status_code == 201 and init.json["inventory"]["available_quantity"] == 10
    assert api.post("/inventory/initialize", headers=headers, json={"outlet_id": outlet.id, "product_id": p.id, "quantity": 1}).status_code == 409
    assert api.get("/inventory/all", headers=headers).json[0]["quantity"] == 10
    assert api.get(f"/inventory/product/{p.id}", headers=headers).status_code == 200
    assert api.get(f"/inventory/outlet/{outlet.id}", headers=headers).status_code == 200
    assert api.get("/inventory/summary", headers=headers).json[0]["product_name"] == p.name
    assert api.get("/inventory/low-stock", headers=headers).json == []
    assert api.get("/inventory/movements", headers=headers).json[0]["movement_type"] == "OPENING_STOCK"
    assert len(api.get(f"/inventory/movements/{p.id}", headers=headers).json) == 1
    assert api.put(f"/inventory/adjust/{p.id}", headers=headers, json={"outlet_id": outlet.id, "quantity": 2, "movement_type": "ADJUSTMENT_OUT"}).status_code == 200
    assert api.put(f"/inventory/adjust/{p.id}", headers=headers, json={"outlet_id": outlet.id, "quantity": 99, "movement_type": "ADJUSTMENT_OUT"}).status_code == 409
    assert api.put(f"/inventory/adjust/{p.id}", headers=headers, json={"outlet_id": outlet.id, "quantity": 0, "movement_type": "ADJUSTMENT_OUT"}).status_code == 400
    assert api.get("/inventory/low-stock", headers=headers).json[0]["quantity"] == 8


def test_inventory_transfer_and_tenant_isolation(api, tenants, db):
    user_a, user_b = tenants["users"]
    token_a, token_b = login(api, user_a.username).json["token"], login(api, user_b.username).json["token"]
    a_outlet, b_outlet = tenants["outlets"]
    a_product, b_product = tenants["products"]
    profile_a = api.get("/business/profile", headers=auth(token_a))
    assert profile_a.status_code == 200 and profile_a.json["profile"]["business_name"] == "Business A"
    updated = api.put("/business/profile", headers=auth(token_a), json={
        "business_name": "Business A Updated", "industry": "pharmacy",
    })
    assert updated.status_code == 200
    assert api.get("/business/profile", headers=auth(token_b)).json["profile"]["business_name"] == "Business B"
    for outlet, product, token in ((a_outlet, a_product, token_a), (b_outlet, b_product, token_b)):
        assert api.post("/inventory/initialize", headers=auth(token), json={"outlet_id": outlet.id, "product_id": product.id, "quantity": 6}).status_code == 201
    inconsistent = Inventory(business_id=tenants["businesses"][0].id, outlet_id=a_outlet.id,
                             product_id=b_product.id, quantity=4)
    db.add(inconsistent); db.commit()
    assert [x["id"] for x in api.get("/products/all", headers=auth(token_a)).json] == [a_product.id]
    assert api.get(f"/products/{b_product.id}", headers=auth(token_a)).status_code == 404
    assert api.get(f"/inventory/product/{b_product.id}", headers=auth(token_a)).json == []
    assert all(row["product_id"] != b_product.id for row in api.get("/inventory/all", headers=auth(token_a)).json)
    assert all(row["product_id"] != b_product.id for row in api.get("/inventory/summary", headers=auth(token_a)).json)
    assert api.put(f"/inventory/adjust/{b_product.id}", headers=auth(token_a), json={"outlet_id": a_outlet.id, "quantity": 1, "movement_type": "ADJUSTMENT_IN"}).status_code == 404
    db.expire_all()
    assert db.query(Inventory).filter_by(id=inconsistent.id).one().quantity == 4
    assert api.get(f"/inventory/outlet/{b_outlet.id}", headers=auth(token_a)).status_code == 404
    assert api.post("/inventory/transfer", headers=auth(token_a), json={"product_id": a_product.id, "source_outlet_id": a_outlet.id, "target_outlet_id": b_outlet.id, "quantity": 1}).status_code == 404
    assert api.get("/inventory/all", headers=auth(token_a)).json[0]["quantity"] == 6
    assert api.post("/inventory/transfer", headers=auth(token_a), json={"product_id": a_product.id, "source_outlet_id": a_outlet.id, "target_outlet_id": a_outlet.id, "quantity": 1}).status_code == 400
    second = Outlet(name="A second", business_id=tenants["businesses"][0].id)
    db.add(second); db.flush()
    db.add(Inventory(business_id=tenants["businesses"][0].id, outlet_id=second.id, product_id=a_product.id, quantity=1))
    db.commit()
    transferred = api.post("/inventory/transfer", headers=auth(token_a), json={"product_id": a_product.id, "source_outlet_id": a_outlet.id, "target_outlet_id": second.id, "quantity": 2})
    assert transferred.status_code == 200
    assert transferred.json["source"]["quantity"] == 4 and transferred.json["target"]["quantity"] == 3
    assert len(api.get(f"/inventory/movements/{a_product.id}", headers=auth(token_a)).json) == 3
    insufficient = api.post("/inventory/transfer", headers=auth(token_a), json={"product_id": a_product.id, "source_outlet_id": a_outlet.id, "target_outlet_id": second.id, "quantity": 50})
    assert insufficient.status_code == 409
    db.expire_all()
    assert db.query(Inventory).filter_by(outlet_id=a_outlet.id, product_id=a_product.id).one().quantity == 4


def test_failed_movement_creation_rolls_back_initial_stock(api, tenants, engine, db):
    from backend.services.inventory_service.models.inventory import StockMovement
    token = login(api, tenants["users"][0].username).json["token"]
    outlet, product = tenants["outlets"][0], tenants["products"][0]

    def fail_movement(session, _flush_context, _instances):
        if any(isinstance(item, StockMovement) for item in session.new):
            raise RuntimeError("simulated movement write failure")

    event.listen(Session, "before_flush", fail_movement)
    try:
        response = api.post("/inventory/initialize", headers=auth(token), json={"outlet_id": outlet.id, "product_id": product.id, "quantity": 7})
        assert response.status_code == 500
    finally:
        event.remove(Session, "before_flush", fail_movement)
    db.expire_all()
    assert db.query(Inventory).filter_by(business_id=tenants["businesses"][0].id).count() == 0
    assert db.query(StockMovement).filter_by(business_id=tenants["businesses"][0].id).count() == 0


def test_products_outlets_and_validation(api, tenants):
    token = login(api, tenants["users"][0].username).json["token"]
    headers = auth(token)
    created = api.post("/products/add", headers=headers, json={"name": "New", "price": 4, "cost_price": 2, "sku": "NEW-1"})
    assert created.status_code == 201
    product_id = created.json["product"]["id"]
    assert api.get(f"/products/{product_id}", headers=headers).json["sku"] == "NEW-1"
    assert api.post("/products/add", headers=headers, json={"name": "Duplicate", "price": 4, "cost_price": 2, "sku": "NEW-1"}).status_code == 409
    assert api.post("/products/add", headers=headers, json={"name": "Bad", "price": -1, "cost_price": 2}).status_code == 400
    assert api.post("/outlet/add", headers=headers, json={"name": "A2"}).status_code == 200


def test_business_scoped_skus_and_jwt_configuration(api, tenants, monkeypatch):
    token_a = login(api, tenants["users"][0].username).json["token"]
    token_b = login(api, tenants["users"][1].username).json["token"]
    payload = {"name": "Shared SKU", "price": 5, "cost_price": 2, "sku": "SAME-CODE"}
    assert api.post("/products/add", headers=auth(token_a), json=payload).status_code == 201
    assert api.post("/products/add", headers=auth(token_b), json=payload).status_code == 201
    assert api.post("/products/add", headers=auth(token_a), json=payload).status_code == 409

    monkeypatch.delenv("AI_BOS_JWT_SECRET")
    assert api.get("/protected").status_code == 503
    assert login(api, tenants["users"][0].username).status_code == 503
    monkeypatch.setenv("AI_BOS_JWT_SECRET", "short")
    assert api.get("/protected").status_code == 503
    assert login(api, tenants["users"][0].username).status_code == 503


def test_batch_and_sales_are_scoped_to_business_and_outlet(api, tenants):
    token_a = login(api, tenants["users"][0].username).json["token"]
    token_b = login(api, tenants["users"][1].username).json["token"]
    headers_a, headers_b = auth(token_a), auth(token_b)
    outlet_a, outlet_b = tenants["outlets"]

    medicine_a = api.post("/medicine/add", headers=headers_a, json={"name": "Med A", "price": 10, "cost_price": 4}).json["id"]
    medicine_b = api.post("/medicine/add", headers=headers_b, json={"name": "Med B", "price": 20, "cost_price": 8}).json["id"]
    customer_a = api.post("/customer/add", headers=headers_a, json={"name": "Customer A", "type": "retail"})
    customer_b = api.post("/customer/add", headers=headers_b, json={"name": "Customer B", "type": "retail"})
    assert customer_a.status_code == 200 and customer_b.status_code == 200
    assert [row["name"] for row in api.get("/customer/all", headers=headers_a).json] == ["Customer A"]
    assert api.post("/sales/sell", headers=headers_a, json={"medicine_id": medicine_a, "quantity": 1, "outlet_id": outlet_a.id, "customer_id": customer_b.json["id"]}).status_code == 404
    assert api.post("/batch/add", headers=headers_a, json={"medicine_id": medicine_a, "batch_number": "A-B", "expiry_date": "2099-01-01", "quantity": 4, "outlet_id": outlet_a.id}).status_code == 200
    batch_b = api.post("/batch/add", headers=headers_b, json={"medicine_id": medicine_b, "batch_number": "B-B", "expiry_date": "2099-01-01", "quantity": 5, "outlet_id": outlet_b.id})
    assert batch_b.status_code == 200
    assert [row["batch_number"] for row in api.get("/batch/all", headers=headers_a).json] == ["A-B"]
    assert [row["batch_number"] for row in api.get("/batch/all", headers=headers_b).json] == ["B-B"]

    # No batch detail/update/delete routes are registered; attempted resource
    # paths remain unavailable and do not reveal or change another tenant's row.
    batch_b_id = api.get("/batch/all", headers=headers_b).json[0]["id"]
    assert api.get(f"/batch/{batch_b_id}", headers=headers_a).status_code == 404
    assert api.patch(f"/batch/{batch_b_id}", headers=headers_a, json={"quantity": 0}).status_code in {404, 405}
    assert api.delete(f"/batch/{batch_b_id}", headers=headers_a).status_code in {404, 405}
    assert api.post("/batch/add", headers=headers_a, json={"medicine_id": medicine_b, "batch_number": "BAD", "expiry_date": "2099-01-01", "quantity": 1, "outlet_id": outlet_b.id}).status_code == 404

    assert api.post("/sales/sell", headers=headers_a, json={"medicine_id": medicine_a, "quantity": 1, "outlet_id": outlet_b.id}).status_code == 404
    assert api.post("/sales/sell", headers=headers_b, json={"medicine_id": medicine_b, "quantity": 2, "outlet_id": outlet_b.id}).status_code == 200
    sales_a = api.get("/sales/all", headers=headers_a)
    assert sales_a.status_code == 200 and sales_a.json == []
    sales_b = api.get("/sales/all", headers=headers_b)
    assert len(sales_b.json) == 1 and sales_b.json[0]["medicine_id"] == medicine_b
    assert api.get("/report/sales-count", headers=headers_a).json["total_sales"] == 0
    assert api.get("/report/revenue", headers=headers_a).json["total_revenue"] == 0
    assert api.get("/report/sales-count", headers=headers_b).json["total_sales"] == 1
    assert api.get("/report/revenue", headers=headers_b).json["total_revenue"] == 40
    assert api.get(f"/report/revenue?outlet_id={outlet_b.id}", headers=headers_a).status_code == 404
    # A cannot sell B's medicine/batch by supplying B's identifiers.
    assert api.post("/sales/sell", headers=headers_a, json={"medicine_id": medicine_b, "quantity": 1, "outlet_id": outlet_b.id}).status_code == 404


def test_warehouse_dashboard_recommendations_cover_business_outlets_without_reports(api, tenants, db):
    business_a, business_b = tenants["businesses"]
    outlet_a, outlet_b = tenants["outlets"]
    product_a, product_b = tenants["products"]
    second_outlet = Outlet(name="A second outlet", location="Central", business_id=business_a.id)
    central_warehouse = Outlet(name="A central warehouse", type="warehouse", business_id=business_a.id)
    db.add_all([second_outlet, central_warehouse])
    db.flush()
    warehouse_user = User(
        username="warehouse_manager",
        password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(),
        role="warehouse",
        outlet_id=outlet_a.id,
        business_id=business_a.id,
    )
    db.add(warehouse_user)
    db.add_all([
        Inventory(business_id=business_a.id, outlet_id=outlet_a.id, product_id=product_a.id, quantity=2, reorder_level=5),
        Inventory(business_id=business_a.id, outlet_id=second_outlet.id, product_id=product_a.id, quantity=1, reorder_level=4),
        Inventory(business_id=business_a.id, outlet_id=central_warehouse.id, product_id=product_a.id, quantity=0, reorder_level=20),
        Inventory(business_id=business_b.id, outlet_id=outlet_b.id, product_id=product_b.id, quantity=0, reorder_level=10),
    ])
    db.commit()

    token = login(api, warehouse_user.username).json["token"]
    headers = auth(token)
    recommendations = api.get("/ai/replenishment", headers=headers)
    assert recommendations.status_code == 200
    by_outlet = {item["outlet_id"]: item for item in recommendations.json}
    assert set(by_outlet) == {outlet_a.id, second_outlet.id}
    assert by_outlet[outlet_a.id]["suggested_reorder"] == 3
    assert by_outlet[second_outlet.id]["suggested_reorder"] == 3
    assert by_outlet[outlet_a.id]["target_stock"] == 5
    assert all(item["product_id"] == product_a.id for item in recommendations.json)

    for path in (
        "/report/revenue",
        "/report/profit",
        "/report/sales-count",
        "/report/outlet-performance",
        "/report/top-medicines",
        "/report/fast-moving",
    ):
        assert api.get(path, headers=headers).status_code == 403


def test_supply_order_lifecycle_and_role_access(api, tenants, db, monkeypatch):
    from backend.services.inventory_service.models.batch import Batch
    from backend.services.inventory_service.models.supply_order import SupplyOrder
    from backend.services.inventory_service.routes import supply_order_route

    business_a = tenants["businesses"][0]
    outlet_a = tenants["outlets"][0]
    product_a = tenants["products"][0]
    source_warehouse = Outlet(
        name="MedSupply Central",
        location="Central",
        type="warehouse",
        business_id=business_a.id,
    )
    pharma_hub = Outlet(
        name="PharmaHub",
        location="Main",
        type="warehouse",
        business_id=business_a.id,
    )
    db.add_all([source_warehouse, pharma_hub])
    db.flush()
    pharmacist = User(
        username="order_pharmacist",
        password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(),
        role="pharmacist",
        outlet_id=outlet_a.id,
        business_id=business_a.id,
    )
    warehouse = User(
        username="MedSupply_Central",
        password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(),
        role="warehouse",
        outlet_id=source_warehouse.id,
        business_id=business_a.id,
    )
    pharma_hub_manager = User(
        username="PharmaHub",
        password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(),
        role="warehouse",
        outlet_id=pharma_hub.id,
        business_id=business_a.id,
    )
    legacy_finance = User(
        username="order_finance",
        password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(),
        role="finance",
        outlet_id=outlet_a.id,
        business_id=business_a.id,
    )
    db.add_all([pharmacist, warehouse, pharma_hub_manager, legacy_finance])
    db.commit()

    sent_sms = []
    monkeypatch.setattr(
        supply_order_route,
        "send_admin_sms",
        lambda message: sent_sms.append(message) or True,
    )
    monkeypatch.setenv("AI_BOS_ADMIN_PHONE", "+10000000000")
    monkeypatch.setenv("AI_BOS_SMS_WEBHOOK_URL", "https://sms.test.invalid/send")
    admin_headers = auth(login(api, tenants["users"][0].username).json["token"])
    pharmacist_headers = auth(login(api, pharmacist.username).json["token"])
    warehouse_headers = auth(login(api, warehouse.username).json["token"])
    pharma_hub_headers = auth(login(api, pharma_hub_manager.username).json["token"])

    warehouse_options = api.get("/outlet/warehouses", headers=admin_headers)
    assert warehouse_options.status_code == 200
    assert {item["name"] for item in warehouse_options.json} == {
        "MedSupply Central", "PharmaHub",
    }
    pharmacist_warehouse_options = api.get(
        "/outlet/warehouses", headers=pharmacist_headers
    )
    assert pharmacist_warehouse_options.status_code == 200
    assert {item["name"] for item in pharmacist_warehouse_options.json} == {
        "MedSupply Central", "PharmaHub",
    }

    converted_finance_login = login(api, legacy_finance.username)
    assert converted_finance_login.status_code == 200
    assert converted_finance_login.json["user"]["role"] == "pharmacist"
    converted_finance_headers = auth(converted_finance_login.json["token"])

    admin_order = api.post("/orders", headers=admin_headers, json={
        "medicine_id": product_a.id,
        "outlet_id": outlet_a.id,
        "source_outlet_id": source_warehouse.id,
        "quantity": 8,
        "message": "Please prioritize this outlet.",
    })
    assert admin_order.status_code == 201
    assert admin_order.json["order"]["status"] == "sent"
    assert admin_order.json["order"]["source_outlet_name"] == source_warehouse.name

    pharma_hub_order = api.post("/orders", headers=admin_headers, json={
        "medicine_id": product_a.id,
        "outlet_id": outlet_a.id,
        "source_outlet_id": pharma_hub.id,
        "quantity": 3,
    })
    assert pharma_hub_order.status_code == 201

    pharmacist_request = api.post("/orders/request", headers=pharmacist_headers, json={
        "medicine_id": product_a.id,
        "quantity": 5,
        "message": "Low stock; please replenish.",
    })
    assert pharmacist_request.status_code == 201
    order_id = pharmacist_request.json["order"]["id"]
    assert pharmacist_request.json["order"]["outlet_id"] == outlet_a.id
    assert api.get("/orders", headers=converted_finance_headers).status_code == 200
    assert api.post("/orders", headers=warehouse_headers, json={
        "medicine_id": product_a.id, "outlet_id": outlet_a.id, "quantity": 1,
    }).status_code == 403

    warehouse_orders = api.get("/orders", headers=warehouse_headers)
    assert warehouse_orders.status_code == 200
    inbox_orders = warehouse_orders.json["orders"]
    assert {order["id"] for order in inbox_orders} == {
        admin_order.json["order"]["id"], order_id,
    }
    pharma_hub_inbox = api.get("/orders", headers=pharma_hub_headers).json["orders"]
    assert {order["id"] for order in pharma_hub_inbox} == {
        pharma_hub_order.json["order"]["id"], order_id,
    }
    request_in_inbox = next(order for order in inbox_orders if order["id"] == order_id)
    assert request_in_inbox["message"] == "Low stock; please replenish."
    assert api.get("/ai/chat", headers=warehouse_headers).status_code == 404

    eta = "2026-12-20T12:00:00Z"
    dispatched = api.patch(f"/orders/{order_id}/status", headers=warehouse_headers, json={
        "status": "dispatched", "message": "Courier dispatched.",
        "estimated_delivery_at": eta,
    })
    assert dispatched.status_code == 200
    assert dispatched.json["order"]["estimated_delivery_at"] == eta
    arrived = api.patch(f"/orders/{order_id}/status", headers=warehouse_headers, json={
        "status": "arrived",
        "batch_number": "LOT-500",
        "expiry_date": "2099-12-31",
        "message": "Received at outlet; awaiting Admin confirmation.",
    })
    assert arrived.status_code == 200
    assert api.patch(f"/orders/{order_id}/status", headers=warehouse_headers, json={
        "status": "arrived", "batch_number": "LOT-500", "expiry_date": "2099-12-31",
    }).status_code == 409
    assert db.query(Batch).filter_by(outlet_id=outlet_a.id, medicine_id=product_a.id).count() == 0

    delivered = api.post(f"/orders/{order_id}/confirm-delivery", headers=admin_headers)
    assert delivered.status_code == 200
    assert delivered.json["order"]["status"] == "delivered"
    db.expire_all()
    received_batch = db.query(Batch).filter_by(
        outlet_id=outlet_a.id, medicine_id=product_a.id,
    ).one()
    assert received_batch.batch_number == "LOT-500"
    assert received_batch.quantity == 5
    assert api.post(f"/orders/{order_id}/confirm-delivery", headers=admin_headers).status_code == 409
    tracked = api.get("/orders", headers=pharmacist_headers).json["orders"][0]
    assert [event["status"] for event in tracked["tracking"]] == [
        "requested", "dispatched", "arrived", "delivered",
    ]
    assert len(sent_sms) == 6
    assert all("AI-BOS order #" in message for message in sent_sms)
    assert db.query(SupplyOrder).filter_by(id=order_id).one().status == "delivered"


def test_multi_item_sale_is_atomic_and_reported_as_one_transaction(api, tenants, db):
    from backend.services.inventory_service.models.batch import Batch

    business = tenants["businesses"][0]
    outlet = tenants["outlets"][0]
    first = tenants["products"][0]
    second = Product(
        name="Second medicine",
        price=20,
        cost_price=8,
        sku="SECOND",
        business_id=business.id,
    )
    db.add(second)
    db.flush()
    db.add_all([
        Batch(
            medicine_id=first.id,
            batch_number="MULTI-1",
            expiry_date=datetime.date(2099, 12, 31),
            quantity=12,
            outlet_id=outlet.id,
        ),
        Batch(
            medicine_id=second.id,
            batch_number="MULTI-2",
            expiry_date=datetime.date(2099, 12, 31),
            quantity=7,
            outlet_id=outlet.id,
        ),
    ])
    db.commit()

    headers = auth(login(api, tenants["users"][0].username).json["token"])
    response = api.post("/sales/sell", headers=headers, json={
        "outlet_id": outlet.id,
        "items": [
            {"medicine_id": first.id, "quantity": 3},
            {"medicine_id": second.id, "quantity": 4},
        ],
    })
    assert response.status_code == 200
    invoice = response.json["invoice"]
    assert invoice["total_price"] == 116
    assert [item["medicine_name"] for item in invoice["items"]] == [
        first.name, second.name,
    ]
    assert len(invoice["items"]) == 2

    db.expire_all()
    transaction_id = invoice["transaction_id"]
    rows = db.query(Sale).filter_by(transaction_id=transaction_id).order_by(Sale.id).all()
    assert [row.quantity for row in rows] == [3, 4]
    assert [row.total_price for row in rows] == [36, 80]
    assert api.get("/report/sales-count", headers=headers).json["total_sales"] == 1

    insufficient = api.post("/sales/sell", headers=headers, json={
        "outlet_id": outlet.id,
        "items": [
            {"medicine_id": first.id, "quantity": 1},
            {"medicine_id": second.id, "quantity": 20},
        ],
    })
    assert insufficient.status_code == 400
    assert "Not enough stock" in insufficient.json["error"]
    assert db.query(Sale).filter_by(transaction_id=transaction_id).count() == 2
    assert db.query(Batch).filter_by(
        outlet_id=outlet.id, medicine_id=first.id
    ).one().quantity == 9
    assert db.query(Batch).filter_by(
        outlet_id=outlet.id, medicine_id=second.id
    ).one().quantity == 3


def test_multi_item_supply_requests_and_admin_orders_share_a_group(api, tenants, db):
    from backend.services.inventory_service.models.supply_order import SupplyOrder

    business = tenants["businesses"][0]
    outlet = tenants["outlets"][0]
    first = tenants["products"][0]
    second = Product(
        name="Order second medicine",
        price=15,
        cost_price=6,
        sku="ORDER-SECOND",
        business_id=business.id,
    )
    source = Outlet(
        name="Multi-item warehouse",
        location="Central",
        type="warehouse",
        business_id=business.id,
    )
    pharma_hub = Outlet(
        name="PharmaHub",
        location="Main",
        type="warehouse",
        business_id=business.id,
    )
    db.add_all([second, source, pharma_hub])
    db.flush()
    pharmacist = User(
        username="multi_order_pharmacist",
        password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(),
        role="pharmacist",
        outlet_id=outlet.id,
        business_id=business.id,
    )
    warehouse = User(
        username="multi_order_warehouse",
        password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(),
        role="warehouse",
        outlet_id=source.id,
        business_id=business.id,
    )
    pharma_hub_manager = User(
        username="PharmaHub",
        password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(),
        role="warehouse",
        outlet_id=pharma_hub.id,
        business_id=business.id,
    )
    db.add_all([pharmacist, warehouse, pharma_hub_manager])
    db.commit()

    admin_headers = auth(login(api, tenants["users"][0].username).json["token"])
    pharmacist_headers = auth(login(api, pharmacist.username).json["token"])
    warehouse_headers = auth(login(api, warehouse.username).json["token"])
    pharma_hub_headers = auth(login(api, pharma_hub_manager.username).json["token"])

    admin_response = api.post("/orders", headers=admin_headers, json={
        "outlet_id": outlet.id,
        "source_outlet_id": source.id,
        "items": [
            {"medicine_id": first.id, "quantity": 8},
            {"medicine_id": second.id, "quantity": 12},
        ],
    })
    assert admin_response.status_code == 201
    assert len(admin_response.json["orders"]) == 2
    assert admin_response.json["order"]["group_id"] == admin_response.json["group_id"]
    assert {row["medicine_id"] for row in admin_response.json["orders"]} == {
        first.id, second.id,
    }

    request_response = api.post("/orders/request", headers=pharmacist_headers, json={
        "source_outlet_id": source.id,
        "items": [
            {"medicine_id": first.id, "quantity": 5},
            {"medicine_id": second.id, "quantity": 7},
        ],
        "message": "Please send both medicines.",
    })
    assert request_response.status_code == 201
    assert len(request_response.json["orders"]) == 2
    assert all(row["source_outlet_id"] == source.id for row in request_response.json["orders"])
    request_group = request_response.json["group_id"]
    assert db.query(SupplyOrder).filter_by(group_id=request_group).count() == 2

    warehouse_orders = api.get("/orders", headers=warehouse_headers).json["orders"]
    assert {order["group_id"] for order in warehouse_orders} == {
        admin_response.json["group_id"], request_group,
    }
    pharma_hub_orders = api.get(
        "/orders", headers=pharma_hub_headers
    ).json["orders"]
    assert request_group not in {
        order["group_id"] for order in pharma_hub_orders
    }
    assert all(order["status"] in {"sent", "requested"} for order in warehouse_orders)

    invalid_source = api.post("/orders/request", headers=pharmacist_headers, json={
        "source_outlet_id": outlet.id,
        "items": [{"medicine_id": first.id, "quantity": 1}],
    })
    assert invalid_source.status_code == 404
    assert invalid_source.json["error"] == "Source warehouse not found"


def test_ai_chat_and_demand_prediction_are_tenant_and_outlet_scoped(api, tenants, db, monkeypatch):
    from backend.services.ai_service.modules import demand_prediction
    token_a = login(api, tenants["users"][0].username).json["token"]
    token_b = login(api, tenants["users"][1].username).json["token"]
    headers_a, headers_b = auth(token_a), auth(token_b)
    outlet_a, outlet_b = tenants["outlets"]
    product_a, product_b = tenants["products"]

    expiry = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=10)).date().isoformat()
    assert api.post("/batch/add", headers=auth(token_b), json={
        "medicine_id": product_b.id, "batch_number": "TENANT-B-SECRET-BATCH",
        "expiry_date": expiry, "quantity": 5, "outlet_id": outlet_b.id,
    }).status_code == 200
    assert api.post("/sales/sell", headers=headers_b, json={
        "medicine_id": product_b.id, "quantity": 2, "outlet_id": outlet_b.id,
    }).status_code == 200

    chat_a = api.post("/ai/chat", headers=headers_a, json={"query": "What is the revenue?"})
    chat_b = api.post("/ai/chat", headers=headers_b, json={"query": "What is the revenue?"})
    assert chat_a.status_code == chat_b.status_code == 200
    assert "24.00" not in chat_a.json["response"] and "TENANT-B-SECRET" not in chat_a.json["response"]
    assert "₹24.00" in chat_b.json["response"]
    top_a = api.post("/ai/chat", headers=headers_a, json={"query": "top selling medicine"}).json["response"]
    top_b = api.post("/ai/chat", headers=headers_b, json={"query": "top selling medicine"}).json["response"]
    assert "PRODUCT B" not in top_a.upper() and "PRODUCT B" in top_b.upper()
    expiry_a = api.post("/ai/chat", headers=headers_a, json={"query": "Which batches are expiring?"})
    assert "TENANT-B-SECRET-BATCH" not in expiry_a.json["response"]
    expiry_b = api.post("/ai/chat", headers=headers_b, json={"query": "Which batches are expiring?"}).json["response"]
    assert "TENANT-B-SECRET-BATCH" in expiry_b
    restock_a = api.post("/ai/chat", headers=headers_a, json={"query": "Give restock recommendations"}).json["response"]
    restock_b = api.post("/ai/chat", headers=headers_b, json={"query": "Give restock recommendations"}).json["response"]
    assert "PRODUCT B" not in restock_a.upper() and "PRODUCT B" in restock_b.upper()
    performance_a = api.post("/ai/chat", headers=headers_a, json={"query": "outlet performance"}).json["response"]
    performance_b = api.post("/ai/chat", headers=headers_b, json={"query": "outlet performance"}).json["response"]
    assert "OUTLET B" not in performance_a.upper() and "OUTLET B" in performance_b.upper()
    margins_a = api.post("/ai/chat", headers=headers_a, json={"query": "profit margin"}).json["response"]
    margins_b = api.post("/ai/chat", headers=headers_b, json={"query": "profit margin"}).json["response"]
    assert "PRODUCT B" not in margins_a.upper() and "PRODUCT B" in margins_b.upper()
    anomaly_a = api.get("/ai/anomalies", headers=headers_a)
    anomaly_b = api.get("/ai/anomalies", headers=headers_b)
    assert anomaly_a.json["total_records"] == 0 and anomaly_b.json["total_records"] == 1
    replenish_a = api.get("/ai/replenishment", headers=headers_a).json
    replenish_b = api.get("/ai/replenishment", headers=headers_b).json
    assert all(item["medicine"] != "Product B" for item in replenish_a)
    assert not any(item["medicine"] == "Product B" for item in replenish_b)
    assert api.get(f"/ai/predict/{product_b.id}", headers=headers_a).status_code == 404

    no_history = api.get(f"/ai/predict/{product_a.id}", headers=headers_a)
    assert no_history.status_code == 200
    assert no_history.json["predicted_demand"] is None
    assert no_history.json["status"] == "insufficient_data"

    # Legacy/inconsistent sales rows are also excluded unless both parent
    # medicine and outlet belong to the authenticated business.
    now = datetime.datetime.now(datetime.timezone.utc)
    db.add_all([
        Sale(medicine_id=product_a.id, outlet_id=outlet_a.id, quantity=4, total_price=40, timestamp=now + datetime.timedelta(seconds=i))
        for i in range(3)
    ] + [
        Sale(medicine_id=product_a.id, outlet_id=outlet_b.id, quantity=1000, total_price=100000, timestamp=now + datetime.timedelta(seconds=10 + i))
        for i in range(3)
    ])
    db.commit()
    monkeypatch.setattr(demand_prediction, "HAS_ML", False)
    predicted = api.get(f"/ai/predict/{product_a.id}", headers=headers_a)
    assert predicted.status_code == 200
    assert predicted.json["predicted_demand"] == 12
    assert predicted.json["status"] == "limited_estimate"
    assert predicted.json["method"] == "available_sales_average"
    assert predicted.json["observations"] == 3

    # A non-admin in A sees only their assigned outlet, even within that business.
    second_outlet = Outlet(name="A other outlet", business_id=tenants["businesses"][0].id)
    db.add(second_outlet); db.flush()
    db.add_all([Sale(medicine_id=product_a.id, outlet_id=second_outlet.id, quantity=200,
                     total_price=2000, timestamp=now + datetime.timedelta(seconds=20 + i)) for i in range(3)])
    db.add(User(username="outlet_staff", password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(),
                role="warehouse", outlet_id=outlet_a.id, business_id=tenants["businesses"][0].id))
    db.commit()
    staff_token = login(api, "outlet_staff").json["token"]
    staff_revenue = api.post("/ai/chat", headers=auth(staff_token), json={"query": "revenue"})
    assert staff_revenue.status_code == 403


def test_default_outlets_are_created_and_retrieved_per_business(api, db):
    users = []
    businesses = []
    for suffix in ("C", "D"):
        business = BusinessProfile(business_name=f"Default Tenant {suffix}", industry="pharmacy")
        db.add(business); db.flush()
        user = User(username=f"default{suffix}", password=bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode(),
                    role="admin", business_id=business.id)
        db.add(user); db.flush()
        businesses.append(business)
        users.append(user)
    db.commit()

    outlet_sets = []
    for user in users:
        token = login(api, user.username).json["token"]
        response = api.get("/outlet/all", headers=auth(token))
        assert response.status_code == 200 and len(response.json) == 2
        outlet_sets.append({row["id"] for row in response.json})
    assert outlet_sets[0].isdisjoint(outlet_sets[1])
    db.expire_all()
    for business, outlet_ids in zip(businesses, outlet_sets):
        rows = db.query(Outlet).filter(Outlet.id.in_(outlet_ids)).all()
        assert len(rows) == 2 and {outlet.business_id for outlet in rows} == {business.id}


def test_pharmacy_medicine_batch_sales_relationships(api, tenants):
    token = login(api, tenants["users"][0].username).json["token"]
    headers = auth(token)
    outlet, product = tenants["outlets"][0], tenants["products"][0]
    assert [x["id"] for x in api.get("/medicine/all", headers=headers).json] == [product.id]
    added = api.post("/medicine/add", headers=headers, json={"name": "Legacy med", "price": 8, "cost_price": 3})
    assert added.status_code == 201
    med_id = added.json["id"]
    batch = api.post("/batch/add", headers=headers, json={"medicine_id": med_id, "batch_number": "B1", "expiry_date": "2099-01-01", "quantity": 5, "outlet_id": outlet.id})
    assert batch.status_code == 200
    assert api.post("/batch/add", headers=headers, json={"medicine_id": med_id, "batch_number": "B2", "expiry_date": "2099-06-01", "quantity": 5, "outlet_id": outlet.id}).status_code == 200
    assert api.get("/batch/all", headers=headers).json[0]["medicine_name"] == "Legacy med"
    sale = api.post("/sales/sell", headers=headers, json={"medicine_id": med_id, "quantity": 2, "outlet_id": outlet.id})
    assert sale.status_code == 200
    result = api.get("/sales/all", headers=headers).json
    assert result[0]["medicine_id"] == med_id and result[0]["invoice_number"].startswith("INV-")
    # Existing sale code sorts by expiry date; confirm the earliest batch was
    # consumed first while the later batch remains untouched.
    batches = {row["batch_number"]: row["quantity"] for row in api.get("/batch/all", headers=headers).json}
    assert batches == {"B1": 3, "B2": 5}
    assert sale.json["invoice"]["remaining_stock"] == 8
    assert sale.json["invoice"]["outlet_name"] == outlet.name
    assert sale.json["invoice"]["shop_name"] == "Business A"
