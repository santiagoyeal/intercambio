from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from .upstash import UpstashClient

log = logging.getLogger("audit")

EVENTS_KEY = "intercambio:events"
EVENTS_LIMIT = 500


class AuditLog:
    """Append-only record of domain events (JSON lines + stdout).

    When a Redis client is given, events are also pushed to a capped
    Redis list so they survive restarts and redeploys.
    """

    def __init__(
        self,
        path: str | Path,
        redis: UpstashClient | None = None,
    ) -> None:
        self._path = Path(path)
        self._redis = redis

    def record(self, event: str, **fields: object) -> None:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": event,
            **fields,
        }
        line = json.dumps(entry, ensure_ascii=False)
        log.info(line)
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
        if self._redis is not None:
            try:
                self._redis.command("RPUSH", EVENTS_KEY, line)
                self._redis.command(
                    "LTRIM", EVENTS_KEY, -EVENTS_LIMIT, -1
                )
            except Exception:  # noqa: BLE001 - audit must not break app
                log.warning("No se pudo registrar el evento en Redis",
                            exc_info=True)

    def recent(self, limit: int = 200) -> list[dict]:
        """Return the last ``limit`` entries, preferring Redis."""
        if self._redis is not None:
            try:
                items = self._redis.command(
                    "LRANGE", EVENTS_KEY, -limit, -1
                )
                if isinstance(items, list):
                    return [json.loads(str(item)) for item in items]
            except Exception:  # noqa: BLE001 - fall back to the file
                pass
        return _recent_from_file(self._path, limit)


def _recent_from_file(path: Path, limit: int) -> list[dict]:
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
