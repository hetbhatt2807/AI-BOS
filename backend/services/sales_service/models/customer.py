from sqlalchemy import Column, ForeignKey, Integer, String
from backend.database import Base

class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    type = Column(String, nullable=False)  # walk-in
    contact = Column(String)
    business_id = Column(Integer, ForeignKey("business_profiles.id"), nullable=True, index=True)
