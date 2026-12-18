"""Add transaction/group identifiers used by multi-item sales and orders."""

from sqlalchemy import inspect, text


def _add_column(engine, table, column, definition, index_name):
    inspector = inspect(engine)
    if not inspector.has_table(table):
        return
    columns = {item["name"] for item in inspector.get_columns(table)}
    with engine.begin() as connection:
        if column not in columns:
            connection.execute(text(
                f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
            ))
        connection.execute(text(
            f"CREATE INDEX IF NOT EXISTS {index_name} ON {table} ({column})"
        ))


def migrate_multi_item_columns(engine):
    _add_column(
        engine, "sales", "transaction_id", "VARCHAR(36)", "ix_sales_transaction_id"
    )
    _add_column(
        engine, "supply_orders", "group_id", "VARCHAR(36)", "ix_supply_orders_group_id"
    )
