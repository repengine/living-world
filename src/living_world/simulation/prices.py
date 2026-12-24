"""A price visible at a stall, or a dated sighting. Neither promises stock."""

from ..domain.presence import at_service
from ..domain.state import World
from ..domain.ways import PriceList


def visible(w: World, n: str) -> PriceList | None:
    if not at_service(w, n, "market"):
        return None
    p = w.people[n]
    m = w.economy.markets[p.town]
    return PriceList(site=p.site, at=w.at, prices=m.prices, bids=m.bids)


def known(w: World, n: str) -> PriceList | None:
    if current := visible(w, n):
        return current
    p = w.people[n]
    chart = p.directions.get(p.town)
    return chart.board if chart else None


def estimate(w: World, n: str, item: str) -> int:
    board = known(w, n)
    return board.prices.get(item, 0) if board else 0
