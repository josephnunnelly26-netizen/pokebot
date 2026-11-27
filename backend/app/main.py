"""The web server: dashboard + API."""
import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import auth, products, purchases, retailers, system
from .config import get_settings
from .db import init_db, session_scope
from .deps import client_ip
from .models import utcnow
from .security import api_limiter, fernet
from .services import settings_store as ss
from .services.notifications import notify
from .services.retailer_sync import seed_demo, sync_retailers

log = logging.getLogger("pokebot.api")


async def watch_worker():
    """If the monitor stops sending heartbeats, alert you."""
    alerted = False
    while True:
        await asyncio.sleep(60)
        try:
            with session_scope() as db:
                hb = ss.heartbeat(db)
                down = hb is not None and utcnow() - hb > timedelta(minutes=3)
                if down and not alerted:
                    notify(db, "downtime", "Monitor has stopped!",
                           f"No heartbeat since {hb.isoformat()} UTC. Docker should restart it automatically; "
                           "if this keeps happening, check `docker compose logs worker`.",
                           status="down", dedup_key="worker-down", dedup_minutes=30)
                alerted = down
        except Exception:  # noqa: BLE001
            log.exception("worker watchdog error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    fernet()  # fail fast if ENCRYPTION_KEY is missing
    init_db()
    with session_scope() as db:
        auth.ensure_admin(db)
        sync_retailers(db)
        if s.demo_mode:
            seed_demo(db)
    task = asyncio.create_task(watch_worker())
    yield
    task.cancel()


app = FastAPI(title="Poké Restock Monitor", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/"):
        if not api_limiter.hit(client_ip(request)):
            return JSONResponse({"detail": "Too many requests, slow down."}, status_code=429)
        # CSRF protection: browsers can't add this header on cross-site requests.
        if request.method in UNSAFE and request.headers.get("x-requested-with") != "pokebot":
            return JSONResponse({"detail": "Missing request header"}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' https: data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'")
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


for r in (auth.router, products.router, retailers.router, purchases.router, system.router, system.public):
    app.include_router(r)

_dist = Path(get_settings().frontend_dir)
if _dist.exists():
    if (_dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        f = (_dist / full_path).resolve()
        if full_path and f.is_file() and _dist.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(_dist / "index.html")
