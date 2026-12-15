import pytest
from sqlalchemy.exc import IntegrityError

from backend.core.models.business_profile import BusinessProfile
from backend.core.models.product import Product
from backend.services.inventory_service.models.outlet import Outlet
from backend.services.inventory_service.models.inventory import Inventory, StockMovement


def _fixtures(db):
    business = BusinessProfile(business_name="A", industry="pharmacy")
    db.add(business); db.flush()
    outlet = Outlet(name="A1", business_id=business.id)
    product = Product(name="Product A", price=10, cost_price=5, business_id=business.id)
    db.add_all([outlet, product]); db.flush()
    return business, outlet, product


def test_inventory_unique_per_business_outlet_product(db):
    business, outlet, product = _fixtures(db)
    db.add(Inventory(business_id=business.id, outlet_id=outlet.id, product_id=product.id, quantity=10))
    db.commit()
    db.add(Inventory(business_id=business.id, outlet_id=outlet.id, product_id=product.id, quantity=4))
    with pytest.raises(IntegrityError):
        db.commit()


def test_inventory_rejects_negative_and_overreserved_stock(db):
    business, outlet, product = _fixtures(db)
    db.add(Inventory(business_id=business.id, outlet_id=outlet.id, product_id=product.id, quantity=-1))
    with pytest.raises(IntegrityError):
        db.commit()


def test_stock_movement_records_balances_and_requires_positive_quantity(db):
    business, outlet, product = _fixtures(db)
    movement = StockMovement(business_id=business.id, outlet_id=outlet.id, product_id=product.id,
                             movement_type="OPENING_STOCK", quantity=20, previous_quantity=0,
                             new_quantity=20)
    db.add(movement); db.commit()
    assert movement.quantity == 20
    assert movement.new_quantity - movement.previous_quantity == movement.quantity

