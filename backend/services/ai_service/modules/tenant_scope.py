"""Trusted business and outlet scope for AI data queries."""

from dataclasses import dataclass

from backend.services.inventory_service.models.batch import Batch
from backend.services.inventory_service.models.medicine import Medicine
from backend.services.inventory_service.models.outlet import Outlet
from backend.services.sales_service.models.sale import Sale


@dataclass(frozen=True)
class TenantScope:
    business_id: int
    role: str
    outlet_id: int | None

    @classmethod
    def from_user(cls, user):
        return cls(business_id=user.business_id, role=user.role, outlet_id=user.outlet_id)

    @property
    def restrict_outlet(self):
        return self.role != "admin"


def apply_outlet_scope(query, scope, outlet_column):
    if scope.restrict_outlet:
        query = query.filter(outlet_column == scope.outlet_id)
    return query


def scoped_outlets(db, scope):
    query = db.query(Outlet).filter(Outlet.business_id == scope.business_id)
    return apply_outlet_scope(query, scope, Outlet.id)


def scoped_medicines(db, scope):
    return db.query(Medicine).filter(Medicine.business_id == scope.business_id)


def scoped_sales(db, scope):
    query = db.query(Sale).join(
        Medicine, Medicine.id == Sale.medicine_id
    ).join(Outlet, Outlet.id == Sale.outlet_id).filter(
        Medicine.business_id == scope.business_id,
        Outlet.business_id == scope.business_id,
    )
    return apply_outlet_scope(query, scope, Outlet.id)


def scoped_batches(db, scope):
    query = db.query(Batch).join(
        Medicine, Medicine.id == Batch.medicine_id
    ).join(Outlet, Outlet.id == Batch.outlet_id).filter(
        Medicine.business_id == scope.business_id,
        Outlet.business_id == scope.business_id,
    )
    return apply_outlet_scope(query, scope, Outlet.id)


