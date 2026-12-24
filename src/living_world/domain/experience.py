"""A remembered occurrence and the work personally performed in a particular setting."""

from __future__ import annotations

from typing import TYPE_CHECKING

from . import DAY, Invalid, Record
from .calendar import timestamp
from .claims import Channel

if TYPE_CHECKING:
    from .state import Event, World


class Exchange(Record):
    """Only what passed between the two people. Household and payer accounts stay private."""

    item: str
    amount: int
    received: bool


def _exchange(view: Event, n: str, other: str) -> Exchange | None:
    movement = view.movement
    if movement and {n, other} == {movement.sender, movement.recipient} and n != other:
        return Exchange(item=movement.item, amount=movement.amount, received=n == movement.recipient)
    return None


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
    exchange: Exchange | None = None

    @classmethod
    def from_view(
        cls,
        view: Event,
        n: str,
        *,
        kind: str = "",
        text: str | None = None,
        other: str = "",
        source: str = "",
        weight: int = 1,
    ) -> History:
        return cls(
            at=view.at,
            event=view.number,
            kind=kind or view.kind,
            occurrence=view.kind,
            original=view.text if text is not None and text != view.text else "",
            skill=view.skill,
            other=other,
            text=view.text if text is None else text,
            via=view.channel,
            source=source or view.actor,
            place=view.town,
            site=view.site,
            weight=weight,
            exchange=_exchange(view, n, other),
            shared=bool(other and other != n and other in view.met and n in view.met),
        )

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
                or self.exchange != _exchange(view, n, self.other)
                or self.shared
                != bool(self.other and self.other != n and n in view.met and self.other in view.met)
            ):
                raise Invalid("A memory cannot replace its observation.")


class Letter(History):
    """Keep the envelope apart from the recipient's interpretation of its words."""

    posting: int = 0
    answers: int = 0

    def check(self, w: World, n: str) -> None:
        super().check(w, n)
        if self.occurrence != "letter received":
            if self.posting or self.answers:
                raise Invalid("Only a delivered letter can carry a reply.")
            return
        arrival = w.current_event(self.event)
        if (
            not 0 <= self.answers < self.posting < self.event
            or arrival
            and (
                arrival.actor != n
                or arrival.counterparty != self.other
                or self.posting not in arrival.causes
                or self.answers
                and self.answers not in arrival.causes
            )
        ):
            raise Invalid("The envelope must match the delivery.")
        for number, writer, reader in [(self.posting, self.other, n), (self.answers, n, self.other)]:
            if (
                number
                and (sent := w.current_event(number))
                and (sent.kind != "letter sent" or sent.actor != writer or sent.counterparty != reader)
            ):
                raise Invalid("The original posting was between different correspondents.")


def current(w: World, n: str, event: int) -> Event:
    """The perspective available to someone interpreting a new experience."""
    occurrence = w.current_event(event)
    if not occurrence or occurrence.at != w.at:
        raise Invalid("A new memory needs a current occurrence.")
    view = perception(occurrence, n)
    if (
        not view
        or n not in occurrence.audience
        and not (view.channel == "inference" and view.actor == n)
    ):
        raise Invalid("Interpret only what this person received.")
    return view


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


NOTE_LIMIT = 40


class Note(Record):
    """Free words or a dated copy of a personal observation. Only the latter has a source."""

    writer: str
    at: int
    words: str = ""
    copy_of: History | None = None

    def body(self) -> str:
        if not (m := self.copy_of):
            return self.words
        return f"{timestamp(m.at)} at {m.site or m.place} · {m.original or m.text}"

    def inscription(self) -> str:
        return f"{self.writer} wrote “{self.body()}” in a personal notebook."

    def check(self, w: World, n: str, event: int) -> None:
        act = w.current_event(event)
        if (
            not 0 < event <= w.serial
            or self.writer != n
            or not 0 <= self.at <= w.at
            or bool(self.words) == bool(self.copy_of)
            or act
            and (
                act.kind != "written"
                or act.actor != n
                or act.at != self.at
                or act.text != self.inscription()
            )
        ):
            raise Invalid("A written note must refer to its own act of writing.")
        if m := self.copy_of:
            if (
                m.event >= event
                or not 0 <= self.at - m.at <= DAY
                or m.via in {"sight", "sound", "inference"}
                or act
                and m.event not in act.causes
            ):
                raise Invalid("A dated entry needs a recent personal source.")
            m.check(w, n)
