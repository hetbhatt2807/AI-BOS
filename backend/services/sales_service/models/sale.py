from sqlalchemy import Column, DateTime, Float, Index, Integer, String
from backend.database import Base
import datetime
from datetime import timezone

class Sale(Base):
    __tablename__ = "sales"
    __table_args__ = (
        Index("ix_sales_transaction_id", "transaction_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    medicine_id = Column(Integer)
    quantity = Column(Integer)
    total_price = Column(Float)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(timezone.utc))
    outlet_id = Column(Integer)
    customer_id = Column(Integer, nullable=True)
    transaction_id = Column(String(36), nullable=True)
