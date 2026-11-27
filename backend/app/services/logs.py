import logging

from sqlalchemy.orm import Session

from ..models import ActivityLog
from ..security import redact

log = logging.getLogger("pokebot")


def activity(db: Session, message: str, level: str = "info", source: str = "system",
             product_id: int | None = None, retailer_key: str = ""):
    message = redact(message)[:4000]
    getattr(log, {"critical": "critical", "error": "error", "warning": "warning"}.get(level, "info"))(
        "[%s] %s", source, message)
    db.add(ActivityLog(level=level, source=source, message=message, product_id=product_id,
                       retailer_key=retailer_key))
    db.flush()
