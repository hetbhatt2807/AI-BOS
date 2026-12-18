from sqlalchemy import Column, Date, DateTime, ForeignKey, Index, Integer, String, Text, func

from backend.database import Base


class SupplyOrder(Base):
    __tablename__ = "supply_orders"
    __table_args__ = (
        Index("ix_supply_orders_business_status", "business_id", "status"),
        Index("ix_supply_orders_group_id", "group_id"),
    )

    id = Column(Integer, primary_key=True)
    business_id = Column(Integer, ForeignKey("business_profiles.id"), nullable=False, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False, index=True)
    outlet_id = Column(Integer, ForeignKey("outlets.id"), nullable=False, index=True)
    source_outlet_id = Column(Integer, ForeignKey("outlets.id"), nullable=True, index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    order_type = Column(String(20), nullable=False)
    quantity = Column(Integer, nullable=False)
    status = Column(String(30), nullable=False)
    message = Column(Text)
    estimated_delivery_at = Column(DateTime)
    batch_number = Column(String(100))
    expiry_date = Column(Date)
    delivered_at = Column(DateTime)
    group_id = Column(String(36), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class SupplyOrderEvent(Base):
    __tablename__ = "supply_order_events"

    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("supply_orders.id"), nullable=False, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(String(30), nullable=False)
    message = Column(Text)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
