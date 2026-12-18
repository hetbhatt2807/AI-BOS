"""Industry metadata used to configure the shared AI-BOS platform."""

from dataclasses import dataclass


@dataclass(frozen=True)
class IndustryConfig:
    key: str
    name: str
    categories: tuple[str, ...]
    units: tuple[str, ...]
    optional_features: frozenset[str]
    navigation: tuple[str, ...]


class IndustryModule:
    """Interface for industry-owned validation and display configuration."""

    config: IndustryConfig

    def validate_product(self, attributes: dict) -> tuple[bool, str | None]:
        return True, None

    def serialize_config(self) -> dict:
        return {
            "key": self.config.key,
            "name": self.config.name,
            "categories": list(self.config.categories),
            "units": list(self.config.units),
            "optional_features": sorted(self.config.optional_features),
            "navigation": list(self.config.navigation),
        }
