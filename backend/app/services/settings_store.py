"""Read/write app settings. Secret fields are encrypted at rest and masked when shown."""
import copy
from datetime import datetime

from sqlalchemy.orm import Session

from ..models import Setting, utcnow
from ..security import decrypt, encrypt, is_masked, mask

DEFAULTS: dict = {
    "monitoring_paused": False,
    # Global purchasing switch. Off = nothing is ever bought or carted automatically.
    "purchasing_enabled": False,
    "emergency_stop": False,
    "budgets": {
        "max_price_per_item": None,
        "max_quantity_per_order": 2,
        "daily": None,
        "weekly": None,
        "monthly": None,
        "total": None,
        "alert_percent": 80,
    },
    "tax_rate_percent": 7.0,
    "shipping": {"default": 5.99, "free_over": 35.0},
    "approval_minutes": 15,  # how long a "needs approval" request stays open
    "price_change_min_percent": 1.0,  # ignore tiny price wiggles
    "restock_alert_cooldown_minutes": 10,
    "notifications": {
        "discord": {"enabled": False, "webhook_url": "", "mention": ""},
        "telegram": {"enabled": False, "bot_token": "", "chat_id": ""},
        "email": {
            "enabled": False, "host": "", "port": 587, "username": "", "password": "",
            "from_addr": "", "to_addr": "", "use_tls": True,
        },
        "browser": {"enabled": True, "sound": True},
        "events": {
            "restock": True, "price_change": True, "cart": True, "purchase_success": True,
            "purchase_failed": True, "approval_needed": True, "monitor_failure": True,
            "downtime": True, "critical": True, "budget": True,
        },
    },
    "timezone": "America/New_York",
}

# paths of fields that are encrypted
SECRET_FIELDS = {
    ("notifications", "discord", "webhook_url"),
    ("notifications", "telegram", "bot_token"),
    ("notifications", "email", "password"),
}

PUBLIC_KEYS = [k for k in DEFAULTS]


def _merge(base, override):
    if isinstance(base, dict) and isinstance(override, dict):
        out = dict(base)
        for k, v in override.items():
            out[k] = _merge(base.get(k), v) if k in base else v
        return out
    return override


def get(db: Session, key: str):
    row = db.get(Setting, key)
    default = copy.deepcopy(DEFAULTS.get(key))
    if row is None:
        return default
    if isinstance(default, dict) and isinstance(row.value, dict):
        return _merge(default, row.value)
    return row.value


def set_(db: Session, key: str, value):
    row = db.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=value)
        db.add(row)
    else:
        row.value = value
        row.updated_at = utcnow()
    db.flush()


def _walk(d: dict, path: tuple):
    for p in path[:-1]:
        d = d.get(p, {}) if isinstance(d, dict) else {}
    return d


def secret(db: Session, *path) -> str:
    """Decrypted value of a secret field, e.g. secret(db, 'notifications','discord','webhook_url')."""
    d = get(db, path[0])
    node = _walk({path[0]: d}, path)
    return decrypt(node.get(path[-1], "") or "")


def public_view(db: Session) -> dict:
    out = {k: get(db, k) for k in PUBLIC_KEYS}
    for path in SECRET_FIELDS:
        node = _walk(out, path)
        if path[-1] in node:
            node[path[-1]] = mask(node[path[-1]] or "")
    return out


def update_from_client(db: Session, incoming: dict):
    """Save settings sent by the dashboard. Masked/blank secrets keep their saved value."""
    for key, value in incoming.items():
        if key not in DEFAULTS:
            continue
        current = get(db, key)
        new = _merge(current, value) if isinstance(current, dict) and isinstance(value, dict) else value
        for path in SECRET_FIELDS:
            if path[0] != key:
                continue
            node_new = _walk({key: new}, path)
            node_old = _walk({key: current}, path)
            field = path[-1]
            if field not in node_new:
                continue
            v = node_new[field]
            if v is None or is_masked(v):
                node_new[field] = node_old.get(field, "")
            elif v == "":
                node_new[field] = ""
            elif not str(v).startswith("enc:"):
                node_new[field] = encrypt(str(v))
        set_(db, key, new)


def heartbeat(db: Session) -> datetime | None:
    v = get(db, "worker_heartbeat")
    if not v:
        return None
    try:
        return datetime.fromisoformat(v)
    except (TypeError, ValueError):
        return None
