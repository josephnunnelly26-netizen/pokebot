from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import CATEGORIES, PRIORITIES, PURCHASE_MODES, PriceHistory, Product, Retailer, StockHistory, utcnow
from ..services.logs import activity
from . import serializers as S

router = APIRouter(prefix="/api/products", tags=["products"], dependencies=[Depends(current_user)])

EDITABLE = ["name", "retailer_key", "url", "sku", "upc", "keywords", "image_url", "category", "language", "msrp",
            "max_price", "max_quantity", "priority", "interval_seconds", "notify", "notify_price_change",
            "purchase_mode", "budget", "enabled", "notes"]


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    retailer_key: str
    url: str = ""
    sku: str = ""
    upc: str = ""
    keywords: str = ""
    image_url: str = ""
    category: str = "etb"
    language: str = "english"
    msrp: float | None = Field(default=None, ge=0)
    max_price: float | None = Field(default=None, ge=0)
    max_quantity: int = Field(default=1, ge=1, le=50)
    priority: str = "normal"
    interval_seconds: int = Field(default=120, ge=5, le=86400)
    notify: bool = True
    notify_price_change: bool = True
    purchase_mode: str = "alert"
    budget: float | None = Field(default=None, ge=0)
    enabled: bool = True
    notes: str = ""

    @field_validator("priority")
    @classmethod
    def _prio(cls, v):
        if v not in PRIORITIES:
            raise ValueError(f"priority must be one of {list(PRIORITIES)}")
        return v

    @field_validator("purchase_mode")
    @classmethod
    def _mode(cls, v):
        if v not in PURCHASE_MODES:
            raise ValueError(f"purchase_mode must be one of {PURCHASE_MODES}")
        return v

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        # Unknown categories are allowed so you can track future collectibles; keep it tidy though.
        return (v or "other_collectible").strip().lower().replace(" ", "_")[:40]

    @field_validator("url", "image_url")
    @classmethod
    def _url(cls, v):
        v = (v or "").strip()
        if v and not v.startswith(("https://", "http://")):
            raise ValueError("links must start with https://")
        return v


@router.get("/meta")
def meta():
    return {"categories": CATEGORIES, "priorities": list(PRIORITIES), "purchase_modes": PURCHASE_MODES}


@router.get("")
def list_products(search: str = "", db: Session = Depends(get_db)):
    q = select(Product).order_by(Product.id.desc())
    if search:
        like = f"%{search}%"
        q = q.where(or_(Product.name.ilike(like), Product.sku.ilike(like), Product.upc.ilike(like),
                        Product.keywords.ilike(like)))
    return [S.product(p) for p in db.scalars(q).unique()]


def _get(db, pid) -> Product:
    p = db.get(Product, pid)
    if p is None:
        raise HTTPException(404, "Product not found")
    return p


def _check_retailer(db, key):
    if db.get(Retailer, key) is None:
        raise HTTPException(400, f"Unknown retailer '{key}'")


@router.post("")
def create(body: ProductIn, db: Session = Depends(get_db)):
    _check_retailer(db, body.retailer_key)
    p = Product(**body.model_dump())
    db.add(p)
    db.flush()
    activity(db, f"Added product {p.name}", "info", "dashboard", p.id, p.retailer_key)
    db.commit()
    return S.product(db.get(Product, p.id))


@router.get("/{pid}")
def get_one(pid: int, db: Session = Depends(get_db)):
    p = _get(db, pid)
    prices = db.scalars(select(PriceHistory).where(PriceHistory.product_id == pid)
                        .order_by(PriceHistory.ts.desc()).limit(200)).all()
    stock = db.scalars(select(StockHistory).where(StockHistory.product_id == pid)
                       .order_by(StockHistory.ts.desc()).limit(200)).all()
    return {**S.product(p),
            "price_history": [{"ts": S.iso(x.ts), "price": x.price, "old_price": x.old_price} for x in prices],
            "stock_history": [{"ts": S.iso(x.ts), "in_stock": x.in_stock, "status": x.status, "price": x.price,
                               "is_restock": x.is_restock} for x in stock]}


@router.put("/{pid}")
def update_one(pid: int, body: ProductIn, db: Session = Depends(get_db)):
    p = _get(db, pid)
    _check_retailer(db, body.retailer_key)
    data = body.model_dump()
    retailer_changed = data["retailer_key"] != p.retailer_key or data["sku"] != p.sku or data["url"] != p.url
    for k in EDITABLE:
        setattr(p, k, data[k])
    if retailer_changed:
        p.in_stock, p.stock_status, p.price, p.cart_url, p.seen_title = None, "unknown", None, "", ""
    p.next_check_at = utcnow()
    activity(db, f"Edited product {p.name}", "info", "dashboard", p.id, p.retailer_key)
    db.commit()
    return S.product(p)


@router.delete("/{pid}")
def delete_one(pid: int, db: Session = Depends(get_db)):
    p = _get(db, pid)
    activity(db, f"Deleted product {p.name}", "info", "dashboard", None, p.retailer_key)
    db.delete(p)
    db.commit()
    return {"ok": True}


@router.post("/{pid}/duplicate")
def duplicate(pid: int, db: Session = Depends(get_db)):
    p = _get(db, pid)
    copy = Product(**{k: getattr(p, k) for k in EDITABLE})
    copy.name = (p.name + " (copy)")[:200]
    copy.enabled = False  # so you can change the store/link before it starts
    db.add(copy)
    db.commit()
    return S.product(db.get(Product, copy.id))


@router.post("/{pid}/pause")
def pause(pid: int, db: Session = Depends(get_db)):
    p = _get(db, pid)
    p.enabled = False
    db.commit()
    return S.product(p)


@router.post("/{pid}/resume")
def resume(pid: int, db: Session = Depends(get_db)):
    p = _get(db, pid)
    p.enabled, p.next_check_at = True, utcnow()
    db.commit()
    return S.product(p)


@router.post("/{pid}/check-now")
def check_now(pid: int, db: Session = Depends(get_db)):
    p = _get(db, pid)
    p.next_check_at = utcnow() - timedelta(seconds=1)
    db.commit()
    return {"ok": True, "message": "Queued. Result appears within a few seconds (store rate limits apply)."}


class BulkIn(BaseModel):
    ids: list[int]
    action: str  # pause|resume|delete


@router.post("/bulk")
def bulk(body: BulkIn, db: Session = Depends(get_db)):
    n = 0
    for p in db.scalars(select(Product).where(Product.id.in_(body.ids))).unique():
        if body.action == "pause":
            p.enabled = False
        elif body.action == "resume":
            p.enabled, p.next_check_at = True, utcnow()
        elif body.action == "delete":
            db.delete(p)
        else:
            raise HTTPException(400, "Unknown action")
        n += 1
    db.commit()
    return {"ok": True, "count": n}
