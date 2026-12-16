from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from aiohttp import web

from exchange.audit import AuditLog
from exchange.gateway import ExchangeGateway
from exchange.repository import ExchangeRepository
from exchange.store import ExchangeStore

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATE_FILE = BASE_DIR / "state.json"
ROSTER_FILE = BASE_DIR / "participantes.txt"
EVENTS_FILE = BASE_DIR / "events.log"
DEFAULT_PORT = 8000


def recent_events(path: Path, limit: int = 200) -> list[dict]:
    """Return the last ``limit`` audit entries as JSON objects."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    events = []
    for line in lines:
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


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


def create_app() -> web.Application:
    store = ExchangeStore(
        ExchangeRepository(STATE_FILE), audit=AuditLog(EVENTS_FILE)
    )
    store.sync_roster(load_roster(ROSTER_FILE))
    gateway = ExchangeGateway(store)

    app = web.Application(middlewares=[no_cache])
    app.router.add_get("/ws", gateway.handle)
    app.router.add_get("/eventos", lambda _: web.json_response(recent_events(EVENTS_FILE)))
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
