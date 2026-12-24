"""A price visible at a stall, or a dated sighting. Neither promises stock."""

from ..domain.presence import at_service
from ..domain.state import DAY, World
from ..domain.ways import PriceList


def visible(w: World, n: str) -> PriceList | None:
    if not at_service(w, n, "market"):
        return None
    p = w.people[n]
    m = w.economy.markets[p.town]
    stock = w.economy.stock[p.town + " market"]
    seen = PriceList(
        site=p.site,
        at=w.at,
        prices=m.prices,
        bids=m.bids,
        empty=sorted(item for item in m.prices if not stock.get(item)),
    )

    chart = p.directions.get(p.town)
    if (
        chart
        and (last := chart.board)
        and (
            last.site == seen.site
            and last.at // DAY == w.day
            and last.empty == seen.empty
            and seen.prices == last.prices
            and seen.bids == last.bids
        )
    ):
        seen.source = last.source
    return seen


def known(w: World, n: str) -> PriceList | None:
    if current := visible(w, n):
        return current
    p = w.people[n]
    chart = p.directions.get(p.town)
    return chart.board if chart else None


def estimate(w: World, n: str, item: str) -> int:
    board = known(w, n)
    return board.prices.get(item, 0) if board else 0


def sold_out(w: World, n: str, item: str) -> bool:
    """Only this visitor can rule a stop out, using the last board seen there today."""
    p = w.people[n]
    chart = p.directions.get(p.town)
    if current := visible(w, n):
        return item in current.empty
    board = chart.board if chart else None
    return bool(
        chart
        and board
        and board.at // DAY == w.day
        and board.site == chart.destinations.get("market")
        and item in board.empty
    )
