from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("audit")


class AuditLog:
    """Append-only record of domain events (JSON lines + stdout)."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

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
