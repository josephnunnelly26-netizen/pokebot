"""Database tables. Money is stored as float dollars for simplicity (fine for personal tracking)."""
from datetime import datetime, timezone

from sqlalchemy import (
    JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------- Auth ----------
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class UserSession(Base):
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ip: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(300), default="")


# ---------- Settings (key/value, sensitive fields encrypted inside the JSON) ----------
class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


# ---------- Retailers ----------
class Retailer(Base):
    __tablename__ = "retailers"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # Seconds to wait between any two requests to this store (politeness / rate limit).
    request_gap_seconds: Mapped[float] = mapped_column(Float, default=5)
    # Products at this store are never checked more often than this.
    min_interval_seconds: Mapped[int] = mapped_column(Integer, default=60)
    credentials_enc: Mapped[dict] = mapped_column(JSON, default=dict)
    # For stores without an API: you confirmed their terms allow polite automated page checks.
    page_checks_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(30), default="idle")  # ok|error|blocked|unconfigured|disabled|idle
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    consecutive_errors: Mapped[int] = mapped_column(Integer, default=0)
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cooldown_level: Mapped[int] = mapped_column(Integer, default=0)


# ---------- Product profiles ----------
PRIORITIES = {"low": 1, "normal": 2, "high": 3, "critical": 4}
PURCHASE_MODES = ["monitor_only", "alert", "open_page", "cart_assist", "human_confirm", "auto_checkout"]
CATEGORIES = [
    "etb", "booster_box", "booster_bundle", "tin", "collection_box", "blister", "upc",
    "pokemon_center_exclusive", "japanese", "other_tcg", "other_collectible",
]


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    retailer_key: Mapped[str] = mapped_column(ForeignKey("retailers.key"))
    url: Mapped[str] = mapped_column(Text, default="")
    sku: Mapped[str] = mapped_column(String(80), default="")
    upc: Mapped[str] = mapped_column(String(40), default="")
    keywords: Mapped[str] = mapped_column(Text, default="")  # comma separated; all must appear in the store's title
    image_url: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(40), default="etb")
    language: Mapped[str] = mapped_column(String(20), default="english")
    msrp: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_quantity: Mapped[int] = mapped_column(Integer, default=1)
    priority: Mapped[str] = mapped_column(String(10), default="normal")
    interval_seconds: Mapped[int] = mapped_column(Integer, default=120)
    notify: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_price_change: Mapped[bool] = mapped_column(Boolean, default=True)
    purchase_mode: Mapped[str] = mapped_column(String(20), default="alert")
    budget: Mapped[float | None] = mapped_column(Float, nullable=True)  # lifetime spend cap for this profile
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")

    # live state written by the worker
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    in_stock: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    stock_status: Mapped[str] = mapped_column(String(30), default="unknown")
    seen_title: Mapped[str] = mapped_column(Text, default="")
    cart_url: Mapped[str] = mapped_column(Text, default="")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    last_restock_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    consecutive_errors: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(Text, default="")
    check_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    retailer: Mapped[Retailer] = relationship(lazy="joined")


class StockHistory(Base):
    __tablename__ = "stock_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    in_stock: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    status: Mapped[str] = mapped_column(String(30))
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_restock: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


class PriceHistory(Base):
    __tablename__ = "price_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    price: Mapped[float] = mapped_column(Float)
    old_price: Mapped[float | None] = mapped_column(Float, nullable=True)


# ---------- Notifications & logs ----------
class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    event: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    message: Mapped[str] = mapped_column(Text, default="")
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    retailer_key: Mapped[str] = mapped_column(String(40), default="")
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    url: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="")
    open_url: Mapped[bool] = mapped_column(Boolean, default=False)  # dashboard should pop this link open
    channels: Mapped[dict] = mapped_column(JSON, default=dict)  # {"discord": "sent" | "error: ..."}


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    level: Mapped[str] = mapped_column(String(10), default="info")  # info|warning|error|critical
    source: Mapped[str] = mapped_column(String(40), default="system")
    message: Mapped[str] = mapped_column(Text)
    product_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retailer_key: Mapped[str] = mapped_column(String(40), default="")


class AlertDedup(Base):
    __tablename__ = "alert_dedup"
    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    last_sent_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ---------- Purchasing ----------
class PurchaseRequest(Base):
    """A purchase the system wants to make. Waits for you (human_confirm) or runs automatically."""
    __tablename__ = "purchase_requests"
    __table_args__ = (UniqueConstraint("idempotency_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(120))
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    product_name: Mapped[str] = mapped_column(String(200))
    retailer_key: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    mode: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|approved|rejected|expired|completed|failed|cancelled|blocked
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[float] = mapped_column(Float, default=0)
    est_tax: Mapped[float] = mapped_column(Float, default=0)
    est_shipping: Mapped[float] = mapped_column(Float, default=0)
    est_total: Mapped[float] = mapped_column(Float, default=0)
    url: Mapped[str] = mapped_column(Text, default="")
    cart_url: Mapped[str] = mapped_column(Text, default="")
    steps: Mapped[list] = mapped_column(JSON, default=list)  # audit trail of workflow steps
    result: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Purchase(Base):
    """A real order (made automatically, through assistance, or entered by hand). No payment data is stored."""
    __tablename__ = "purchases"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    request_id: Mapped[int | None] = mapped_column(ForeignKey("purchase_requests.id", ondelete="SET NULL"), nullable=True)
    product_name: Mapped[str] = mapped_column(String(200))
    retailer_key: Mapped[str] = mapped_column(String(40), default="")
    category: Mapped[str] = mapped_column(String(40), default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[float] = mapped_column(Float, default=0)
    tax: Mapped[float] = mapped_column(Float, default=0)
    shipping: Mapped[float] = mapped_column(Float, default=0)
    total_cost: Mapped[float] = mapped_column(Float, default=0)
    order_number: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(20), default="ordered")  # ordered|shipped|delivered|cancelled|failed
    source: Mapped[str] = mapped_column(String(20), default="manual")  # auto|assisted|manual
    est_resale_price: Mapped[float | None] = mapped_column(Float, nullable=True)  # per unit
    marketplace_fee_pct: Mapped[float] = mapped_column(Float, default=13.25)
    qty_sold: Mapped[int] = mapped_column(Integer, default=0)
    sale_revenue: Mapped[float] = mapped_column(Float, default=0)  # actual money received for sold units (after fees)
    notes: Mapped[str] = mapped_column(Text, default="")
