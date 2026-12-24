"""A remembered occurrence and the work personally performed in a particular setting."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import Invalid, Record
from .claims import Channel

if TYPE_CHECKING:
    from .state import Event, World


class History(Record):
    at: int
    event: int
    kind: str
    occurrence: str
    original: str = ""
    skill: str = ""
    other: str = ""
    text: str = ""
    via: Channel = "observation"
    source: str = ""
    place: str = ""
    site: str = ""
    weight: int = 1
    shared: bool = False

    def check(self, w: World, n: str) -> None:
        """Validate the observable occurrence while its frame is in hand."""
        if not 0 < self.event <= w.serial or not 0 <= self.at <= w.at or not self.occurrence:
            raise Invalid("An experience needs a dated source.")
        if occurrence := w.current_event(self.event):
            view = perception(occurrence, n)
            if (
                not view
                or (
                    self.at,
                    self.occurrence,
                    self.original or self.text,
                    self.place,
                    self.site,
                    self.via,
                    self.skill,
                )
                != (view.at, view.kind, view.text, view.town, view.site, view.channel, view.skill)
                or self.shared
                != bool(self.other and self.other != n and n in view.met and self.other in view.met)
            ):
                raise Invalid("A memory cannot replace its observation.")


def perception(e: Event, n: str) -> Event | None:
    if e.channel == "inference" and e.actor == n:
        return e
    return e.for_viewer(n)


class Practice(Record):
    """Keep the first and last examples in one setting, counting intervening shifts once."""

    trade: str
    start: History
    recent: History | None = None
    count: int = 1
    hours: int

    @property
    def last(self) -> History:
        return self.recent or self.start

    def setting(self) -> tuple[str, str, str]:
        return self.trade, self.start.place, self.start.site

    def check(self, w: World, n: str, skill: str) -> None:
        if (
            self.count <= 0
            or self.hours < self.count
            or self.count > self.last.event - self.start.event + 1
            or (self.count > 1) != bool(self.recent)
            or self.last.at < self.start.at
            or self.recent
            and self.recent.event <= self.start.event
        ):
            raise Invalid("Invalid occupational experience")
        for item in (self.start, self.recent):
            if not item:
                continue
            item.check(w, n)
            if (
                item.source != n
                or item.skill != skill
                or self.setting() != (self.trade, item.place, item.site)
                or (occurrence := w.current_event(item.event)) is not None
                and (occurrence.actor != n or occurrence.changes.get("hours", 0) >= 0)
            ):
                raise Invalid("The work must belong to the named person and setting.")


class Experience(Record):
    settings: list[Practice] = []

    @property
    def first(self) -> int:
        return self.settings[0].start.event

    @property
    def current(self) -> Practice:
        return max(self.settings, key=lambda entry: entry.last.event)

    @property
    def latest(self) -> int:
        return self.current.last.event

    @property
    def last_at(self) -> int:
        return self.current.last.at

    @property
    def trade(self) -> str:
        return self.current.trade

    @property
    def count(self) -> int:
        return sum(x.count for x in self.settings)

    @property
    def hours(self) -> int:
        return sum(x.hours for x in self.settings)

    def add(self, item: History, trade: str, hours: int) -> None:
        if self.settings and item.event <= self.latest:
            raise Invalid("Past experience cannot be counted again.")
        for entry in self.settings:
            if entry.setting() == (trade, item.place, item.site):
                entry.recent = item
                entry.count += 1
                entry.hours += hours
                return
        self.settings.append(Practice(trade=trade, start=item, hours=hours))

    def check(self, w: World, n: str, skill: str) -> None:
        if not self.settings or len({x.setting() for x in self.settings}) != len(self.settings):
            raise Invalid("Each setting must represent distinct work.")
        first = 0
        for entry in self.settings:
            if entry.start.event <= first:
                raise Invalid("The earlier work must keep its place.")
            first = entry.start.event
            entry.check(w, n, skill)
