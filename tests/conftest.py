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
