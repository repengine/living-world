"""Event provenance and each person's separate, bounded projection."""

from ...domain import Check, Invalid
from ..model import Event, Memory
from .state import Fact, Region, Resident
from .views import nearby


class Chronicle:
    def __init__(self, w: Region) -> None:
        self.w = w
        self.events: list[Event] = []
        self.interrupt = False

    def wake(self, n: str, why: str, source: int) -> None:
        p = self.w.people[n]
        p.signal = why
        p.signal_source = source
        if n == self.w.player:
            self.interrupt = True

    def emit(
        self,
        n: str,
        kind: str,
        text: str,
        *causes: int,
        seen: list[str] | None = None,
        check: Check | None = None,
        remember: bool = True,
        **delta: int,
    ) -> int:
        w = self.w
        w.serial += 1
        links = list(dict.fromkeys(i for i in causes if i))
        if links and not 0 < min(links) <= max(links) < w.serial:
            raise Invalid("Invalid cause")
        audience = list(dict.fromkeys(seen if seen is not None else [n]))
        e = Event(
            number=w.serial,
            actor=n,
            kind=kind,
            at=w.at,
            text=text,
            audience=audience,
            causes=links,
            changes=delta,
            check=check,
        )
        self.events.append(e)
        if remember:
            for name in audience:
                p = w.people[name]
                m = Memory(event=e.number, at=w.at, source=n, kind=kind, text=text)
                p.recent = (p.recent + [m])[-12:]
                if kind in {
                    "accepted",
                    "declined",
                    "done",
                    "moved",
                    "fact",
                    "appointment",
                    "check",
                    "default",
                }:
                    p.remembered = (p.remembered + [m])[-12:]
                if p.watch and p.watch.casefold() in text.casefold() and n != name:
                    self.wake(name, p.watch, e.number)
        return e.number

    def observe(self, n: str, f: Fact) -> None:
        p = self.w.people[n]
        k = f.subject + "/" + f.property
        if k in p.observed and p.observed[k].event == f.source:
            return
        p.observed[k] = Memory(
            event=f.source,
            at=self.w.at,
            source=f.subject,
            kind="observed",
            text=f.property + " " + f.value,
        )
        if p.focus == k and f.source:
            p.plan = ""
            p.private = ""
            p.focus = ""
            self.wake(n, "The situation changed", f.source)

    def see(self, n: str) -> None:
        w = self.w
        for f in w.facts.values():
            if (
                f.subject == w.people[n].place
                or f.subject in w.goods
                and w.goods[f.subject].site == w.people[n].place
            ):
                self.observe(n, f)

    def fact(
        self, n: str, subject: str, prop: str, value: str, source: int, check: Check | None = None
    ) -> int:
        w = self.w
        k = subject + "/" + prop
        old = w.facts.get(k)
        if old and old.value == value:
            return self.emit(n, "unchanged", value, source, old.source, check=check)
        before = old.source if old else 0
        audience = nearby(w, w.people[n].place)
        i = self.emit(
            n,
            "check" if check else "fact",
            f"{subject} · {prop} · {value}",
            source,
            before,
            seen=audience,
            check=check,
        )
        w.facts[k] = Fact(
            subject=subject, property=prop, value=value, since=w.at, source=i, replaces=before
        )
        for name in audience:
            self.observe(name, w.facts[k])
        return i


def delay(p: Resident) -> int:
    from .state import H

    return (
        H
        * {
            "urgent": 6,
            "uneasy": 24 * (1 + p.reviews % 3),
            "steady": 168 if p.satisfaction < 0 else 336,
            "content": 672,
        }[p.outlook]
    )
