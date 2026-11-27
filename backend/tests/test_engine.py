import asyncio

import httpx
import pytest

from app.db import session_scope
from app.models import Notification, Product, Purchase, PurchaseRequest, Retailer, StockHistory
from app.retailers import registry
from app.retailers.base import BlockedError, CheckResult, TransientError
from app.services import settings_store as ss
from app.worker.engine import Engine


class Scripted:
    """Replace the demo module's check() with a scripted sequence of results."""

    def __init__(self, seq):
        self.seq = list(seq)
        self.calls = 0

    async def __call__(self, product, creds, http):
        self.calls += 1
        item = self.seq.pop(0) if len(self.seq) > 1 else self.seq[0]
        if isinstance(item, Exception):
            raise item
        return item


def make_product(**kw):
    with session_scope() as db:
        p = Product(name=kw.pop("name", "Engine ETB"), retailer_key="demo", msrp=49.99, interval_seconds=5,
                    url="https://example.com/p", **kw)
        db.add(p)
        db.flush()
        return p.id


def run(engine, pid):
    async def go():
        engine.http = httpx.AsyncClient()
        engine.inflight.add(pid)
        await engine.run_check(pid)
        await engine.http.aclose()
    asyncio.run(go())


@pytest.fixture
def engine(client, monkeypatch):
    e = Engine(concurrency=2)
    monkeypatch.setattr("app.worker.engine.RETRIES", 2)

    async def nosleep(*_):
        return None
    monkeypatch.setattr("app.worker.engine.asyncio.sleep", nosleep)
    with session_scope() as db:
        r = db.get(Retailer, "demo")
        r.request_gap_seconds, r.enabled, r.cooldown_until, r.cooldown_level = 0.2, True, None, 0
        ss.set_(db, "emergency_stop", False)
        ss.set_(db, "purchasing_enabled", False)
    return e


OOS = CheckResult(in_stock=False, status="out_of_stock", price=49.99, title="Engine ETB")
INS = CheckResult(in_stock=True, status="in_stock", price=49.99, title="Engine ETB")


def test_restock_detected_once_and_alert_deduped(engine, monkeypatch):
    pid = make_product(purchase_mode="alert")
    script = Scripted([OOS, INS, INS, OOS, INS])
    monkeypatch.setattr(registry.get("demo"), "check", script)
    for _ in range(5):
        run(engine, pid)
    with session_scope() as db:
        restocks = db.query(StockHistory).filter_by(product_id=pid, is_restock=True).count()
        alerts = db.query(Notification).filter_by(product_id=pid, event="restock").count()
    assert restocks == 2      # two OOS -> IS transitions
    assert alerts == 1        # second one is inside the 10-minute cooldown


def test_price_change_recorded(engine, monkeypatch):
    pid = make_product(purchase_mode="alert", name="Price ETB")
    cheaper = CheckResult(in_stock=False, status="out_of_stock", price=39.99, title="Price ETB")
    monkeypatch.setattr(registry.get("demo"), "check", Scripted([OOS, cheaper]))
    run(engine, pid)
    run(engine, pid)
    with session_scope() as db:
        n = db.query(Notification).filter_by(product_id=pid, event="price_change").one()
        assert "39.99" in n.message


def test_human_confirm_flow(engine, client, monkeypatch):
    pid = make_product(purchase_mode="human_confirm", max_price=60, max_quantity=2, name="Confirm ETB")
    monkeypatch.setattr(registry.get("demo"), "check", Scripted([OOS, INS]))
    run(engine, pid)
    run(engine, pid)
    reqs = [r for r in client.get("/api/purchase-requests").json() if r["product_id"] == pid]
    assert len(reqs) == 1 and reqs[0]["status"] == "pending" and reqs[0]["quantity"] == 2
    # purchasing switch off -> approval hands back the cart link instead of buying
    res = client.post(f"/api/purchase-requests/{reqs[0]['id']}/approve").json()
    assert res["ok"] and res["status"] == "approved" and res["open_url"]
    # double tap does nothing
    assert client.post(f"/api/purchase-requests/{reqs[0]['id']}/approve").json()["ok"] is False
    bought = client.post(f"/api/purchase-requests/{reqs[0]['id']}/bought", json={"order_number": "A1"}).json()
    assert bought["source"] == "assisted" and bought["quantity"] == 2


def test_auto_checkout_with_switch_on(engine, monkeypatch):
    pid = make_product(purchase_mode="auto_checkout", max_price=60, name="Auto ETB")
    with session_scope() as db:
        ss.set_(db, "purchasing_enabled", True)
        db.get(Product, pid).price = 49.99
    monkeypatch.setattr(registry.get("demo"), "check", Scripted([OOS, INS]))
    run(engine, pid)
    run(engine, pid)
    with session_scope() as db:
        req = db.query(PurchaseRequest).filter_by(product_id=pid).one()
        assert req.status == "completed", req.result
        assert db.query(Purchase).filter_by(product_id=pid, source="auto").count() == 1


def test_price_over_max_blocks_purchase(engine, monkeypatch):
    pid = make_product(purchase_mode="auto_checkout", max_price=40, name="Pricey ETB")
    with session_scope() as db:
        ss.set_(db, "purchasing_enabled", True)
    monkeypatch.setattr(registry.get("demo"), "check", Scripted([OOS, INS]))
    run(engine, pid)
    run(engine, pid)
    with session_scope() as db:
        req = db.query(PurchaseRequest).filter_by(product_id=pid).one()
        assert req.status == "blocked" and "above your max" in req.result
        assert db.query(Purchase).filter_by(product_id=pid).count() == 0


def test_budget_blocks_purchase(engine, monkeypatch):
    pid = make_product(purchase_mode="auto_checkout", max_price=60, name="Budget ETB")
    with session_scope() as db:
        ss.set_(db, "purchasing_enabled", True)
        ss.update_from_client(db, {"budgets": {"total": 1}})
    monkeypatch.setattr(registry.get("demo"), "check", Scripted([OOS, INS]))
    try:
        run(engine, pid)
        run(engine, pid)
        with session_scope() as db:
            req = db.query(PurchaseRequest).filter_by(product_id=pid).one()
            assert req.status == "blocked" and "budget" in req.result
    finally:
        with session_scope() as db:
            ss.update_from_client(db, {"budgets": {"total": None}})


def test_emergency_stop_prevents_purchase(engine, client, monkeypatch):
    pid = make_product(purchase_mode="auto_checkout", max_price=60, name="Stop ETB")
    client.post("/api/system/emergency-stop")
    monkeypatch.setattr(registry.get("demo"), "check", Scripted([OOS, INS]))
    run(engine, pid)
    run(engine, pid)
    with session_scope() as db:
        assert db.query(PurchaseRequest).filter_by(product_id=pid).count() == 0
        assert ss.get(db, "purchasing_enabled") is False
    client.post("/api/system/clear-emergency-stop")


def test_transient_errors_retry_then_succeed(engine, monkeypatch):
    pid = make_product(purchase_mode="monitor_only", name="Flaky ETB")
    script = Scripted([TransientError("500"), OOS])
    monkeypatch.setattr(registry.get("demo"), "check", script)
    run(engine, pid)
    assert script.calls == 2
    with session_scope() as db:
        assert db.get(Product, pid).consecutive_errors == 0


def test_blocked_store_backs_off(engine, monkeypatch):
    pid = make_product(purchase_mode="monitor_only", name="Blocked ETB")
    script = Scripted([BlockedError("HTTP 403")])
    monkeypatch.setattr(registry.get("demo"), "check", script)
    run(engine, pid)
    assert script.calls == 1  # never retried
    with session_scope() as db:
        r = db.get(Retailer, "demo")
        assert r.status == "blocked" and r.cooldown_until is not None
        assert pid not in engine.due_products()
        r.cooldown_until, r.status = None, "ok"


def test_crashing_module_does_not_kill_engine(engine, monkeypatch):
    pid = make_product(purchase_mode="monitor_only", name="Buggy ETB")
    monkeypatch.setattr(registry.get("demo"), "check", Scripted([ZeroDivisionError("boom")]))
    run(engine, pid)
    with session_scope() as db:
        assert db.get(Product, pid).consecutive_errors == 1


def test_paused_monitoring_checks_nothing(engine):
    make_product(name="Paused ETB")
    with session_scope() as db:
        ss.set_(db, "monitoring_paused", True)
    assert engine.due_products() == []
    with session_scope() as db:
        ss.set_(db, "monitoring_paused", False)
    assert engine.due_products()


def test_page_check_stores_need_opt_in(engine):
    with session_scope() as db:
        p = Product(name="Target ETB", retailer_key="target", url="https://www.target.com/p/x", interval_seconds=60)
        db.add(p)
        db.flush()
        pid = p.id
        r = db.get(Retailer, "target")
        r.enabled = True
        assert r.page_checks_allowed is False
    assert pid not in engine.due_products(500)
    with session_scope() as db:
        db.get(Retailer, "target").page_checks_allowed = True
    assert pid in engine.due_products(500)
    with session_scope() as db:
        db.get(Retailer, "target").page_checks_allowed = False
        db.delete(db.get(Product, pid))
