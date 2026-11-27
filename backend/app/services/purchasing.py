"""The purchase workflow that runs when a product restocks.

Modes (set per product):
  monitor_only   record it, no alert
  alert          alert you
  open_page      alert you, and an open dashboard pops the product page open
  cart_assist    alert you with the store's add-to-cart link (where the store offers one)
  human_confirm  run every safety check, then wait for you to tap Approve
  auto_checkout  run every safety check, then buy automatically - ONLY at stores with an approved
                 checkout interface and only with the global purchasing switch on. Otherwise it
                 falls back to human_confirm.
"""
from datetime import timedelta

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import session_scope
from ..models import Product, Purchase, PurchaseRequest, Retailer, utcnow
from ..retailers import registry
from ..retailers.base import NotSupported
from ..security import decrypt
from . import budget as budget_svc
from . import settings_store as ss
from .logs import activity
from .notifications import notify


def creds_for(retailer: Retailer) -> dict:
    return {k: decrypt(v) if isinstance(v, str) else v for k, v in (retailer.credentials_enc or {}).items()}


def _dashboard_link(path: str) -> str:
    return get_settings().app_base_url.rstrip("/") + "/#/" + path


def _keywords_ok(product: Product) -> bool:
    words = [w.strip().lower() for w in (product.keywords or "").split(",") if w.strip()]
    if not words:
        return True
    title = (product.seen_title or "").lower()
    return all(w in title for w in words)


def _recent_quantity(db: Session, product_id: int) -> int:
    since = utcnow() - timedelta(hours=24)
    bought = db.scalar(select(func.coalesce(func.sum(Purchase.quantity), 0)).where(
        Purchase.product_id == product_id, Purchase.ts >= since,
        Purchase.status.in_(budget_svc.COUNTED))) or 0
    held = db.scalar(select(func.coalesce(func.sum(PurchaseRequest.quantity), 0)).where(
        PurchaseRequest.product_id == product_id,
        PurchaseRequest.status.in_(("pending", "approved", "processing")))) or 0
    return int(bought) + int(held)


def evaluate(db: Session, product: Product, exclude_request_id: int | None = None) -> tuple[dict, list, str | None]:
    """Steps 2-8: verify product, price/quantity limits, budgets, estimate, duplicate check.
    Returns (numbers, steps, reason_if_blocked)."""
    steps: list[dict] = []

    def step(name, ok, detail=""):
        steps.append({"step": name, "ok": ok, "detail": detail, "ts": utcnow().isoformat()})
        return ok

    if not step("Verify product", _keywords_ok(product),
                f"Store title: {product.seen_title or '(none)'}; keywords: {product.keywords or '(none)'}"):
        return {}, steps, "Store's product title doesn't match your keywords."
    price = product.price
    if price is None:
        step("Check price", False, "No price available")
        return {}, steps, "The store didn't report a price."
    g = ss.get(db, "budgets")
    max_price = min([p for p in (product.max_price, g.get("max_price_per_item")) if p not in (None, "")],
                    default=None)
    if not step("Check price limit", max_price is None or price <= float(max_price) + 0.005,
                f"${price:.2f} vs max {'none' if max_price is None else f'${float(max_price):.2f}'}"):
        return {}, steps, f"Price ${price:.2f} is above your max ${float(max_price):.2f}."
    qty_cap = min(int(product.max_quantity or 1), int(g.get("max_quantity_per_order") or 99))
    already = _recent_quantity(db, product.id)
    if exclude_request_id is not None:
        r = db.get(PurchaseRequest, exclude_request_id)
        if r and r.status in ("pending", "approved", "processing"):
            already -= r.quantity
    qty = max(0, min(qty_cap, int(product.max_quantity or 1) - already))
    if not step("Check quantity / duplicate orders", qty > 0,
                f"Max {product.max_quantity}, already bought or pending in last 24h: {already}"):
        return {}, steps, "You've already bought (or have pending) your max quantity of this item."
    est = budget_svc.estimate(db, price, qty)
    step("Estimate tax & shipping", True,
         f"Subtotal ${est['subtotal']:.2f} + tax ${est['tax']:.2f} + shipping ${est['shipping']:.2f} = ${est['total']:.2f}")
    reason = budget_svc.check(db, est["total"], product, exclude_request_id)
    if not step("Check spending limits", reason is None, reason or "Within all budgets"):
        return {}, steps, reason
    return {"qty": qty, **est, "unit_price": price}, steps, None


async def on_restock(product_id: int, restock_marker: str):
    """Called by the monitor when a product goes from out of stock to in stock."""
    module = None
    req_id = None
    with session_scope() as db:
        product = db.get(Product, product_id)
        if product is None:
            return
        mode = product.purchase_mode
        if mode == "monitor_only":
            return
        module = registry.get(product.retailer_key)
        cart = product.cart_url or (module.cart_link(product, product.max_quantity or 1) if module else "")
        link = cart if mode == "cart_assist" and cart else product.url
        if product.notify:
            msg = "Back in stock!"
            if mode == "cart_assist" and cart:
                msg += " Tap the link to go straight to the cart."
            notify(db, "restock", f"{product.name} is IN STOCK", msg, product=product, url=link,
                   status=product.stock_status, open_url=mode in ("open_page", "cart_assist"),
                   dedup_key=f"restock:{product.id}",
                   dedup_minutes=float(ss.get(db, "restock_alert_cooldown_minutes") or 0))
        if mode not in ("human_confirm", "auto_checkout"):
            return
        if ss.get(db, "emergency_stop"):
            activity(db, f"Emergency stop is on: no purchase started for {product.name}", "warning",
                     "purchasing", product.id, product.retailer_key)
            return
        key = f"{product.id}:{restock_marker}"
        if db.scalar(select(PurchaseRequest.id).where(PurchaseRequest.idempotency_key == key)):
            return  # already handled this restock
        nums, steps, reason = evaluate(db, product)
        req = PurchaseRequest(
            idempotency_key=key, product_id=product.id, product_name=product.name,
            retailer_key=product.retailer_key, mode=mode, quantity=nums.get("qty", 0),
            unit_price=nums.get("unit_price") or (product.price or 0), est_tax=nums.get("tax", 0),
            est_shipping=nums.get("shipping", 0), est_total=nums.get("total", 0),
            url=product.url, cart_url=cart, steps=steps)
        db.add(req)
        db.flush()
        if reason:
            req.status, req.result = "blocked", reason
            activity(db, f"Purchase skipped for {product.name}: {reason}", "warning", "purchasing",
                     product.id, product.retailer_key)
            notify(db, "purchase_failed", f"Purchase skipped: {product.name}", reason, product=product,
                   status="blocked by your limits")
            return
        can_auto = (mode == "auto_checkout" and module is not None and module.supports_checkout
                    and ss.get(db, "purchasing_enabled"))
        if not can_auto:
            why = ""
            if mode == "auto_checkout":
                why = (" (Automatic checkout isn't available: " +
                       ("purchasing switch is off" if module and module.supports_checkout
                        else f"{module.name if module else 'this store'} has no approved checkout interface") + ")")
            req.status = "pending"
            req.expires_at = utcnow() + timedelta(minutes=int(ss.get(db, "approval_minutes") or 15))
            req.steps = steps + [{"step": "Wait for your approval", "ok": True, "detail": why.strip(),
                                  "ts": utcnow().isoformat()}]
            notify(db, "approval_needed", f"Approve purchase? {product.name}",
                   f"{req.quantity} × ${req.unit_price:.2f} ≈ ${req.est_total:.2f} total.{why} "
                   f"Approve in the dashboard: {_dashboard_link('purchases')}",
                   product=product, url=cart or product.url, status="waiting for approval", open_url=False)
            return
        req.status = "processing"
        req_id = req.id
    if req_id:
        await execute_checkout(req_id)


async def execute_checkout(request_id: int):
    """Steps 5-11 for stores with an approved checkout interface."""
    with session_scope() as db:
        req = db.get(PurchaseRequest, request_id)
        product = db.get(Product, req.product_id) if req and req.product_id else None
        if not req or not product:
            return
        module = registry.get(product.retailer_key)
        creds = creds_for(product.retailer)
        if ss.get(db, "emergency_stop") or not ss.get(db, "purchasing_enabled"):
            req.status, req.result = "cancelled", "Purchasing was switched off before checkout."
            return
    steps = list(req.steps or [])
    try:
        async with httpx.AsyncClient(headers={"User-Agent": get_settings().user_agent}) as http:
            cart = await module.add_to_cart(product, req.quantity, creds, http)
            steps.append({"step": "Add to cart", "ok": True, "detail": cart, "ts": utcnow().isoformat()})
            with session_scope() as db:
                fresh = db.get(Product, product.id)
                if fresh.price is not None and fresh.price > req.unit_price + 0.005:
                    raise ValueError(f"Price rose to ${fresh.price:.2f} after approval")
            steps.append({"step": "Validate cart", "ok": True, "detail": "Price and quantity unchanged",
                          "ts": utcnow().isoformat()})
            result = await module.checkout(product, req.quantity, req.unit_price * req.quantity + 0.01, creds, http)
        steps.append({"step": "Checkout", "ok": True, "detail": f"Order {result.get('order_number')}",
                      "ts": utcnow().isoformat()})
        with session_scope() as db:
            req = db.get(PurchaseRequest, request_id)
            product = db.get(Product, product.id)
            purchase = Purchase(
                product_id=product.id, request_id=req.id, product_name=product.name,
                retailer_key=product.retailer_key, category=product.category, quantity=req.quantity,
                unit_price=req.unit_price, tax=req.est_tax, shipping=req.est_shipping,
                total_cost=round(float(result.get("total", req.unit_price * req.quantity)) + req.est_tax + req.est_shipping, 2),
                order_number=str(result.get("order_number", "")), source="auto")
            db.add(purchase)
            steps.append({"step": "Record purchase", "ok": True, "detail": "", "ts": utcnow().isoformat()})
            req.status, req.result, req.steps = "completed", f"Order {purchase.order_number}", steps
            activity(db, f"Bought {req.quantity} × {product.name} (order {purchase.order_number})", "info",
                     "purchasing", product.id, product.retailer_key)
            notify(db, "purchase_success", f"Bought {product.name}",
                   f"{req.quantity} × ${req.unit_price:.2f}, order {purchase.order_number}", product=product,
                   price=purchase.total_cost, status="ordered")
            budget_alert(db)
    except NotSupported as e:
        _fail(request_id, steps, str(e), fallback_pending=True)
    except Exception as e:  # noqa: BLE001
        _fail(request_id, steps, f"{type(e).__name__}: {e}")


def _fail(request_id, steps, reason, fallback_pending=False):
    with session_scope() as db:
        req = db.get(PurchaseRequest, request_id)
        product = db.get(Product, req.product_id) if req.product_id else None
        steps.append({"step": "Checkout", "ok": False, "detail": reason, "ts": utcnow().isoformat()})
        req.steps = steps
        if fallback_pending:
            req.status, req.result = "approved", reason + " Open the cart link to finish yourself."
        else:
            req.status, req.result = "failed", reason
        activity(db, f"Checkout failed for {req.product_name}: {reason}", "error", "purchasing",
                 req.product_id, req.retailer_key)
        notify(db, "purchase_failed", f"Checkout failed: {req.product_name}", reason, product=product,
               url=req.cart_url or req.url, status="failed")


async def approve(request_id: int) -> dict:
    """You tapped Approve. Re-checks everything; then buys (if allowed) or hands you the cart link."""
    with session_scope() as db:
        req = db.get(PurchaseRequest, request_id)
        if not req:
            return {"ok": False, "message": "Request not found"}
        if req.status != "pending":
            return {"ok": False, "message": f"This request is already {req.status}."}
        if req.expires_at and req.expires_at < utcnow():
            req.status = "expired"
            return {"ok": False, "message": "This request expired. It will come back on the next restock."}
        if ss.get(db, "emergency_stop"):
            return {"ok": False, "message": "Emergency stop is on."}
        product = db.get(Product, req.product_id) if req.product_id else None
        if product is None:
            req.status = "cancelled"
            return {"ok": False, "message": "That product was deleted."}
        nums, steps, reason = evaluate(db, product, exclude_request_id=req.id)
        if reason:
            req.status, req.result = "blocked", reason
            return {"ok": False, "message": reason}
        # claim the request atomically so a double-tap can't order twice
        res = db.execute(update(PurchaseRequest).where(PurchaseRequest.id == req.id,
                                                       PurchaseRequest.status == "pending")
                         .values(status="approved", decided_at=utcnow()))
        if res.rowcount != 1:
            return {"ok": False, "message": "Already handled."}
        req.quantity, req.unit_price, req.est_total = nums["qty"], nums["unit_price"], nums["total"]
        req.est_tax, req.est_shipping = nums["tax"], nums["shipping"]
        module = registry.get(product.retailer_key)
        auto = bool(module and module.supports_checkout and ss.get(db, "purchasing_enabled"))
        if auto:
            req.status = "processing"
        else:
            req.result = "Approved. Open the cart/product link, buy it, then tap 'I bought it'."
        cart = req.cart_url or req.url
    if auto:
        await execute_checkout(request_id)
        with session_scope() as db:
            r = db.get(PurchaseRequest, request_id)
            return {"ok": r.status == "completed", "message": r.result, "status": r.status, "open_url": ""}
    return {"ok": True, "status": "approved", "message": req.result, "open_url": cart}


def record_assisted(db: Session, req: PurchaseRequest, unit_price: float | None, quantity: int | None,
                    tax: float | None, shipping: float | None, order_number: str = "") -> Purchase:
    q = quantity or req.quantity or 1
    up = unit_price if unit_price is not None else req.unit_price
    t = tax if tax is not None else req.est_tax
    s = shipping if shipping is not None else req.est_shipping
    product = db.get(Product, req.product_id) if req.product_id else None
    p = Purchase(product_id=req.product_id, request_id=req.id, product_name=req.product_name,
                 retailer_key=req.retailer_key, category=product.category if product else "",
                 quantity=q, unit_price=up, tax=t, shipping=s, total_cost=round(up * q + t + s, 2),
                 order_number=order_number, source="assisted")
    db.add(p)
    req.status, req.result = "completed", "Recorded as bought by you"
    db.flush()
    notify(db, "purchase_success", f"Recorded purchase: {req.product_name}", f"{q} × ${up:.2f}",
           product=product, price=p.total_cost, status="ordered", retailer_key=req.retailer_key)
    budget_alert(db)
    return p


def budget_alert(db: Session):
    s = budget_svc.summary(db)
    pct = float(s.get("alert_percent") or 80)
    for period in ("daily", "weekly", "monthly", "total"):
        p = s[period]["percent"]
        if p is not None and p >= pct:
            notify(db, "budget", f"{period.title()} budget {p:.0f}% used",
                   f"Spent ${s[period]['spent']:.2f} of ${float(s[period]['limit']):.2f}.",
                   dedup_key=f"budget:{period}", dedup_minutes=12 * 60)


def emergency_stop(db: Session):
    ss.set_(db, "emergency_stop", True)
    ss.set_(db, "purchasing_enabled", False)
    n = db.execute(update(PurchaseRequest).where(PurchaseRequest.status.in_(("pending", "approved")))
                   .values(status="cancelled", result="Cancelled by emergency stop")).rowcount
    activity(db, f"EMERGENCY STOP: purchasing disabled, {n} pending request(s) cancelled", "critical", "purchasing")
    notify(db, "critical", "Emergency stop activated", f"Purchasing is off. {n} pending request(s) cancelled.",
           force=True)


def expire_requests(db: Session):
    db.execute(update(PurchaseRequest).where(PurchaseRequest.status == "pending",
                                             PurchaseRequest.expires_at < utcnow())
               .values(status="expired", result="Not approved in time"))
