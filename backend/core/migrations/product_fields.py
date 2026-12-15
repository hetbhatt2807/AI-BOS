"""Safely add generic catalog fields to the legacy medicines table."""

from sqlalchemy import inspect, text


def migrate_product_fields(engine):
    inspector = inspect(engine)
    if not inspector.has_table("medicines"):
        return

    existing = {column["name"] for column in inspector.get_columns("medicines")}
    # Defaults keep existing rows valid and make this migration repeatable.
    additions = {
        "sku": "VARCHAR",
        "unit": "VARCHAR NOT NULL DEFAULT 'unit'",
        "status": "VARCHAR NOT NULL DEFAULT 'active'",
        "industry_classification": "VARCHAR",
        "created_at": "DATETIME",
        "updated_at": "DATETIME",
    }

    with engine.begin() as connection:
        for name, definition in additions.items():
            if name not in existing:
                connection.execute(text(f'ALTER TABLE medicines ADD COLUMN "{name}" {definition}'))

        # Give legacy catalog rows useful timestamps without overwriting any
        # timestamp that may already have been recorded.
        connection.execute(text(
            "UPDATE medicines SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL"
        ))
        connection.execute(text(
            "UPDATE medicines SET updated_at = created_at WHERE updated_at IS NULL"
        ))

