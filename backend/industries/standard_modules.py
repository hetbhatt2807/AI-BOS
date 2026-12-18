"""Starter configurations for additional retail categories."""

from backend.industries.base.config import IndustryConfig, IndustryModule


class ConfiguredRetailModule(IndustryModule):
    def __init__(self, config):
        self.config = config


STARTER_MODULES = (
    IndustryConfig("grocery", "Grocery / General Store", ("produce", "packaged_food", "household", "other"), ("piece", "kg", "g", "l", "ml", "pack", "box"), frozenset({"expiry_tracking", "weight_pricing"}), ("overview", "sales", "products", "inventory", "purchases", "suppliers", "customers", "reports")),
    IndustryConfig("clothing", "Clothing / Fashion", ("clothing", "footwear", "accessories", "other"), ("piece", "pair", "set"), frozenset({"size_variants", "color_variants"}), ("overview", "sales", "products", "inventory", "purchases", "suppliers", "customers", "reports")),
    IndustryConfig("electronics", "Electronics", ("computer", "mobile", "appliance", "accessory", "other"), ("piece", "box", "set"), frozenset({"serial_tracking", "warranty_tracking"}), ("overview", "sales", "products", "inventory", "purchases", "suppliers", "customers", "reports")),
    IndustryConfig("restaurant", "Restaurant", ("food", "beverage", "ingredient", "other"), ("piece", "portion", "kg", "g", "l", "ml"), frozenset({"recipe_tracking", "table_service"}), ("overview", "sales", "products", "inventory", "purchases", "suppliers", "reports")),
    IndustryConfig("general_retail", "General Retail", ("general", "other"), ("piece", "pack", "box"), frozenset(), ("overview", "sales", "products", "inventory", "purchases", "suppliers", "customers", "reports")),
)
