from __future__ import annotations

import random
import uuid
from collections.abc import Callable
from pathlib import Path

from .assignment import random_derangement
from .audit import AuditLog
from .models import ExchangeState, Participant
from .repository import ExchangeRepository

MAX_NAME_LENGTH = 40


class DuplicateNameError(ValueError):
    """Raised when a participant name is already taken."""


class ExchangeStore:
    """Single source of truth for the exchange.

    Enforces domain rules (unique names, no self-assignment) and notifies
    subscribers whenever the state changes. Persistence is delegated to the
    repository.
    """

    def __init__(
        self,
        repository: ExchangeRepository,
        rng: random.Random | None = None,
        audit: AuditLog | None = None,
    ) -> None:
        self._repository = repository
        self._rng = rng or random.SystemRandom()
        self._audit = audit
        self._state = repository.load()
        self._listeners: list[Callable[[ExchangeState], None]] = []
        if len(self._state.participants) >= 2 and not self._state.assignments:
            self._regenerate()
            repository.save(self._state)

    # -- subscriptions -----------------------------------------------------

    def subscribe(self, listener: Callable[[ExchangeState], None]) -> None:
        self._listeners.append(listener)

    def state(self) -> ExchangeState:
        return self._state

    # -- commands ------------------------------------------------------------

    def join(self, name: str, client_id: str) -> Participant:
        """Register the calling client as a participant (its own identity).

        Idempotent per client: rejoins return the existing self participant.
        If the client previously added this name on behalf of someone else,
        that entry is promoted to self instead of failing as a duplicate.
        """
        existing = self._find_self(client_id)
        if existing is not None:
            self._audit_event("rejoin", name=existing.name, client=client_id)
            return existing

        cleaned = self.normalize_name(name)
        # A managed entry (added on behalf of someone else) can be claimed
        # by its real owner joining from any device.
        managed = next(
            (
                p
                for p in self._state.participants
                if not p.is_self and p.name.casefold() == cleaned.casefold()
            ),
            None,
        )
        if managed is not None:
            claimed = Participant(
                id=managed.id,
                name=managed.name,
                client_id=client_id,
                is_self=True,
            )
            self._state.participants[
                self._state.participants.index(managed)
            ] = claimed
            # Claiming does not change the roster: keep the draw and the
            # revealed flags untouched.
            self._persist()
            self._audit_event("claim", name=claimed.name, client=client_id)
            return claimed

        participant = self._add(cleaned, client_id, is_self=True)
        self._audit_event("join", name=participant.name, client=client_id)
        return participant

    def add_participant(self, name: str, client_id: str) -> Participant:
        """Register an extra participant managed by the calling client."""
        return self._add(name, client_id, is_self=False)

    def remove_participant(self, participant_id: str, client_id: str) -> None:
        participant = next(
            (p for p in self._state.participants if p.id == participant_id), None
        )
        if participant is None:
            return
        if participant.is_self and participant.client_id != client_id:
            raise ValueError("Solo esa persona puede quitarse del intercambio.")
        self._state.participants = [
            p for p in self._state.participants if p.id != participant_id
        ]
        self._commit()
        self._audit_event(
            "remove", name=participant.name, by=client_id or "?"
        )

    def leave(self, client_id: str) -> None:
        """Remove every participant owned by the calling client."""
        removed = [
            p for p in self._state.participants if p.client_id == client_id
        ]
        self._state.participants = [
            p for p in self._state.participants if p.client_id != client_id
        ]
        self._commit()
        if removed:
            self._audit_event(
                "leave",
                client=client_id,
                names=", ".join(p.name for p in removed),
            )

    def reshuffle(self) -> None:
        self._commit()
        self._audit_event("reshuffle")

    def sync_roster(self, names: list[str]) -> None:
        """Ensure every name exists as a claimable participant.

        Missing names are added as managed entries; existing participants
        (claimed or not) are left untouched. Blank/invalid lines are skipped.
        """
        existing = {p.name.casefold() for p in self._state.participants}
        added = False
        for raw in names:
            try:
                cleaned = self.normalize_name(raw)
            except ValueError:
                continue
            if cleaned.casefold() in existing:
                continue
            self._state.participants.append(
                Participant(
                    id=uuid.uuid4().hex[:12],
                    name=cleaned,
                    client_id="",
                    is_self=False,
                )
            )
            existing.add(cleaned.casefold())
            added = True
        if added:
            self._commit()

    def release_names(self) -> None:
        """Free every claimed name back to the pool and redraw the sort."""
        self._state.participants = [
            Participant(id=p.id, name=p.name, client_id="", is_self=False)
            for p in self._state.participants
        ]
        self._commit()
        self._audit_event("release", count=len(self._state.participants))

    def mark_revealed(self, participant_id: str, client_id: str) -> None:
        """Mark a participant's assignment as seen (self only, once)."""
        participant = next(
            (p for p in self._state.participants if p.id == participant_id), None
        )
        if (
            participant is None
            or not participant.is_self
            or participant.client_id != client_id
        ):
            raise ValueError("No puedes revelar la asignación de otra persona.")
        if participant_id not in self._state.assignments:
            raise ValueError("El sorteo aún no está listo.")
        self._state.revealed.add(participant_id)
        self._notify()
        self._repository.save(self._state)
        receiver_id = self._state.assignments.get(participant_id)
        receiver = next(
            (p for p in self._state.participants if p.id == receiver_id), None
        )
        self._audit_event(
            "reveal", name=participant.name, to=receiver.name if receiver else "?"
        )

    def reset(self) -> None:
        self._state = ExchangeState()
        self._notify()
        self._repository.save(self._state)
        self._audit_event("reset")

    # -- internals -------------------------------------------------------------

    @staticmethod
    def normalize_name(name: str) -> str:
        cleaned = " ".join(name.split())
        if not cleaned:
            raise ValueError("El nombre no puede estar vacío.")
        if len(cleaned) > MAX_NAME_LENGTH:
            raise ValueError(f"El nombre no puede superar {MAX_NAME_LENGTH} caracteres.")
        return cleaned

    def _add(self, name: str, client_id: str, is_self: bool) -> Participant:
        cleaned = self.normalize_name(name)
        if any(p.name.casefold() == cleaned.casefold() for p in self._state.participants):
            raise DuplicateNameError(f"«{cleaned}» ya está en el intercambio.")
        participant = Participant(
            id=uuid.uuid4().hex[:12],
            name=cleaned,
            client_id=client_id,
            is_self=is_self,
        )
        self._state.participants.append(participant)
        self._commit()
        return participant

    def _find_self(self, client_id: str) -> Participant | None:
        return next(
            (
                p
                for p in self._state.participants
                if p.client_id == client_id and p.is_self
            ),
            None,
        )

    def _regenerate(self) -> None:
        ids = [p.id for p in self._state.participants]
        self._state.assignments = random_derangement(ids, self._rng)
        # A new draw means new secrets: everyone may reveal again.
        self._state.revealed.clear()

    def _commit(self) -> None:
        self._regenerate()
        self._persist()

    def _audit_event(self, event: str, **fields: object) -> None:
        if self._audit is not None:
            self._audit.record(event, **fields)

    def _persist(self) -> None:
        self._notify()
        self._repository.save(self._state)

    def _notify(self) -> None:
        for listener in self._listeners:
            listener(self._state)
