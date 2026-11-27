"""The monitoring engine: checks every enabled product on its own schedule, forever.

- High-priority products are checked first.
- Each store gets a minimum gap between requests (rate limiting / politeness).
- Temporary failures are retried with backoff; if a store refuses us we back off for a long time.
- Alerts only fire on changes (in stock <-> out of stock, price moves), so no duplicates.
- If anything crashes, the supervisor restarts the loop; Docker restarts the whole process.
"""
import asyncio
import logging
import random
import signal
import time
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from sqlalchemy import case, or_, select

from ..config import get_settings
from ..db import init_db, session_scope
from ..models import PRIORITIES, PriceHistory, Product, Retailer, StockHistory, utcnow
from ..retailers import registry
from ..retailers.base import BlockedError, ConfigError, NotSupported, RetailerError
from ..services import purchasing
from ..services import settings_store as ss
from ..services.logs import activity
from ..services.notifications import notify
from ..services.retailer_sync import seed_demo, sync_retailers

log = logging.getLogger("pokebot.worker")
RETRIES = 3


def effective_interval(p: Product, r: Retailer) -> float:
    base = max(int(p.interval_seconds or 60), int(r.min_interval_seconds or 0), 5)
    # spread checks out a little so they don't all fire in the same second
    return base * random.uniform(0.95, 1.08)


class Engine:
    def __init__(self, concurrency: int | None = None):
        self.settings = get_settings()
        self.sem = asyncio.Semaphore(concurrency or self.settings.worker_concurrency)
        self.inflight: set[int] = set()
        self.next_slot: dict[str, float] = {}
        self.slot_locks: dict[str, asyncio.Lock] = {}
        self.stopping = False
        self.last_housekeeping = 0.0
        self.last_ping = 0.0
        self.last_prune = 0.0
        self.http: httpx.AsyncClient | None = None

    # ---------- scheduling ----------
    def due_products(self, limit: int = 50) -> list[int]:
        now = utcnow()
        prio = case({k: v for k, v in PRIORITIES.items()}, value=Product.priority, else_=2)
        with session_scope() as db:
            if ss.get(db, "monitoring_paused"):
                return []
            allowed = {r.key for r in db.scalars(select(Retailer).where(Retailer.page_checks_allowed.is_(True)))}
            manual = [k for k, m in registry.all_modules().items()
                      if m.method == "manual" or (m.optional_page_check and k not in allowed)]
            q = (select(Product.id).join(Retailer, Product.retailer_key == Retailer.key)
                 .where(Product.enabled.is_(True), Retailer.enabled.is_(True),
                        or_(Product.next_check_at.is_(None), Product.next_check_at <= now),
                        or_(Retailer.cooldown_until.is_(None), Retailer.cooldown_until <= now),
                        Retailer.key.not_in(manual or ["-"]))
                 .order_by(prio.desc(), Product.next_check_at.asc().nulls_first()).limit(limit))
            return [i for i in db.scalars(q) if i not in self.inflight]

    async def wait_for_slot(self, retailer_key: str, gap: float):
        lock = self.slot_locks.setdefault(retailer_key, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            wait = self.next_slot.get(retailer_key, 0) - now
            if wait > 0:
                await asyncio.sleep(wait)
            self.next_slot[retailer_key] = time.monotonic() + max(gap, 0.1)

    # ---------- one check ----------
    async def run_check(self, pid: int):
        try:
            async with self.sem:
                with session_scope() as db:
                    p = db.get(Product, pid)
                    if p is None or not p.enabled:
                        return
                    r = p.retailer
                    module = registry.get(r.key)
                    creds = purchasing.creds_for(r)
                    gap = r.request_gap_seconds
                if module is None:
                    await asyncio.to_thread(self.record_error, pid, ConfigError("No module for this retailer"))
                    return
                err: Exception | None = None
                for attempt in range(RETRIES):
                    await self.wait_for_slot(r.key, gap)
                    try:
                        res = await asyncio.wait_for(module.check(p, creds, self.http), timeout=45)
                        restocked, marker = await asyncio.to_thread(self.record_success, pid, res)
                        if restocked:
                            await purchasing.on_restock(pid, marker)
                        return
                    except asyncio.TimeoutError:
                        err = RetailerError("Check timed out")
                        err.retryable = True
                    except RetailerError as e:
                        err = e
                    except Exception as e:  # noqa: BLE001 - a buggy module must not kill the engine
                        err = e
                        log.exception("Unexpected error checking product %s", pid)
                    if not getattr(err, "retryable", False):
                        break
                    await asyncio.sleep(2 ** (attempt + 1))
                await asyncio.to_thread(self.record_error, pid, err)
        except Exception:  # noqa: BLE001
            log.exception("check task crashed for product %s (will be retried next cycle)", pid)
            try:
                with session_scope() as db:
                    p = db.get(Product, pid)
                    if p:
                        p.next_check_at = utcnow() + timedelta(seconds=60)
            except Exception:  # noqa: BLE001
                pass
        finally:
            self.inflight.discard(pid)

    def record_success(self, pid: int, res) -> tuple[bool, str]:
        with session_scope() as db:
            p = db.get(Product, pid)
            if p is None:
                return False, ""
            r = p.retailer
            now = utcnow()
            prev_in, prev_price, prev_status = p.in_stock, p.price, p.stock_status
            restocked = bool(res.in_stock) and prev_in is not True
            p.in_stock, p.stock_status = res.in_stock, res.status or "unknown"
            if res.title:
                p.seen_title = res.title[:500]
            if res.image_url and not p.image_url:
                p.image_url = res.image_url
            if res.msrp and not p.msrp:
                p.msrp = res.msrp
            if res.cart_url:
                p.cart_url = res.cart_url
            if res.url and not p.url:
                p.url = res.url
            if res.price is not None:
                p.price = float(res.price)
            if prev_in != p.in_stock or prev_status != p.stock_status:
                db.add(StockHistory(product_id=p.id, in_stock=p.in_stock, status=p.stock_status,
                                    price=p.price, is_restock=restocked))
            if restocked:
                p.last_restock_at = now
                activity(db, f"RESTOCK: {p.name} at {r.name} ${p.price or 0:.2f}", "info", "monitor",
                         p.id, r.key)
            if res.price is not None:
                if prev_price is None:
                    db.add(PriceHistory(product_id=p.id, price=p.price, old_price=None))
                elif abs(p.price - prev_price) > 0.004:
                    db.add(PriceHistory(product_id=p.id, price=p.price, old_price=prev_price))
                    min_pct = float(ss.get(db, "price_change_min_percent") or 0)
                    pct = abs(p.price - prev_price) / prev_price * 100 if prev_price else 100
                    if p.notify and p.notify_price_change and pct >= min_pct and not restocked:
                        direction = "dropped" if p.price < prev_price else "rose"
                        notify(db, "price_change", f"{p.name} price {direction}",
                               f"${prev_price:.2f} → ${p.price:.2f}", product=p,
                               status=p.stock_status, dedup_key=f"price:{p.id}:{p.price:.2f}",
                               dedup_minutes=60)
            if p.consecutive_errors >= 3:
                activity(db, f"{p.name}: checks working again", "info", "monitor", p.id, r.key)
            p.consecutive_errors, p.last_error = 0, ""
            p.last_checked_at = p.last_success_at = now
            p.check_count += 1
            p.next_check_at = now + timedelta(seconds=effective_interval(p, r))
            r.status, r.last_success_at, r.consecutive_errors, r.cooldown_level = "ok", now, 0, 0
            return restocked, now.isoformat()

    def record_error(self, pid: int, err: Exception | None):
        msg = str(err) or type(err).__name__
        with session_scope() as db:
            p = db.get(Product, pid)
            if p is None:
                return
            r = p.retailer
            now = utcnow()
            p.consecutive_errors += 1
            p.last_error = msg[:1000]
            p.last_checked_at = now
            interval = effective_interval(p, r)
            if isinstance(err, NotSupported):
                p.stock_status = "manual"
                p.next_check_at = now + timedelta(days=1)
                return
            r.error_count += 1
            r.consecutive_errors += 1
            r.last_error, r.last_error_at = msg[:1000], now
            if isinstance(err, BlockedError):
                r.cooldown_level += 1
                secs = err.retry_after or min(30 * 60 * 2 ** (r.cooldown_level - 1), 6 * 3600)
                r.cooldown_until = now + timedelta(seconds=secs)
                r.status = "blocked"
                p.next_check_at = r.cooldown_until
                activity(db, f"{r.name}: {msg} Pausing this store for {int(secs // 60)} min.", "warning",
                         "monitor", p.id, r.key)
                notify(db, "monitor_failure", f"{r.name} is refusing checks", f"{msg} Pausing for "
                       f"{int(secs // 60)} minutes. Nothing will try to get around this.",
                       retailer_key=r.key, status="paused", dedup_key=f"blocked:{r.key}", dedup_minutes=6 * 60)
                return
            if isinstance(err, ConfigError):
                r.status = "error"
                p.stock_status = "error"
                p.next_check_at = now + timedelta(seconds=max(interval, 15 * 60))
            else:
                r.status = "error"
                p.next_check_at = now + timedelta(seconds=min(interval * 2 ** min(p.consecutive_errors - 1, 4), 1800))
            activity(db, f"Check failed for {p.name}: {msg}", "warning", "monitor", p.id, r.key)
            if p.consecutive_errors == 3 or isinstance(err, ConfigError) and p.consecutive_errors == 1:
                notify(db, "monitor_failure", f"Can't check {p.name}", msg, product=p, status="error",
                       dedup_key=f"fail:{p.id}", dedup_minutes=6 * 60)

    # ---------- housekeeping ----------
    async def housekeeping(self):
        now_m = time.monotonic()
        if now_m - self.last_housekeeping < 15:
            return
        self.last_housekeeping = now_m

        def work():
            with session_scope() as db:
                ss.set_(db, "worker_heartbeat", utcnow().isoformat())
                purchasing.expire_requests(db)
                for r in db.scalars(select(Retailer).where(Retailer.status == "blocked",
                                                           Retailer.cooldown_until <= utcnow())):
                    r.status = "idle"
                if time.monotonic() - self.last_prune > 24 * 3600:
                    self.last_prune = time.monotonic()
                    self.prune(db)
            try:
                Path(self.settings.heartbeat_file).write_text(str(time.time()))
            except OSError:
                pass

        await asyncio.to_thread(work)
        if self.settings.healthchecks_ping_url and now_m - self.last_ping > 60:
            self.last_ping = now_m
            try:
                await self.http.get(self.settings.healthchecks_ping_url, timeout=10)
            except httpx.HTTPError:
                log.warning("healthchecks ping failed")

    def prune(self, db):
        from ..models import ActivityLog, AlertDedup, Notification
        cutoff = utcnow() - timedelta(days=90)
        db.query(ActivityLog).filter(ActivityLog.ts < cutoff).delete()
        db.query(Notification).filter(Notification.ts < cutoff).delete()
        db.query(AlertDedup).filter(AlertDedup.last_sent_at < cutoff).delete()

    # ---------- main loop ----------
    async def loop_once(self):
        await self.housekeeping()
        for pid in await asyncio.to_thread(self.due_products):
            self.inflight.add(pid)
            asyncio.create_task(self.run_check(pid))

    async def run(self):
        self.http = httpx.AsyncClient(headers={"User-Agent": self.settings.user_agent,
                                               "Accept-Language": "en-US,en;q=0.9"})
        self.startup()
        backoff = 1
        while not self.stopping:
            try:
                await self.loop_once()
                backoff = 1
                await asyncio.sleep(1)
            except Exception as e:  # noqa: BLE001 - supervisor: log, alert, restart loop
                log.exception("Engine loop crashed; restarting in %ss", backoff)
                try:
                    with session_scope() as db:
                        activity(db, f"Monitor loop crashed and restarted: {e}", "critical", "worker")
                        notify(db, "critical", "Monitor loop crashed (auto-restarted)", str(e)[:500],
                               dedup_key="engine-crash", dedup_minutes=15)
                except Exception:  # noqa: BLE001
                    pass
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 60)
        await self.http.aclose()

    def startup(self):
        init_db()
        with session_scope() as db:
            sync_retailers(db)
            if self.settings.demo_mode:
                seed_demo(db)
            hb = ss.heartbeat(db)
            if hb and utcnow() - hb > timedelta(minutes=5):
                mins = int((utcnow() - hb).total_seconds() // 60)
                notify(db, "downtime", "Monitor is back online", f"It was down for about {mins} minutes.",
                       status="recovered")
            activity(db, "Monitor started", "info", "worker")
            ss.set_(db, "worker_heartbeat", utcnow().isoformat())


def start_watchdog(engine: "Engine", limit: int = 180):
    """If the main loop freezes (not just crashes), exit so Docker restarts us fresh."""
    import os
    import threading

    def watch():
        while not engine.stopping:
            time.sleep(15)
            if engine.last_housekeeping and time.monotonic() - engine.last_housekeeping > limit:
                log.critical("Engine loop frozen for %ss; exiting so Docker restarts it", limit)
                os._exit(1)
    threading.Thread(target=watch, daemon=True).start()


def main():
    logging.basicConfig(level=get_settings().log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    engine = Engine()
    start_watchdog(engine)
    loop = asyncio.new_event_loop()

    def stop(*_):
        engine.stopping = True
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop)
        except NotImplementedError:
            pass
    loop.run_until_complete(engine.run())


if __name__ == "__main__":
    main()
