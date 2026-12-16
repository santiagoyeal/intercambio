from __future__ import annotations

import logging
import os
from pathlib import Path

from aiohttp import web

from exchange.audit import AuditLog
from exchange.gateway import ExchangeGateway
from exchange.repository import ExchangeRepository, RedisRepository
from exchange.store import ExchangeStore
from exchange.upstash import UpstashClient

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATE_FILE = BASE_DIR / "state.json"
ROSTER_FILE = BASE_DIR / "participantes.txt"
EVENTS_FILE = BASE_DIR / "events.log"
DEFAULT_PORT = 8000


def load_roster(path: Path) -> list[str]:
    """Read participant names from the roster file (one per line).

    Blank lines and lines starting with ``#`` are ignored.
    """
    if not path.exists():
        return []
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


@web.middleware
async def no_cache(request: web.Request, handler) -> web.StreamResponse:
    response = await handler(request)
    if request.path == "/" or request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def _upstash_client() -> UpstashClient | None:
    url = os.environ.get("UPSTASH_REDIS_REST_URL", "").strip()
    token = os.environ.get("UPSTASH_REDIS_REST_TOKEN", "").strip()
    if url and token:
        return UpstashClient(url, token)
    return None


def create_app() -> web.Application:
    upstash = _upstash_client()
    log = logging.getLogger("server")
    if upstash is not None:
        repository = RedisRepository(upstash)
        log.info("Persistencia: Redis (Upstash)")
    else:
        repository = ExchangeRepository(STATE_FILE)
        log.info("Persistencia: archivo local %s", STATE_FILE)

    audit = AuditLog(EVENTS_FILE, redis=upstash)
    store = ExchangeStore(repository, audit=audit)
    store.sync_roster(load_roster(ROSTER_FILE))
    gateway = ExchangeGateway(store)

    async def eventos(_: web.Request) -> web.Response:
        return web.json_response(audit.recent(200))

    app = web.Application(middlewares=[no_cache])
    app.router.add_get("/ws", gateway.handle)
    app.router.add_get("/eventos", eventos)
    app.router.add_get("/", lambda _: web.FileResponse(STATIC_DIR / "index.html"))
    app.router.add_static("/static/", STATIC_DIR, show_index=False)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    port = int(os.environ.get("PORT", DEFAULT_PORT))
    web.run_app(create_app(), port=port, print=None)
    # unreachable; run_app blocks


if __name__ == "__main__":
    main()
