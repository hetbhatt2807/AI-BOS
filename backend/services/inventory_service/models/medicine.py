"""Backward-compatible import for the original pharmacy Medicine model."""

from backend.core.models.product import Product

Medicine = Product

__all__ = ["Medicine", "Product"]
