"""Replace global SKU uniqueness with business-scoped uniqueness."""

from sqlalchemy import inspect, text


def migrate_business_sku(engine):
    inspector = inspect(engine)
    if not inspector.has_table("medicines"):
        return
    columns = {column["name"] for column in inspector.get_columns("medicines")}
    if not {"business_id", "sku"}.issubset(columns):
        # The additive catalog and ownership migrations have not run yet.
        return

    # Fail before changing indexes if the database already contains a conflict.
    # The historical global unique index normally makes this impossible, but
    # leave all existing data intact if an unusual catalog does contain one.
    with engine.begin() as connection:
        conflict = connection.execute(text(
            "SELECT business_id, sku FROM medicines "
            "WHERE business_id IS NOT NULL AND sku IS NOT NULL "
            "GROUP BY business_id, sku HAVING COUNT(*) > 1 LIMIT 1"
        )).first()
        if conflict:
            raise RuntimeError(
                "Cannot migrate SKU uniqueness: duplicate SKU exists within business "
                f"{conflict.business_id}: {conflict.sku}"
            )

        # Drop old global SKU-only unique indexes. Existing product rows and
        # primary keys are untouched; SQLite/PostgreSQL both support DROP INDEX.
        indexes = inspect(connection).get_indexes("medicines")
        for index in indexes:
            if index.get("unique") and index.get("column_names") == ["sku"]:
                name = index["name"].replace('"', '""')
                connection.execute(text(f'DROP INDEX IF EXISTS "{name}"'))

        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_medicines_business_sku "
            "ON medicines (business_id, sku)"
        ))
