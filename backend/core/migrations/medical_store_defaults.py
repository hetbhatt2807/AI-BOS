"""Seed the fixed pharmacy tenant and its two initial MedixCare branches."""

from sqlalchemy import inspect, text


def seed_medical_store_defaults(engine):
    inspector = inspect(engine)
    if not inspector.has_table("business_profiles") or not inspector.has_table("outlets"):
        return

    with engine.begin() as connection:
        business = connection.execute(text(
            "SELECT id FROM business_profiles WHERE industry = 'pharmacy' ORDER BY id LIMIT 1"
        )).first()
        if business:
            business_id = business.id
        else:
            business_id = connection.execute(text(
                "INSERT INTO business_profiles (business_name, industry, business_description) "
                "VALUES ('MedixCare Medical Store', 'pharmacy', 'MedixCare pharmacy business') "
                "RETURNING id"
            )).scalar_one()

        branches = (
            ("MedixCare Main branch", "Ambawadi", "Store A - Main Pharmacy"),
            ("MedixCare Bopal Branch", "Bopal", "Store B - MedixCare Bopal Branch"),
        )
        for name, location, legacy_name in branches:
            existing = connection.execute(text(
                "SELECT id FROM outlets WHERE business_id = :business_id "
                "AND (name = :name OR name = :legacy_name) ORDER BY id LIMIT 1"
            ), {
                "business_id": business_id,
                "name": name,
                "legacy_name": legacy_name,
            }).first()
            if existing:
                connection.execute(text(
                    "UPDATE outlets SET name = :name, location = :location "
                    "WHERE id = :outlet_id"
                ), {"name": name, "location": location, "outlet_id": existing.id})
            else:
                connection.execute(text(
                    "INSERT INTO outlets (name, location, type, business_id) "
                    "VALUES (:name, :location, 'Retail', :business_id)"
                ), {"name": name, "location": location, "business_id": business_id})

        source_warehouses = (
            ("MedSupply Central", "Central"),
            ("PharmaHub", "Main"),
        )
        for name, location in source_warehouses:
            existing = connection.execute(text(
                "SELECT id FROM outlets WHERE business_id = :business_id "
                "AND name = :name ORDER BY id LIMIT 1"
            ), {"business_id": business_id, "name": name}).first()
            if existing:
                connection.execute(text(
                    "UPDATE outlets SET location = :location, type = 'warehouse' "
                    "WHERE id = :outlet_id"
                ), {
                    "location": location,
                    "outlet_id": existing.id,
                })
            else:
                connection.execute(text(
                    "INSERT INTO outlets (name, location, type, business_id) "
                    "VALUES (:name, :location, 'warehouse', :business_id)"
                ), {
                    "name": name,
                    "location": location,
                    "business_id": business_id,
                })
