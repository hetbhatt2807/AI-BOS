from backend.core.models.business_profile import BusinessProfile
from backend.services.auth_service.models.user import User
from backend.services.inventory_service.models.outlet import Outlet


def test_industry_registry_is_exposed_and_includes_future_categories(api):
    response = api.get("/industries/")
    assert response.status_code == 200
    modules = {item["key"]: item for item in response.json}
    assert {"pharmacy", "grocery", "clothing", "electronics", "restaurant", "general_retail"} <= set(modules)
    assert "expiry_tracking" in modules["pharmacy"]["optional_features"]
    assert "size_variants" in modules["clothing"]["optional_features"]
    assert api.get("/industries/unknown").status_code == 404


def test_pharmacy_catalog_fields_and_tenant_scoped_barcode(api, db):
    business = BusinessProfile(business_name="Catalog", industry="pharmacy")
    db.add(business)
    db.flush()
    outlet = Outlet(name="Main", business_id=business.id)
    db.add(outlet)
    db.flush()
    user = User(username="catalog_admin", password="unused", role="admin", business_id=business.id, outlet_id=outlet.id)
    db.add(user)
    db.commit()

    import bcrypt
    user.password = bcrypt.hashpw(b"pass", bcrypt.gensalt(rounds=4)).decode()
    db.commit()
    login = api.post("/auth/login", json={"username": user.username, "password": "pass"})
    headers = {"Authorization": f"Bearer {login.json['token']}"}

    payload = {
        "name": "Acetaminophen 500", "selling_price": 10, "cost_price": 6,
        "brand_name": "Brand A", "generic_name": "Paracetamol", "active_ingredient": "Paracetamol",
        "strength": "500 mg", "dosage_form": "tablet", "prescription_required": False,
        "barcode": "BAR-100", "pack_size": 100, "strip_size": 10, "unit": "tablet",
    }
    created = api.post("/products/add", headers=headers, json=payload)
    assert created.status_code == 201
    assert created.json["product"]["generic_name"] == "Paracetamol"
    assert created.json["product"]["barcode"] == "BAR-100"
    assert api.post("/products/add", headers=headers, json=payload).status_code == 409

    invalid = {**payload, "barcode": "BAR-101", "pack_size": 0}
    assert api.post("/products/add", headers=headers, json=invalid).status_code == 400
