"""Sends alerts to Discord, Telegram and email, and stores them so the dashboard can show
phone/desktop pop-ups with sound."""
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AlertDedup, Notification, Product, utcnow
from ..security import redact
from . import settings_store as ss
from .logs import activity
from .timeutil import local_str

EVENT_STYLE = {
    "restock": ("🟢", 0x22C55E, "RESTOCK"),
    "price_change": ("💲", 0x3B82F6, "PRICE CHANGE"),
    "cart": ("🛒", 0xA855F7, "CART READY"),
    "approval_needed": ("✋", 0xF59E0B, "APPROVAL NEEDED"),
    "purchase_success": ("✅", 0x16A34A, "PURCHASED"),
    "purchase_failed": ("❌", 0xEF4444, "PURCHASE FAILED"),
    "monitor_failure": ("⚠️", 0xF97316, "MONITOR PROBLEM"),
    "downtime": ("🔴", 0xDC2626, "DOWNTIME"),
    "critical": ("🚨", 0xB91C1C, "CRITICAL"),
    "budget": ("💰", 0xEAB308, "BUDGET"),
    "test": ("🧪", 0x64748B, "TEST"),
}


def _dedup_ok(db: Session, key: str, minutes: float) -> bool:
    row = db.get(AlertDedup, key)
    now = utcnow()
    if row and now - row.last_sent_at < timedelta(minutes=minutes):
        return False
    if row:
        row.last_sent_at = now
    else:
        db.add(AlertDedup(key=key, last_sent_at=now))
    db.flush()
    return True


def notify(db: Session, event: str, title: str, message: str = "", product: Product | None = None,
           price: float | None = None, url: str = "", status: str = "", open_url: bool = False,
           dedup_key: str | None = None, dedup_minutes: float = 0, retailer_key: str = "",
           force: bool = False) -> Notification | None:
    cfg = ss.get(db, "notifications")
    if not force and not cfg.get("events", {}).get(event, True):
        return None
    if dedup_key and not _dedup_ok(db, dedup_key, dedup_minutes):
        return None
    if product is not None:
        retailer_key = retailer_key or product.retailer_key
        url = url or product.url
        price = price if price is not None else product.price
    n = Notification(event=event, title=redact(title)[:300], message=redact(message), price=price,
                     product_id=product.id if product else None, retailer_key=retailer_key,
                     url=url, status=status, open_url=open_url, channels={})
    db.add(n)
    db.flush()
    tzname = ss.get(db, "timezone")
    store = product.retailer.name if product is not None and product.retailer else retailer_key
    payload = {
        "event": event, "title": n.title, "message": n.message, "store": store, "price": price,
        "url": url, "status": status, "time": local_str(n.ts, tzname),
        "product": product.name if product else "", "image": product.image_url if product else "",
        "dashboard": get_settings().app_base_url,
    }
    results = {}
    for channel, sender in (("discord", _discord), ("telegram", _telegram), ("email", _email)):
        ch = cfg.get(channel, {})
        if not ch.get("enabled"):
            continue
        try:
            sender(db, ch, payload)
            results[channel] = "sent"
        except Exception as e:  # noqa: BLE001 - one channel failing must not stop the others
            results[channel] = "error: " + redact(str(e))[:200]
            activity(db, f"{channel} notification failed: {e}", "warning", "notifications")
    n.channels = results
    db.flush()
    return n


def _fields(p: dict) -> list[tuple[str, str]]:
    out = []
    if p["product"]:
        out.append(("Product", p["product"]))
    if p["store"]:
        out.append(("Store", p["store"]))
    if p["price"] is not None:
        out.append(("Price", f"${p['price']:.2f}"))
    if p["status"]:
        out.append(("Status", p["status"]))
    out.append(("Time", p["time"]))
    return out


def _discord(db, ch, p):
    hook = ss.secret(db, "notifications", "discord", "webhook_url")
    if not hook:
        raise ValueError("Discord webhook URL is not set")
    emoji, color, label = EVENT_STYLE.get(p["event"], ("🔔", 0x64748B, p["event"].upper()))
    embed = {
        "title": f"{emoji} {label}: {p['title']}"[:256],
        "description": (p["message"] or "")[:2000],
        "color": color,
        "fields": [{"name": k, "value": v[:1024], "inline": True} for k, v in _fields(p)],
        "footer": {"text": "Poké Restock Monitor"},
    }
    if p["url"]:
        embed["url"] = p["url"]
        embed["fields"].append({"name": "Link", "value": f"[Open product]({p['url']})", "inline": False})
    if p["image"]:
        embed["thumbnail"] = {"url": p["image"]}
    body = {"embeds": [embed], "allowed_mentions": {"parse": ["everyone", "users", "roles"]}}
    if ch.get("mention") and p["event"] in ("restock", "approval_needed", "purchase_success", "critical", "downtime"):
        body["content"] = ch["mention"]
    r = httpx.post(hook, json=body, timeout=10)
    if r.status_code >= 300:
        raise ValueError(f"Discord HTTP {r.status_code}")


def _telegram(db, ch, p):
    token = ss.secret(db, "notifications", "telegram", "bot_token")
    if not token or not ch.get("chat_id"):
        raise ValueError("Telegram bot token or chat ID missing")
    emoji, _, label = EVENT_STYLE.get(p["event"], ("🔔", 0, p["event"].upper()))
    from html import escape
    lines = [f"<b>{emoji} {label}: {escape(p['title'])}</b>"]
    if p["message"]:
        lines.append(escape(p["message"]))
    lines += [f"<b>{k}:</b> {escape(v)}" for k, v in _fields(p)]
    if p["url"]:
        lines.append(f'<a href="{escape(p["url"])}">Open product</a>')
    r = httpx.post(f"https://api.telegram.org/bot{token}/sendMessage",
                   json={"chat_id": ch["chat_id"], "text": "\n".join(lines), "parse_mode": "HTML"}, timeout=10)
    if r.status_code >= 300:
        raise ValueError(f"Telegram HTTP {r.status_code}")


def _email(db, ch, p):
    pw = ss.secret(db, "notifications", "email", "password")
    if not ch.get("host") or not ch.get("to_addr"):
        raise ValueError("Email server or recipient missing")
    _, _, label = EVENT_STYLE.get(p["event"], ("", 0, p["event"].upper()))
    msg = EmailMessage()
    msg["Subject"] = f"[{label}] {p['title']}"
    msg["From"] = ch.get("from_addr") or ch.get("username")
    msg["To"] = ch["to_addr"]
    body = [p["message"], ""] + [f"{k}: {v}" for k, v in _fields(p)]
    if p["url"]:
        body.append(f"Link: {p['url']}")
    body.append(f"Dashboard: {p['dashboard']}")
    msg.set_content("\n".join(body))
    port = int(ch.get("port") or 587)
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(ch["host"], port, context=ctx, timeout=15) as s:
            if ch.get("username"):
                s.login(ch["username"], pw)
            s.send_message(msg)
    else:
        with smtplib.SMTP(ch["host"], port, timeout=15) as s:
            if ch.get("use_tls", True):
                s.starttls(context=ctx)
            if ch.get("username"):
                s.login(ch["username"], pw)
            s.send_message(msg)
