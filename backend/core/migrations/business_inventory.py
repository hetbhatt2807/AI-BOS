"""Additive business ownership backfill and inventory schema migration."""

from sqlalchemy import inspect, text


def migrate_business_inventory(engine):
    inspector = inspect(engine)
    additions = {
        "medicines": {"business_id": "INTEGER"},
        "outlets": {"business_id": "INTEGER"},
        "users": {"business_id": "INTEGER"},
        "customers": {"business_id": "INTEGER"},
    }
    with engine.begin() as connection:
        for table, columns in additions.items():
            if not inspector.has_table(table):
                continue
            existing = {column["name"] for column in inspect(connection).get_columns(table)}
            for name, definition in columns.items():
                if name not in existing:
                    connection.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {definition}'))

        if not inspector.has_table("business_profiles"):
            return

        result = connection.execute(text(
            "SELECT id FROM business_profiles WHERE business_name = :name ORDER BY id LIMIT 1"
        ), {"name": "AI-BOS Medical Store"}).first()
        if result:
            business_id = result[0]
        else:
            business_id = connection.execute(text(
                "INSERT INTO business_profiles (business_name, industry, business_description) "
                "VALUES (:name, :industry, :description) RETURNING id"
            ), {
                "name": "AI-BOS Medical Store",
                "industry": "pharmacy",
                "description": "Initial business tenant for the existing AI-BOS medical store records.",
            }).scalar_one()

        # Ownership mapping is based on the user's explicit confirmation.
        for table in ("medicines", "outlets", "users"):
            if inspector.has_table(table):
                connection.execute(text(
                    f'UPDATE "{table}" SET business_id = :business_id WHERE business_id IS NULL'
                ), {"business_id": business_id})

        # Assign historical customers only when all linked, valid sales point
        # to exactly one business. Ambiguous and unused customers remain
        # unassigned and are therefore hidden from tenant-scoped APIs.
        if all(inspector.has_table(table) for table in ("customers", "sales", "medicines", "outlets")):
            connection.execute(text(
                "UPDATE customers SET business_id = ("
                " SELECT MIN(m.business_id) FROM sales s "
                " JOIN medicines m ON m.id = s.medicine_id "
                " JOIN outlets o ON o.id = s.outlet_id "
                " WHERE s.customer_id = customers.id "
                " AND m.business_id = o.business_id "
                " GROUP BY s.customer_id "
                " HAVING COUNT(DISTINCT m.business_id) = 1"
                ") WHERE business_id IS NULL"
            ))

        for table, column in (("medicines", "business_id"), ("outlets", "business_id"), ("users", "business_id"), ("customers", "business_id")):
            if inspector.has_table(table):
                connection.execute(text(
                    f'CREATE INDEX IF NOT EXISTS "ix_{table}_{column}" ON "{table}" ("{column}")'
                ))
