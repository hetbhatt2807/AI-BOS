from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, String, func

from backend.database import Base


class Product(Base):
    """Generic product catalog backed by the legacy medicines table.

    Keeping the table and primary key stable preserves existing batch and
    pharmacy sales references while allowing the catalog to grow generically.
    """

    __tablename__ = "medicines"
    __table_args__ = (
        Index("uq_medicines_business_sku", "business_id", "sku", unique=True),
    )

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    description = Column(String)
    price = Column(Float, nullable=False)  # Legacy selling-price column.
    category = Column(String)
    cost_price = Column(Float, nullable=False)
    sku = Column(String, nullable=True)
    unit = Column(String, nullable=False, default="unit", server_default="unit")
    status = Column(String, nullable=False, default="active", server_default="active")
    industry_classification = Column(String)
    created_at = Column(DateTime, nullable=True, default=func.now(), server_default=func.now())
    updated_at = Column(DateTime, nullable=True, default=func.now(), onupdate=func.now())
    business_id = Column(Integer, ForeignKey("business_profiles.id"), nullable=True, index=True)

    @property
    def selling_price(self):
        return self.price


Medicine = Product
