import os
os.environ.setdefault("AI_BOS_SKIP_DB_INIT", "1")
os.environ.setdefault("AI_BOS_JWT_SECRET", "isolated-test-secret-key-at-least-32-bytes")

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.database import Base
from backend.core.models.business_profile import BusinessProfile  # noqa: F401
from backend.core.models.product import Product  # noqa: F401
from backend.services.auth_service.models.user import User  # noqa: F401
from backend.services.inventory_service.models.outlet import Outlet  # noqa: F401
from backend.services.inventory_service.models.inventory import Inventory, StockMovement  # noqa: F401
from backend.services.inventory_service.models.batch import Batch  # noqa: F401
from backend.services.inventory_service.models.supply_order import SupplyOrder, SupplyOrderEvent  # noqa: F401
from backend.services.sales_service.models.sale import Sale  # noqa: F401
from backend.services.sales_service.models.invoice import Invoice  # noqa: F401
from backend.services.sales_service.models.customer import Customer  # noqa: F401
from backend.shared.models.audit_log import AuditLog  # noqa: F401


@pytest.fixture
def engine(tmp_path):
    db_path = tmp_path / "isolated-tests.sqlite"
    test_engine = create_engine(f"sqlite:///{db_path}")

    @event.listens_for(test_engine, "connect")
    def enable_foreign_keys(connection, _):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    yield test_engine
    test_engine.dispose()


@pytest.fixture
def db(engine):
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    session = factory()
    yield session
    session.rollback()
    session.close()
    Base.metadata.drop_all(engine)


@pytest.fixture
def api(db, engine, monkeypatch):
    from backend import app as app_module
    factory = sessionmaker(bind=engine)
    # Routes retain imported SessionLocal references, so point each route at the
    # temporary file database before making requests.
    for module_name in (
        "backend.core.routes.business_route",
        "backend.services.auth_service.routes.auth",
        "backend.services.inventory_service.routes.inventory_route",
        "backend.services.inventory_service.routes.product_route",
        "backend.services.inventory_service.routes.outlet_route",
        "backend.services.inventory_service.routes.medicine_route",
        "backend.services.inventory_service.routes.batch_route",
        "backend.services.inventory_service.routes.supply_order_route",
        "backend.services.sales_service.routes.sales_route",
        "backend.services.sales_service.routes.report_route",
        "backend.services.sales_service.routes.customer_route",
        "backend.shared.utils.audit",
        "backend.services.ai_service.routes.ai_route",
        "backend.services.ai_service.modules.chat_engine",
        "backend.services.ai_service.modules.demand_prediction",
        "backend.services.ai_service.modules.anomaly_detection",
        "backend.services.ai_service.modules.replenishment",
    ):
        module = __import__(module_name, fromlist=["SessionLocal"])
        monkeypatch.setattr(module, "SessionLocal", factory)
    app_module.app.config.update(TESTING=True)
    app_module.app.config.update(PROPAGATE_EXCEPTIONS=False)
    return app_module.app.test_client()
