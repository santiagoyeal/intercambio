from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Participant:
    """A person taking part in the exchange.

    ``is_self`` marks the participant that represents its owner's own
    identity (created via ``join``); participants added on behalf of others
    have it ``False``.
    """

    id: str
    name: str
    client_id: str
    is_self: bool = False


@dataclass
class ExchangeState:
    """Full domain state: who participates and who gives to whom."""

    participants: list[Participant] = field(default_factory=list)
    # giver participant id -> receiver participant id
    assignments: dict[str, str] = field(default_factory=dict)
    # participant ids that already revealed their assignment
    revealed: set[str] = field(default_factory=set)
