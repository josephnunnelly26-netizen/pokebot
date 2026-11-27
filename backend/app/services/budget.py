"""Spending limits and profit math."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Purchase, PurchaseRequest
from . import settings_store as ss
from .timeutil import period_starts

COUNTED = ("ordered", "shipped", "delivered")


def spent(db: Session, since=None, product_id: int | None = None) -> float:
    q = select(func.coalesce(func.sum(Purchase.total_cost), 0.0)).where(Purchase.status.in_(COUNTED))
    if since is not None:
        q = q.where(Purchase.ts >= since)
    if product_id is not None:
        q = q.where(Purchase.product_id == product_id)
    return round(float(db.scalar(q) or 0), 2)


def reserved(db: Session, product_id: int | None = None) -> float:
    """Money held by requests that are waiting or in progress."""
    q = select(func.coalesce(func.sum(PurchaseRequest.est_total), 0.0)).where(
        PurchaseRequest.status.in_(("pending", "approved", "processing")))
    if product_id is not None:
        q = q.where(PurchaseRequest.product_id == product_id)
    return round(float(db.scalar(q) or 0), 2)


def summary(db: Session) -> dict:
    b = ss.get(db, "budgets")
    starts = period_starts(ss.get(db, "timezone"))
    out = {}
    for period in ("daily", "weekly", "monthly", "total"):
        s = spent(db, starts.get(period))
        limit = b.get(period)
        out[period] = {
            "limit": limit, "spent": s,
            "remaining": None if limit in (None, "") else round(float(limit) - s, 2),
            "percent": None if not limit else round(100 * s / float(limit), 1),
        }
    out["reserved"] = reserved(db)
    out["alert_percent"] = b.get("alert_percent", 80)
    return out


def check(db: Session, amount: float, product=None, exclude_request_id: int | None = None) -> str | None:
    """Return a reason string if spending `amount` would break a budget, else None."""
    b = ss.get(db, "budgets")
    starts = period_starts(ss.get(db, "timezone"))
    held = reserved(db)
    if exclude_request_id is not None:
        r = db.get(PurchaseRequest, exclude_request_id)
        if r and r.status in ("pending", "approved", "processing"):
            held -= r.est_total
    for period in ("daily", "weekly", "monthly", "total"):
        limit = b.get(period)
        if limit in (None, "", 0):
            continue
        total = spent(db, starts.get(period)) + held + amount
        if total > float(limit) + 0.005:
            return f"Would exceed your {period} budget (${float(limit):.2f}); this would bring it to ${total:.2f}."
    if product is not None and product.budget:
        used = spent(db, product_id=product.id) + reserved(db, product.id)
        if exclude_request_id is not None:
            r = db.get(PurchaseRequest, exclude_request_id)
            if r and r.product_id == product.id and r.status in ("pending", "approved", "processing"):
                used -= r.est_total
        if used + amount > product.budget + 0.005:
            return f"Would exceed this product's budget (${product.budget:.2f})."
    return None


def estimate(db: Session, unit_price: float, qty: int) -> dict:
    tax_rate = float(ss.get(db, "tax_rate_percent") or 0)
    ship = ss.get(db, "shipping")
    subtotal = round(unit_price * qty, 2)
    shipping = 0.0 if subtotal >= float(ship.get("free_over") or 0) and ship.get("free_over") else float(
        ship.get("default") or 0)
    tax = round(subtotal * tax_rate / 100, 2)
    return {"subtotal": subtotal, "tax": tax, "shipping": round(shipping, 2),
            "total": round(subtotal + tax + shipping, 2)}


def profit(p: Purchase) -> dict:
    """Estimated profit on unsold units + actual profit on sold units."""
    qty = max(p.quantity, 1)
    cost_per_unit = p.total_cost / qty
    unsold = max(p.quantity - p.qty_sold, 0)
    est_unit_net = (p.est_resale_price or 0) * (1 - (p.marketplace_fee_pct or 0) / 100)
    est = round(unsold * (est_unit_net - cost_per_unit), 2) if p.est_resale_price else None
    realized = round(p.sale_revenue - cost_per_unit * p.qty_sold, 2) if p.qty_sold else 0.0
    return {"cost_per_unit": round(cost_per_unit, 2), "unsold": unsold, "est_profit_unsold": est,
            "realized_profit": realized,
            "est_total_profit": None if est is None and not p.qty_sold else round((est or 0) + realized, 2)}
