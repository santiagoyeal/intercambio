from __future__ import annotations

import logging
import os
from pathlib import Path

from aiohttp import web

from exchange.gateway import ExchangeGateway
from exchange.repository import ExchangeRepository
from exchange.store import ExchangeStore

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATE_FILE = BASE_DIR / "state.json"
DEFAULT_PORT = 8000


@web.middleware
async def no_cache(request: web.Request, handler) -> web.StreamResponse:
    response = await handler(request)
    if request.path == "/" or request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def create_app() -> web.Application:
    store = ExchangeStore(ExchangeRepository(STATE_FILE))
    gateway = ExchangeGateway(store)

    app = web.Application(middlewares=[no_cache])
    app.router.add_get("/ws", gateway.handle)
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
