import sqlite3
import pytest
from sqlalchemy.exc import IntegrityError

from sqlalchemy import create_engine

from backend.core.migrations.business_inventory import migrate_business_inventory
from backend.core.migrations.product_fields import migrate_product_fields
from backend.core.migrations.business_sku import migrate_business_sku
from backend.core.migrations.pharmacy_catalog import migrate_pharmacy_catalog
from backend.core.migrations.multi_item import migrate_multi_item_columns
from backend.core.migrations.medical_store_defaults import seed_medical_store_defaults
from backend.database import Base
from backend.core.models.business_profile import BusinessProfile  # noqa: F401
from backend.core.models.product import Product  # noqa: F401
from backend.services.auth_service.models.user import User  # noqa: F401
from backend.services.inventory_service.models.outlet import Outlet  # noqa: F401
from backend.services.inventory_service.models.inventory import Inventory, StockMovement  # noqa: F401
from backend.services.inventory_service.models.batch import Batch  # noqa: F401


def _legacy_database(path):
    connection = sqlite3.connect(path)
    connection.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE business_profiles (id INTEGER PRIMARY KEY, business_name VARCHAR(150) NOT NULL,
          industry VARCHAR(80) NOT NULL, business_description TEXT, created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
          updated_at DATETIME DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE outlets (id INTEGER PRIMARY KEY, name VARCHAR NOT NULL, location VARCHAR, type VARCHAR);
        CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR, password VARCHAR, role VARCHAR, outlet_id INTEGER REFERENCES outlets(id));
        CREATE TABLE medicines (id INTEGER PRIMARY KEY, name VARCHAR NOT NULL, description VARCHAR,
          price FLOAT NOT NULL, category VARCHAR, cost_price FLOAT NOT NULL);
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name VARCHAR NOT NULL, type VARCHAR NOT NULL, contact VARCHAR);
        CREATE TABLE sales (id INTEGER PRIMARY KEY, medicine_id INTEGER, quantity INTEGER, total_price FLOAT,
          timestamp DATETIME, outlet_id INTEGER, customer_id INTEGER);
        CREATE TABLE batches (id INTEGER PRIMARY KEY, medicine_id INTEGER REFERENCES medicines(id),
          batch_number VARCHAR NOT NULL, expiry_date DATE NOT NULL, quantity INTEGER NOT NULL,
          outlet_id INTEGER REFERENCES outlets(id));
        INSERT INTO outlets VALUES (7, 'Store A', 'Town', 'Retail');
        INSERT INTO medicines VALUES (9, 'Test Product', 'Existing', 100, 'General', 70);
        INSERT INTO batches VALUES (4, 9, 'B-1', '2030-01-01', 10, 7);
        INSERT INTO users VALUES (3, 'admin', 'hash', 'admin', NULL);
        INSERT INTO customers VALUES (6, 'Legacy Customer', 'retail', NULL);
        INSERT INTO sales VALUES (5, 9, 1, 100, '2030-01-01', 7, 6);
    """)
    connection.commit()
    connection.close()


def test_legacy_migrations_are_repeatable_and_preserve_ids_and_foreign_keys(tmp_path):
    path = tmp_path / "legacy.sqlite"
    _legacy_database(path)
    engine = create_engine(f"sqlite:///{path}")
    before = sqlite3.connect(path)
    original_batch_fk = before.execute("PRAGMA foreign_key_list(batches)").fetchall()
    before.close()

    migrate_product_fields(engine)
    migrate_business_inventory(engine)
    migrate_business_sku(engine)
    migrate_pharmacy_catalog(engine)
    migrate_product_fields(engine)
    migrate_business_inventory(engine)
    migrate_business_sku(engine)
    migrate_pharmacy_catalog(engine)
    Base.metadata.create_all(engine)
    seed_medical_store_defaults(engine)
    seed_medical_store_defaults(engine)

    check = sqlite3.connect(path)
    assert check.execute("SELECT id, name FROM medicines").fetchall() == [(9, "Test Product")]
    assert check.execute("SELECT id, medicine_id, outlet_id FROM batches").fetchall() == [(4, 9, 7)]
    assert check.execute("SELECT id, business_id FROM medicines").fetchall() == [(9, 1)]
    assert check.execute("SELECT id, business_id FROM outlets").fetchall() == [
        (7, 1), (8, 1), (9, 1), (10, 1), (11, 1),
    ]
    assert check.execute(
        "SELECT name, type FROM outlets WHERE type = 'warehouse' ORDER BY id"
    ).fetchall() == [
        ("MedSupply Central", "warehouse"), ("PharmaHub", "warehouse"),
    ]
    assert check.execute("SELECT id, business_id FROM users").fetchall() == [(3, 1)]
    assert check.execute("SELECT id, business_id FROM customers").fetchall() == [(6, 1)]
    assert check.execute("PRAGMA foreign_key_list(batches)").fetchall() == original_batch_fk
    assert check.execute("SELECT COUNT(*) FROM business_profiles").fetchone()[0] == 1
    assert "generic_name" in {row[1] for row in check.execute("PRAGMA table_info(medicines)").fetchall()}
    check.close()
    engine.dispose()


def test_fresh_migrations_create_pharmacy_business_and_default_branches(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.sqlite'}")
    migrate_product_fields(engine)
    migrate_business_inventory(engine)
    migrate_business_sku(engine)
    Base.metadata.create_all(engine)
    seed_medical_store_defaults(engine)
    connection = sqlite3.connect(engine.url.database)
    assert connection.execute("SELECT COUNT(*) FROM inventory").fetchone()[0] == 0
    assert connection.execute("SELECT COUNT(*) FROM stock_movements").fetchone()[0] == 0
    assert connection.execute("SELECT business_name, industry FROM business_profiles").fetchall() == [("MedixCare Medical Store", "pharmacy")]
    assert connection.execute("SELECT name, location FROM outlets ORDER BY id").fetchall() == [
        ("MedixCare Main branch", "Ambawadi"),
        ("MedixCare Bopal Branch", "Bopal"),
        ("MedSupply Central", "Central"),
        ("PharmaHub", "Main"),
    ]
    connection.close()
    engine.dispose()


def test_multi_item_migration_is_repeatable_and_preserves_rows(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'multi-item.sqlite'}")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE sales (id INTEGER PRIMARY KEY, medicine_id INTEGER, quantity INTEGER)"
        )
        connection.exec_driver_sql(
            "INSERT INTO sales VALUES (1, 9, 2)"
        )
        connection.exec_driver_sql(
            "CREATE TABLE supply_orders (id INTEGER PRIMARY KEY, medicine_id INTEGER)"
        )
        connection.exec_driver_sql(
            "INSERT INTO supply_orders VALUES (4, 9)"
        )

    migrate_multi_item_columns(engine)
    migrate_multi_item_columns(engine)

    with engine.connect() as connection:
        assert connection.exec_driver_sql(
            "SELECT id, medicine_id, transaction_id FROM sales"
        ).fetchall() == [(1, 9, None)]
        assert connection.exec_driver_sql(
            "SELECT id, medicine_id, group_id FROM supply_orders"
        ).fetchall() == [(4, 9, None)]
        assert "ix_sales_transaction_id" in {
            index["name"] for index in __import__("sqlalchemy").inspect(connection).get_indexes("sales")
        }
        assert "ix_supply_orders_group_id" in {
            index["name"] for index in __import__("sqlalchemy").inspect(connection).get_indexes("supply_orders")
        }
    engine.dispose()


def test_business_sku_migration_replaces_global_unique_index_without_rewriting_ids(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'sku.sqlite'}")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE medicines (id INTEGER PRIMARY KEY, business_id INTEGER, sku VARCHAR)")
        connection.exec_driver_sql("INSERT INTO medicines VALUES (41, 1, 'SHARED')")
        connection.exec_driver_sql("CREATE UNIQUE INDEX ix_medicines_sku ON medicines (sku)")

    migrate_business_sku(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO medicines VALUES (42, 2, 'SHARED')")
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.exec_driver_sql("INSERT INTO medicines VALUES (43, 1, 'SHARED')")

    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT id, business_id, sku FROM medicines ORDER BY id").fetchall()
        assert rows == [(41, 1, "SHARED"), (42, 2, "SHARED")]
        assert {row["name"] for row in __import__("sqlalchemy").inspect(connection).get_indexes("medicines")} == {"uq_medicines_business_sku"}
    engine.dispose()


def test_business_sku_migration_preserves_conflicting_legacy_rows_and_fails_safely(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'sku-conflict.sqlite'}")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE medicines (id INTEGER PRIMARY KEY, business_id INTEGER, sku VARCHAR)")
        connection.exec_driver_sql("INSERT INTO medicines VALUES (51, 1, 'DUP'), (52, 1, 'DUP')")
        connection.exec_driver_sql("CREATE UNIQUE INDEX old_sku_idx ON medicines (id)")

    with pytest.raises(RuntimeError, match="duplicate SKU exists within business"):
        migrate_business_sku(engine)

    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT id, sku FROM medicines ORDER BY id").fetchall() == [(51, "DUP"), (52, "DUP")]
        assert {row["name"] for row in __import__("sqlalchemy").inspect(connection).get_indexes("medicines")} == {"old_sku_idx"}
    engine.dispose()
