from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import Product, Purchase, PurchaseRequest, utcnow
from ..services import budget as budget_svc
from ..services import purchasing
from ..services.logs import activity
from . import serializers as S

router = APIRouter(prefix="/api", tags=["purchases"], dependencies=[Depends(current_user)])


# ---------- purchase requests (approvals) ----------
@router.get("/purchase-requests")
def list_requests(status: str = "", limit: int = 100, db: Session = Depends(get_db)):
    purchasing.expire_requests(db)
    db.commit()
    q = select(PurchaseRequest).order_by(PurchaseRequest.id.desc()).limit(min(limit, 500))
    if status:
        q = q.where(PurchaseRequest.status == status)
    return [S.request(r) for r in db.scalars(q)]


@router.post("/purchase-requests/{rid}/approve")
async def approve(rid: int):
    return await purchasing.approve(rid)


@router.post("/purchase-requests/{rid}/reject")
def reject(rid: int, db: Session = Depends(get_db)):
    r = db.get(PurchaseRequest, rid)
    if not r:
        raise HTTPException(404, "Not found")
    if r.status not in ("pending", "approved"):
        raise HTTPException(400, f"Already {r.status}")
    r.status, r.decided_at, r.result = "rejected", utcnow(), "Rejected by you"
    db.commit()
    return S.request(r)


class BoughtIn(BaseModel):
    unit_price: float | None = Field(default=None, ge=0)
    quantity: int | None = Field(default=None, ge=1)
    tax: float | None = Field(default=None, ge=0)
    shipping: float | None = Field(default=None, ge=0)
    order_number: str = ""


@router.post("/purchase-requests/{rid}/bought")
def mark_bought(rid: int, body: BoughtIn, db: Session = Depends(get_db)):
    r = db.get(PurchaseRequest, rid)
    if not r:
        raise HTTPException(404, "Not found")
    if r.status not in ("approved", "pending", "expired"):
        raise HTTPException(400, f"Already {r.status}")
    p = purchasing.record_assisted(db, r, body.unit_price, body.quantity, body.tax, body.shipping,
                                   body.order_number)
    db.commit()
    return S.purchase(p)


# ---------- purchases & inventory ----------
class PurchaseIn(BaseModel):
    product_id: int | None = None
    product_name: str = Field(min_length=1, max_length=200)
    retailer_key: str = ""
    category: str = ""
    ts: datetime | None = None
    quantity: int = Field(default=1, ge=1)
    unit_price: float = Field(default=0, ge=0)
    tax: float = Field(default=0, ge=0)
    shipping: float = Field(default=0, ge=0)
    total_cost: float | None = Field(default=None, ge=0)
    order_number: str = ""
    status: str = "ordered"
    est_resale_price: float | None = Field(default=None, ge=0)
    marketplace_fee_pct: float = Field(default=13.25, ge=0, le=100)
    qty_sold: int = Field(default=0, ge=0)
    sale_revenue: float = Field(default=0, ge=0)
    notes: str = ""


def _apply(p: Purchase, body: PurchaseIn):
    data = body.model_dump()
    if data["total_cost"] is None:
        data["total_cost"] = round(data["unit_price"] * data["quantity"] + data["tax"] + data["shipping"], 2)
    if data["ts"] is None:
        data.pop("ts")
    else:
        data["ts"] = data["ts"].replace(tzinfo=None)
    for k, v in data.items():
        setattr(p, k, v)


@router.get("/purchases")
def list_purchases(db: Session = Depends(get_db)):
    return [S.purchase(p) for p in db.scalars(select(Purchase).order_by(Purchase.ts.desc()))]


@router.post("/purchases")
def add_purchase(body: PurchaseIn, force: bool = False, db: Session = Depends(get_db)):
    p = Purchase(source="manual")
    _apply(p, body)
    if not force and p.status in budget_svc.COUNTED:
        product = db.get(Product, body.product_id) if body.product_id else None
        reason = budget_svc.check(db, p.total_cost, product)
        if reason:
            raise HTTPException(409, reason + " Save anyway with 'Over budget, save anyway'.")
    db.add(p)
    activity(db, f"Recorded purchase {p.product_name} (${p.total_cost:.2f})", "info", "dashboard")
    purchasing.budget_alert(db)
    db.commit()
    return S.purchase(p)


@router.put("/purchases/{pid}")
def edit_purchase(pid: int, body: PurchaseIn, db: Session = Depends(get_db)):
    p = db.get(Purchase, pid)
    if not p:
        raise HTTPException(404, "Not found")
    _apply(p, body)
    db.commit()
    return S.purchase(p)


@router.delete("/purchases/{pid}")
def delete_purchase(pid: int, db: Session = Depends(get_db)):
    p = db.get(Purchase, pid)
    if not p:
        raise HTTPException(404, "Not found")
    db.delete(p)
    db.commit()
    return {"ok": True}


@router.get("/budget")
def budget(db: Session = Depends(get_db)):
    purchases = db.scalars(select(Purchase).where(Purchase.status.in_(budget_svc.COUNTED))).all()
    totals = {"cost": 0.0, "tax": 0.0, "shipping": 0.0, "units": 0, "units_sold": 0, "units_on_hand": 0,
              "revenue": 0.0, "realized_profit": 0.0, "est_profit_unsold": 0.0, "inventory_cost": 0.0}
    for p in purchases:
        pr = budget_svc.profit(p)
        totals["cost"] += p.total_cost
        totals["tax"] += p.tax
        totals["shipping"] += p.shipping
        totals["units"] += p.quantity
        totals["units_sold"] += p.qty_sold
        totals["units_on_hand"] += pr["unsold"]
        totals["revenue"] += p.sale_revenue
        totals["realized_profit"] += pr["realized_profit"]
        totals["est_profit_unsold"] += pr["est_profit_unsold"] or 0
        totals["inventory_cost"] += pr["cost_per_unit"] * pr["unsold"]
    totals = {k: round(v, 2) if isinstance(v, float) else v for k, v in totals.items()}
    return {"periods": budget_svc.summary(db), "totals": totals}
