from fastapi import APIRouter, status

from app.api.dependencies import DB, MirrorDep, Writer
from app.schemas.customer import CustomerCreate, CustomerOut
from app.services import audit, registry

router = APIRouter(prefix="/customers", tags=["customers"])


@router.post("/", response_model=CustomerOut, status_code=status.HTTP_201_CREATED,
             summary="Create a customer (CIN stored encrypted, returned masked)")
def create_customer(payload: CustomerCreate, db: DB, user: Writer, mirror: MirrorDep):
    c = registry.create_customer(db, payload, user=user)
    audit.record(db, mirror, user, "customer.create", "customer", c.id)
    mirror.customer(c)
    return registry.to_customer_out(c)
