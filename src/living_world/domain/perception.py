"""Separate the people involved in an encounter from anyone else who notices it."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import Invalid
from .presence import asleep, present

if TYPE_CHECKING:
    from .state import Event, World


def witness(w: World, n: str, town: str, site: str = "") -> bool:
    return not asleep(w, n) and present(w, n, town, site)


def audience(
    w: World, actor: str, town: str, names: list[str] | None, public: bool, site: str = ""
) -> list[str]:
    explicit = set(names if names is not None else ([actor] if actor in w.people else []))
    if not explicit <= w.people.keys():
        raise Invalid("Missing source or witness")
    if public:
        explicit.update(w.people)
    return sorted(
        n
        for n in explicit
        if witness(w, n, town, site)
        or (
            n == actor
            and w.people[n].town == town
            and (not public or not w.people[n].alive and names is not None and n in names)
        )
    )


def encounter(w: World, event: Event, company: list[str] | None) -> list[str]:
    """Name actual partners. Seeing a transaction or owning an account confers no contact."""
    if event.channel not in {"observation", "report"} or not event.site:
        return []
    if company is not None:
        named = company
    elif event.counterparty:
        named = [event.actor, event.counterparty]
    else:
        return []
    participants = [
        k for k in dict.fromkeys(named) if k in event.audience and witness(w, k, event.town, event.site)
    ]
    return participants if len(participants) > 1 else []
