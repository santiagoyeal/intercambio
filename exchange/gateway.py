from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from aiohttp import WSMsgType, web

from .models import ExchangeState, Participant
from .store import DuplicateNameError, ExchangeStore

log = logging.getLogger(__name__)


def _silence_send_errors(task: asyncio.Task) -> None:
    if not task.cancelled():
        task.exception()


class ExchangeGateway:
    """Translates WebSocket messages into store commands.

    Keeps transport concerns (JSON framing, connection registry) separate
    from domain rules owned by :class:`ExchangeStore`.
    """

    def __init__(self, store: ExchangeStore) -> None:
        self._store = store
        self._clients: dict[web.WebSocketResponse, str] = {}
        store.subscribe(self._broadcast)

    async def handle(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        client_id = request.query.get("clientId", "")
        self._clients[ws] = client_id
        await ws.send_json(self._snapshot(client_id))

        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                await self._dispatch(ws, msg.data)
            elif msg.type == WSMsgType.ERROR:
                log.warning("WebSocket error: %s", ws.exception())
        return ws

    async def _dispatch(self, ws: web.WebSocketResponse, raw: str) -> None:
        try:
            message: dict[str, Any] = json.loads(raw)
        except json.JSONDecodeError:
            await ws.send_json({"t": "error", "message": "Mensaje inválido."})
            return

        kind = message.get("t")
        client_id = str(message.get("clientId") or "")
        if client_id:
            self._clients[ws] = client_id

        try:
            if kind == "join":
                participant = self._store.join(str(message.get("name", "")), client_id)
                await ws.send_json({"t": "joined", "participant": self._public(participant)})
            elif kind == "add":
                participant = self._store.add_participant(
                    str(message.get("name", "")), client_id
                )
                await ws.send_json({"t": "joined", "participant": self._public(participant)})
            elif kind == "remove":
                self._store.remove_participant(
                    str(message.get("participantId", "")), client_id
                )
            elif kind == "leave":
                self._store.leave(self._clients.get(ws, ""))
            elif kind == "reshuffle":
                self._store.reshuffle()
            elif kind == "release":
                self._store.release_names()
            elif kind == "reveal":
                self._store.mark_revealed(
                    str(message.get("participantId", "")), client_id
                )
            elif kind == "reset":
                self._store.reset()
            else:
                await ws.send_json({"t": "error", "message": "Acción desconocida."})
        except (DuplicateNameError, ValueError) as exc:
            await ws.send_json({"t": "error", "message": str(exc)})

    def _broadcast(self, state: ExchangeState) -> None:
        for ws, client_id in list(self._clients.items()):
            self._send(ws, self._snapshot(client_id))

    def _send(self, ws: web.WebSocketResponse, payload: dict[str, Any]) -> None:
        if not ws.closed:
            try:
                task = asyncio.get_running_loop().create_task(ws.send_json(payload))
                task.add_done_callback(_silence_send_errors)
            except RuntimeError:
                pass

    def _snapshot(self, client_id: str) -> dict[str, Any]:
        state = self._store.state()
        participants = [
            {
                "id": p.id,
                "name": p.name,
                "is_self": p.is_self,
                "revealed": p.id in state.revealed,
            }
            for p in state.participants
        ]
        by_id = {p.id: p for p in state.participants}

        you = None
        mine = next(
            (
                p
                for p in state.participants
                if p.client_id == client_id and p.is_self
            ),
            None,
        )
        if mine is not None:
            target = by_id.get(state.assignments.get(mine.id, ""))
            you = {
                "id": mine.id,
                "name": mine.name,
                "recipient": self._public(target) if target else None,
                "revealed": mine.id in state.revealed,
            }

        return {
            "t": "state",
            "participants": participants,
            "assignmentsReady": len(state.participants) >= 2,
            "you": you,
        }

    @staticmethod
    def _public(participant: Participant | None) -> dict[str, str] | None:
        if participant is None:
            return None
        return {"id": participant.id, "name": participant.name, "is_self": participant.is_self}
