import os
from datetime import timedelta
import shutil
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user
from ..models import (
    ActivityLog, Notification, PriceHistory, Product, Purchase, PurchaseRequest, Retailer, StockHistory, utcnow,
)
from ..services import budget as budget_svc
from ..services import purchasing
from ..services import settings_store as ss
from ..services.logs import activity
from ..services.notifications import notify
from . import serializers as S

public = APIRouter(tags=["health"])
router = APIRouter(prefix="/api", tags=["system"], dependencies=[Depends(current_user)])
STARTED = time.time()


def worker_state(db: Session) -> dict:
    hb = ss.heartbeat(db)
    age = (utcnow() - hb).total_seconds() if hb else None
    return {"last_heartbeat": S.iso(hb), "seconds_ago": None if age is None else int(age),
            "ok": age is not None and age < 90}


@public.get("/api/health")
def health(db: Session = Depends(get_db)):
    """Used by Docker and uptime monitors. Shows no private data."""
    try:
        db.execute(text("select 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    w = worker_state(db) if db_ok else {"ok": False}
    ok = db_ok and w["ok"]
    return {"status": "ok" if ok else "degraded", "database": db_ok, "worker": w["ok"]}


def server_health() -> dict:
    out = {"uptime_seconds": int(time.time() - STARTED)}
    try:
        out["load_1m"], out["load_5m"], out["load_15m"] = [round(x, 2) for x in os.getloadavg()]
        out["cpus"] = os.cpu_count()
    except OSError:
        pass
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":", 1)
                mem[k] = int(v.strip().split()[0]) * 1024
        out["memory_total"] = mem.get("MemTotal")
        out["memory_used"] = mem.get("MemTotal", 0) - mem.get("MemAvailable", 0)
    except (OSError, ValueError):
        pass
    du = shutil.disk_usage("/")
    out["disk_total"], out["disk_used"] = du.total, du.used
    return out


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    count = lambda q: db.scalar(select(func.count()).select_from(q.subquery())) or 0  # noqa: E731
    day_ago = utcnow() - timedelta(hours=24)
    products = db.scalars(select(Product)).unique().all()
    retailers = db.scalars(select(Retailer)).all()
    enabled_retailers = {r.key for r in retailers if r.enabled}
    active = [p for p in products if p.enabled and p.retailer_key in enabled_retailers]
    recent_restocks = db.execute(
        select(StockHistory, Product.name, Product.retailer_key).join(Product)
        .where(StockHistory.is_restock.is_(True)).order_by(StockHistory.ts.desc()).limit(8)).all()
    errors_24h = count(select(ActivityLog.id).where(ActivityLog.level.in_(("error", "critical", "warning")),
                                                    ActivityLog.ts >= utcnow() - timedelta(hours=24)))
    return {
        "status": {
            "monitoring_paused": ss.get(db, "monitoring_paused"),
            "purchasing_enabled": ss.get(db, "purchasing_enabled"),
            "emergency_stop": ss.get(db, "emergency_stop"),
            "worker": worker_state(db),
        },
        "counts": {
            "products": len(products),
            "active_tasks": len(active),
            "in_stock": sum(1 for p in products if p.in_stock),
            "restocks_total": count(select(StockHistory.id).where(StockHistory.is_restock.is_(True))),
            "restocks_24h": count(select(StockHistory.id).where(StockHistory.is_restock.is_(True),
                                                                   StockHistory.ts >= day_ago)),
            "purchases": count(select(Purchase.id).where(Purchase.status.in_(budget_svc.COUNTED))),
            "pending_approvals": count(select(PurchaseRequest.id).where(PurchaseRequest.status == "pending")),
            "errors_24h": errors_24h,
            "products_with_errors": sum(1 for p in products if p.consecutive_errors),
            "retailers_enabled": len(enabled_retailers),
        },
        "spending": budget_svc.summary(db),
        "in_stock_now": [S.product(p) for p in products if p.in_stock][:12],
        "recent_restocks": [{"ts": S.iso(s.ts), "product_id": s.product_id, "name": n, "retailer_key": rk,
                             "price": s.price} for s, n, rk in recent_restocks],
        "server": server_health(),
    }


@router.get("/settings")
def get_settings_(db: Session = Depends(get_db)):
    return ss.public_view(db)


@router.put("/settings")
def put_settings(body: dict, db: Session = Depends(get_db)):
    if body.get("purchasing_enabled") and ss.get(db, "emergency_stop") and body.get("emergency_stop") is not False:
        raise HTTPException(400, "Turn off the emergency stop first.")
    ss.update_from_client(db, body)
    activity(db, "Settings updated: " + ", ".join(sorted(body.keys())), "info", "dashboard")
    db.commit()
    return ss.public_view(db)


@router.post("/settings/test-notification")
def test_notification(db: Session = Depends(get_db)):
    n = notify(db, "test", "Test alert from your restock monitor",
               "If you can see this, alerts are working!", price=49.99, url="https://example.com",
               status="test", retailer_key="demo", force=True)
    db.commit()
    return {"ok": True, "channels": n.channels if n else {}}


@router.post("/system/emergency-stop")
def emergency_stop(db: Session = Depends(get_db)):
    purchasing.emergency_stop(db)
    db.commit()
    return ss.public_view(db)


@router.post("/system/clear-emergency-stop")
def clear_stop(db: Session = Depends(get_db)):
    ss.set_(db, "emergency_stop", False)
    activity(db, "Emergency stop cleared (purchasing stays OFF until you turn it on)", "warning", "dashboard")
    db.commit()
    return ss.public_view(db)


@router.post("/system/pause-monitoring")
def pause_all(paused: bool = True, db: Session = Depends(get_db)):
    ss.set_(db, "monitoring_paused", paused)
    activity(db, "Monitoring paused" if paused else "Monitoring resumed", "info", "dashboard")
    db.commit()
    return ss.public_view(db)


@router.get("/system/health")
def system_health(db: Session = Depends(get_db)):
    return {"worker": worker_state(db), "server": server_health()}


# ---------- history ----------
@router.get("/history/restocks")
def restocks(limit: int = 200, db: Session = Depends(get_db)):
    rows = db.execute(select(StockHistory, Product.name, Product.retailer_key).join(Product)
                      .order_by(StockHistory.ts.desc()).limit(min(limit, 1000))).all()
    return [{"ts": S.iso(s.ts), "product_id": s.product_id, "name": n, "retailer_key": rk, "in_stock": s.in_stock,
             "status": s.status, "price": s.price, "is_restock": s.is_restock} for s, n, rk in rows]


@router.get("/history/prices")
def prices(limit: int = 300, product_id: int | None = None, db: Session = Depends(get_db)):
    q = (select(PriceHistory, Product.name, Product.retailer_key).join(Product)
         .order_by(PriceHistory.ts.desc()).limit(min(limit, 2000)))
    if product_id:
        q = q.where(PriceHistory.product_id == product_id)
    return [{"ts": S.iso(p.ts), "product_id": p.product_id, "name": n, "retailer_key": rk, "price": p.price,
             "old_price": p.old_price} for p, n, rk in db.execute(q).all()]


@router.get("/notifications")
def notifications(after_id: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    q = select(Notification).order_by(Notification.id.desc()).limit(min(limit, 500))
    if after_id:
        q = select(Notification).where(Notification.id > after_id).order_by(Notification.id.asc()).limit(50)
    return [S.notification(n) for n in db.scalars(q)]


@router.get("/logs")
def logs(level: str = "", limit: int = 300, db: Session = Depends(get_db)):
    q = select(ActivityLog).order_by(ActivityLog.id.desc()).limit(min(limit, 2000))
    if level:
        q = q.where(ActivityLog.level == level)
    return [{"id": a.id, "ts": S.iso(a.ts), "level": a.level, "source": a.source, "message": a.message,
             "product_id": a.product_id, "retailer_key": a.retailer_key} for a in db.scalars(q)]
