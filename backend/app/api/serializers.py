from datetime import datetime

from ..models import Notification, Product, Purchase, PurchaseRequest, Retailer
from ..retailers import registry
from ..security import mask
from ..services.budget import profit


def iso(dt: datetime | None):
    return dt.isoformat() + "Z" if dt else None


def _watch(p: Product) -> str:
    mod = registry.get(p.retailer_key)
    if mod is None:
        return "manual"
    if mod.method == "manual" or (mod.optional_page_check and not (p.retailer and p.retailer.page_checks_allowed)):
        return "manual"
    return "auto"


def product(p: Product) -> dict:
    return {"watch": _watch(p),
        "id": p.id, "name": p.name, "retailer_key": p.retailer_key,
        "retailer_name": p.retailer.name if p.retailer else p.retailer_key,
        "url": p.url, "sku": p.sku, "upc": p.upc, "keywords": p.keywords, "image_url": p.image_url,
        "category": p.category, "language": p.language, "msrp": p.msrp, "max_price": p.max_price,
        "max_quantity": p.max_quantity, "priority": p.priority, "interval_seconds": p.interval_seconds,
        "notify": p.notify, "notify_price_change": p.notify_price_change, "purchase_mode": p.purchase_mode,
        "budget": p.budget, "enabled": p.enabled, "notes": p.notes, "price": p.price, "in_stock": p.in_stock,
        "stock_status": p.stock_status, "seen_title": p.seen_title, "cart_url": p.cart_url,
        "last_checked_at": iso(p.last_checked_at), "last_success_at": iso(p.last_success_at),
        "next_check_at": iso(p.next_check_at), "last_restock_at": iso(p.last_restock_at),
        "consecutive_errors": p.consecutive_errors, "last_error": p.last_error, "check_count": p.check_count,
        "created_at": iso(p.created_at),
    }


def retailer(r: Retailer, product_count: int = 0) -> dict:
    mod = registry.get(r.key)
    info = mod.info() if mod else {"method": "missing", "credential_fields": []}
    creds = {}
    for f in info.get("credential_fields", []):
        v = (r.credentials_enc or {}).get(f["name"], "")
        creds[f["name"]] = mask(v) if f["secret"] else v
    configured = all((r.credentials_enc or {}).get(f["name"]) for f in info.get("credential_fields", [])
                     if f["name"] != "publisher_id")
    status = r.status if r.enabled else "disabled"
    if r.enabled and info.get("credential_fields") and not configured:
        status = "needs_setup"
    is_manual = info.get("method") == "manual" or (info.get("optional_page_check") and not r.page_checks_allowed)
    if r.enabled and is_manual:
        status = "manual"
    return {
        "key": r.key, "name": r.name, "enabled": r.enabled, "status": status,
        "request_gap_seconds": r.request_gap_seconds, "min_interval_seconds": r.min_interval_seconds,
        "last_success_at": iso(r.last_success_at), "last_error_at": iso(r.last_error_at),
        "last_error": r.last_error, "error_count": r.error_count, "consecutive_errors": r.consecutive_errors,
        "cooldown_until": iso(r.cooldown_until), "products": product_count, "credentials": creds,
        "configured": configured, "page_checks_allowed": r.page_checks_allowed, "manual": bool(is_manual), **{k: v for k, v in info.items() if k not in ("key", "name")},
    }


def notification(n: Notification) -> dict:
    return {"id": n.id, "ts": iso(n.ts), "event": n.event, "title": n.title, "message": n.message,
            "product_id": n.product_id, "retailer_key": n.retailer_key, "price": n.price, "url": n.url,
            "status": n.status, "open_url": n.open_url, "channels": n.channels}


def request(r: PurchaseRequest) -> dict:
    return {"id": r.id, "product_id": r.product_id, "product_name": r.product_name,
            "retailer_key": r.retailer_key, "created_at": iso(r.created_at), "expires_at": iso(r.expires_at),
            "mode": r.mode, "status": r.status, "quantity": r.quantity, "unit_price": r.unit_price,
            "est_tax": r.est_tax, "est_shipping": r.est_shipping, "est_total": r.est_total, "url": r.url,
            "cart_url": r.cart_url, "steps": r.steps, "result": r.result, "decided_at": iso(r.decided_at)}


def purchase(p: Purchase) -> dict:
    return {"id": p.id, "product_id": p.product_id, "request_id": p.request_id, "product_name": p.product_name,
            "retailer_key": p.retailer_key, "category": p.category, "ts": iso(p.ts), "quantity": p.quantity,
            "unit_price": p.unit_price, "tax": p.tax, "shipping": p.shipping, "total_cost": p.total_cost,
            "order_number": p.order_number, "status": p.status, "source": p.source,
            "est_resale_price": p.est_resale_price, "marketplace_fee_pct": p.marketplace_fee_pct,
            "qty_sold": p.qty_sold, "sale_revenue": p.sale_revenue, "notes": p.notes, **profit(p)}
