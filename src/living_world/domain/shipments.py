"""Actual cargo across the regional boundary. Dispatch, arrival and loss are different quantities."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Literal

from . import Invalid, Record

if TYPE_CHECKING:
    from .resources import Cargo


class FreightReport(Record):
    """One observer's evidence about a dispatch, keyed by the departure event."""

    buyer: str
    item: str
    units: int
    route: Literal["outside", "road"] | None = None
    observed: int
    evidence: int
    due: int | None = None
    status: Literal["sent", "received", "lost"] = "sent"

    def check(self, source: int, at: int, serial: int) -> None:
        if (
            not self.item
            or not self.buyer
            or self.units <= 0
            or self.route is None
            and self.status != "received"
            or not 0 < source <= self.evidence <= serial
            or not 0 <= self.observed <= at
            or self.due is not None
            and (self.due <= self.observed or self.status != "sent")
            or self.status != "sent"
            and self.evidence == source
        ):
            raise Invalid("Invalid freight report.")


class Traffic(Record):
    sent: dict[str, int] = {}
    received: dict[str, int] = {}
    spoiled: dict[str, int] = {}

    def check(self, pending: Counter[str]) -> None:
        accounted = Counter(self.received) + Counter(self.spoiled) + pending
        if self.sent != accounted or any(
            not item or value <= 0
            for goods in (self.sent, self.received, self.spoiled)
            for item, value in goods.items()
        ):
            raise Invalid("Each shipment must be in transit, delivered or spoiled on its own route.")


class Shipments(Record):
    imports: Traffic = Traffic()
    exports: Traffic = Traffic()
    internal: Traffic = Traffic()

    def between(self, sender: str, buyer: str) -> Traffic:
        if sender == "outside":
            return self.imports
        if buyer == "outside":
            return self.exports
        return self.internal

    @property
    def delivered(self) -> dict[str, int]:
        return dict(
            Counter(self.imports.received)
            + Counter(self.exports.received)
            + Counter(self.internal.received)
        )

    @property
    def routes(self) -> dict[str, int]:
        external = Counter(self.imports.sent) + Counter(self.exports.sent)
        return {
            f"{route} {item}": units
            for route, volumes in (("outside", external), ("road", self.internal.sent))
            for item, units in volumes.items()
        }

    def check(self, lots: list[Cargo], by_town: dict[str, int]) -> None:
        for group in (self.imports, self.exports, self.internal):
            moving: Counter[str] = Counter()
            route = "road" if group is self.internal else "outside"
            for lot in lots:
                if self.between(lot.sender, lot.buyer) is not group:
                    continue
                if lot.route != route or lot.sender == lot.buyer:
                    raise Invalid("A consignment must follow the route between its parties.")
                moving[lot.item] += lot.units
            group.check(moving)
        if sum(self.imports.sent.values()) + sum(self.exports.sent.values()) != sum(by_town.values()):
            raise Invalid("Dispatched trade must also reconcile by town.")
