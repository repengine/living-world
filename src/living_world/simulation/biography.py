"""Record shared life events for the people who experienced them."""

from ..domain.state import World
from ..domain.ties import remember


def milestone(
    w: World,
    n: str,
    kind: str,
    text: str,
    other: str = "",
    *,
    audience: list[str] | None = None,
    causes: list[int] | None = None,
    urgent: bool = False,
) -> int:
    listeners = audience if audience is not None else [n, other] if other else [n]
    event = w.emit(
        n,
        kind,
        text,
        audience=list(dict.fromkeys(listeners)),
        causes=[i for i in causes or [] if i],
        urgent=urgent,
    )
    for k in w.events[-1].audience:
        remember(w.people[k], w.at, event, kind, text, other if k == n else n, milestone=True)
    return event
