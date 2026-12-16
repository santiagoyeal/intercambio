from __future__ import annotations

import random


def random_derangement(ids: list[str], rng: random.Random) -> dict[str, str]:
    """Build a random assignment where nobody gives to themselves.

    Returns a mapping ``giver_id -> receiver_id`` that is a permutation of
    ``ids`` without fixed points, so every participant gives exactly one gift
    and receives exactly one gift.
    """
    if len(ids) < 2:
        return {}

    order = ids[:]
    while True:
        rng.shuffle(order)
        if all(receiver != giver for giver, receiver in zip(ids, order)):
            return dict(zip(ids, order))
