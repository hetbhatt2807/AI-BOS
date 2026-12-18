"""Add optional pharmacy catalog attributes without changing legacy rows."""

from sqlalchemy import inspect, text


def migrate_pharmacy_catalog(engine):
    inspector = inspect(engine)
    if not inspector.has_table("medicines"):
        return

    additions = {
        "barcode": "VARCHAR",
        "brand_name": "VARCHAR",
        "generic_name": "VARCHAR",
        "manufacturer": "VARCHAR",
        "active_ingredient": "VARCHAR",
        "strength": "VARCHAR",
        "dosage_form": "VARCHAR",
        "prescription_required": "BOOLEAN NOT NULL DEFAULT FALSE",
        "storage_requirements": "VARCHAR",
        "schedule_classification": "VARCHAR",
        "hsn_code": "VARCHAR",
        "mrp": "FLOAT",
        "pack_size": "INTEGER",
        "strip_size": "INTEGER",
        "minimum_stock": "INTEGER",
        "maximum_stock": "INTEGER",
        "reorder_level": "INTEGER",
    }
    existing = {column["name"] for column in inspector.get_columns("medicines")}
    with engine.begin() as connection:
        for name, definition in additions.items():
            if name not in existing:
                connection.execute(text(f'ALTER TABLE medicines ADD COLUMN "{name}" {definition}'))

        # Keep barcode uniqueness tenant scoped and preserve any legacy rows
        # if historical duplicates exist.
        duplicates = connection.execute(text(
            "SELECT business_id, barcode FROM medicines "
            "WHERE business_id IS NOT NULL AND barcode IS NOT NULL "
            "GROUP BY business_id, barcode HAVING COUNT(*) > 1 LIMIT 1"
        )).first()
        if duplicates:
            raise RuntimeError(
                "Cannot add business barcode uniqueness: duplicate barcode exists "
                f"within business {duplicates.business_id}: {duplicates.barcode}"
            )
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_medicines_business_barcode "
            "ON medicines (business_id, barcode)"
        ))
