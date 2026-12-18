from backend.industries.base.config import IndustryConfig, IndustryModule


class PharmacyModule(IndustryModule):
    config = IndustryConfig(
        key="pharmacy",
        name="Medical Store / Pharmacy",
        categories=("medicine", "medical_device", "personal_care", "other"),
        units=("box", "strip", "tablet", "capsule", "bottle", "vial", "ampoule", "tube", "ml", "g", "piece"),
        optional_features=frozenset({"batch_tracking", "expiry_tracking", "prescription_reference", "packaging_conversions"}),
        navigation=("overview", "sales", "products", "inventory", "batches", "purchases", "suppliers", "customers", "reports"),
    )

    def validate_product(self, attributes):
        if attributes.get("prescription_required") not in (None, True, False):
            return False, "prescription_required must be a boolean"
        for field in ("pack_size", "strip_size"):
            value = attributes.get(field)
            if value is not None and (type(value) is not int or value <= 0):
                return False, f"{field} must be a positive integer when provided"
        return True, None
