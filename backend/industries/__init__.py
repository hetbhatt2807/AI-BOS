from backend.industries.base.registry import industry_registry
from backend.industries.pharmacy.module import PharmacyModule
from backend.industries.standard_modules import ConfiguredRetailModule, STARTER_MODULES

industry_registry.register(PharmacyModule())
for _config in STARTER_MODULES:
    industry_registry.register(ConfiguredRetailModule(_config))

__all__ = ["industry_registry"]
