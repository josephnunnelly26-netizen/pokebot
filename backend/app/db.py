import time
import logging
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import get_settings

log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


_url = get_settings().database_url
_kwargs = {"pool_pre_ping": True}
if _url.startswith("sqlite"):
    _kwargs["connect_args"] = {"check_same_thread": False}
engine = create_engine(_url, **_kwargs)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def wait_for_db(timeout: int = 90):
    """On server boot the database may start after us. Keep retrying instead of crashing."""
    start = time.time()
    while True:
        try:
            with engine.connect() as c:
                c.execute(text("select 1"))
            return
        except Exception as e:  # noqa: BLE001
            if time.time() - start > timeout:
                raise
            log.warning("Database not ready yet (%s); retrying...", type(e).__name__)
            time.sleep(2)


def _add_missing_columns():
    """Tiny automatic migration: when an update adds a new column, add it to the existing table.
    (New tables are created by create_all.) Columns are never dropped or changed."""
    from sqlalchemy import inspect
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = col.type.compile(dialect=engine.dialect)
                default = ""
                if col.default is not None and getattr(col.default, "is_scalar", False):
                    v = col.default.arg
                    if isinstance(v, bool):
                        default = " DEFAULT " + ("TRUE" if v else "FALSE") if engine.dialect.name != "sqlite" \
                            else f" DEFAULT {int(v)}"
                    elif isinstance(v, (int, float)):
                        default = f" DEFAULT {v}"
                    elif isinstance(v, str):
                        default = " DEFAULT '" + v.replace("'", "''") + "'"
                log.warning("Adding new column %s.%s", table.name, col.name)
                ine = " IF NOT EXISTS" if engine.dialect.name == "postgresql" else ""
                conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN{ine} "{col.name}" {ddl}{default}'))


def init_db():
    from . import models  # noqa: F401  (registers tables)
    wait_for_db()
    for attempt in range(3):
        try:
            Base.metadata.create_all(engine)
            _add_missing_columns()
            return
        except Exception:  # noqa: BLE001 - the web server and worker may start at the same moment
            if attempt == 2:
                raise
            time.sleep(2 + attempt * 3)
