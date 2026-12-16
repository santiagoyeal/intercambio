from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path

from .models import ExchangeState, Participant
from .upstash import UpstashClient

log = logging.getLogger("repository")

STATE_KEY = "intercambio:state"


def state_to_payload(state: ExchangeState) -> dict:
    return {
        "participants": [
            {
                "id": p.id,
                "name": p.name,
                "client_id": p.client_id,
                "is_self": p.is_self,
            }
            for p in state.participants
        ],
        "assignments": state.assignments,
        "revealed": sorted(state.revealed),
    }


def state_from_payload(raw: dict) -> ExchangeState:
    participants = []
    seen_clients: set[str] = set()
    for p in raw.get("participants", []):
        client_id = p.get("client_id", "")
        # Files written before `is_self` existed: the first participant
        # of each client was their own identity.
        is_self = (
            bool(p["is_self"])
            if "is_self" in p
            else client_id not in seen_clients
        )
        seen_clients.add(client_id)
        participants.append(
            Participant(
                id=p["id"],
                name=p["name"],
                client_id=client_id,
                is_self=is_self,
            )
        )
    assignments = {
        str(giver): str(receiver)
        for giver, receiver in raw.get("assignments", {}).items()
    }
    return ExchangeState(
        participants=participants,
        assignments=assignments,
        revealed=set(raw.get("revealed", [])),
    )


class ExchangeRepository:
    """Persists the exchange state to a JSON file (atomic writes)."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self._path = Path(path)

    def load(self) -> ExchangeState:
        if not self._path.exists():
            return ExchangeState()
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return ExchangeState()
        return state_from_payload(raw)

    def save(self, state: ExchangeState) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=self._path.parent, prefix=self._path.name, suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(
                    state_to_payload(state), fh, ensure_ascii=False, indent=2
                )
            os.replace(tmp_name, self._path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise


class RedisRepository:
    """Persists the exchange state in Upstash Redis (survives restarts)."""

    def __init__(self, client: UpstashClient, key: str = STATE_KEY) -> None:
        self._client = client
        self._key = key

    def load(self) -> ExchangeState:
        try:
            raw = self._client.command("GET", self._key)
        except Exception:  # noqa: BLE001 - start empty rather than crash
            return ExchangeState()
        if not raw:
            return ExchangeState()
        try:
            return state_from_payload(json.loads(str(raw)))
        except (json.JSONDecodeError, KeyError, TypeError):
            return ExchangeState()

    def save(self, state: ExchangeState) -> None:
        payload = json.dumps(
            state_to_payload(state), ensure_ascii=False
        )
        try:
            self._client.command("SET", self._key, payload)
        except Exception:  # noqa: BLE001 - keep serving from memory
            log.warning("No se pudo guardar el estado en Redis", exc_info=True)
