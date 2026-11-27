import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import current_user
from ..models import Product, Retailer, utcnow
from ..retailers import registry
from ..retailers.base import RetailerError
from ..security import encrypt, is_masked
from ..services.logs import activity
from ..services.purchasing import creds_for
from . import serializers as S

router = APIRouter(prefix="/api/retailers", tags=["retailers"], dependencies=[Depends(current_user)])


@router.get("")
def list_retailers(db: Session = Depends(get_db)):
    counts = dict(db.execute(select(Product.retailer_key, func.count()).group_by(Product.retailer_key)).all())
    rows = db.scalars(select(Retailer).order_by(Retailer.name)).all()
    return [S.retailer(r, counts.get(r.key, 0)) for r in rows]


class RetailerIn(BaseModel):
    enabled: bool | None = None
    request_gap_seconds: float | None = Field(default=None, ge=0.2, le=3600)
    min_interval_seconds: int | None = Field(default=None, ge=5, le=86400)
    credentials: dict[str, str] | None = None
    page_checks_allowed: bool | None = None


@router.put("/{key}")
def update(key: str, body: RetailerIn, db: Session = Depends(get_db)):
    r = db.get(Retailer, key)
    mod = registry.get(key)
    if r is None or mod is None:
        raise HTTPException(404, "Unknown retailer")
    if body.enabled is not None:
        r.enabled = body.enabled
        r.status = "idle" if body.enabled else "disabled"
        r.cooldown_until, r.cooldown_level, r.consecutive_errors = None, 0, 0
    if body.page_checks_allowed is not None:
        r.page_checks_allowed = body.page_checks_allowed
        activity(db, f"{r.name}: polite page checks {'allowed' if body.page_checks_allowed else 'turned off'}",
                 "warning" if body.page_checks_allowed else "info", "dashboard", retailer_key=key)
    if body.request_gap_seconds is not None:
        r.request_gap_seconds = body.request_gap_seconds
    if body.min_interval_seconds is not None:
        r.min_interval_seconds = body.min_interval_seconds
    if body.credentials is not None:
        creds = dict(r.credentials_enc or {})
        fields = {f.name: f for f in mod.credential_fields}
        for name, value in body.credentials.items():
            if name not in fields or is_masked(value):
                continue
            value = (value or "").strip()
            creds[name] = (encrypt(value) if fields[name].secret else value) if value else ""
        r.credentials_enc = creds
        r.status = "idle"
    activity(db, f"Updated retailer settings for {r.name}", "info", "dashboard", retailer_key=key)
    db.commit()
    count = db.scalar(select(func.count()).select_from(Product).where(Product.retailer_key == key))
    return S.retailer(r, count)


class TestIn(BaseModel):
    sku: str = ""
    upc: str = ""
    url: str = ""


@router.post("/{key}/test")
async def test(key: str, body: TestIn, db: Session = Depends(get_db)):
    """Try one check with this store's settings, without saving anything."""
    r = db.get(Retailer, key)
    mod = registry.get(key)
    if r is None or mod is None:
        raise HTTPException(404, "Unknown retailer")
    fake = Product(id=0, name="test", retailer_key=key, sku=body.sku, upc=body.upc, url=body.url,
                   max_quantity=1, in_stock=None, msrp=None)
    try:
        async with httpx.AsyncClient(headers={"User-Agent": get_settings().user_agent}) as http:
            res = await mod.check(fake, creds_for(r), http)
    except RetailerError as e:
        return {"ok": False, "message": str(e)}
    r.status, r.last_success_at = "ok", utcnow()
    db.commit()
    return {"ok": True, "message": "Connection works", "result": res.__dict__}
