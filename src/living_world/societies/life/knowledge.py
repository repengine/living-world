"""What remains knowable after a witness leaves, a record vanishes or a fact changes."""

from ...domain import DAY, Invalid
from . import assets
from .contracts import Intention, Opportunity
from .world import Belief, Page, World


def learn(
    w: World, n: str, about: str, text: str, source: str, via: str, event: int, certainty: int
) -> None:
    if not (0 < event <= w.serial and w.people[n].alive and text.strip() and about.strip()):
        raise Invalid("Missing source or listener")
    notes = w.beliefs[n]
    if any(x.event == event for x in notes):
        return
    contrary = [x for x in notes if x.about == about and x.claim != text]
    for other in contrary:
        other.disputed = True
        if via == "seen":
            other.confidence = min(other.confidence, 20)
    notes.append(
        Belief(
            about=about,
            claim=text,
            source=source,
            via=via,
            at=w.at,
            event=event,
            confidence=certainty,
            disputed=bool(contrary) and via != "seen",
        )
    )
    if len(notes) > 48:
        notes.pop(min(range(len(notes)), key=lambda i: (notes[i].confidence, notes[i].at)))


def tell(w: World, n: str, listener: str, about: str, text: str, event: int) -> None:
    """Delivery is established by the speech or letter resolver, never a distant actor lookup."""
    bond = w.social.bonds.get(listener, {}).get(n)
    confidence = max(10, min(85, 45 + (bond.trust if bond else 0)))
    learn(w, listener, about, text, n, "heard", event, confidence)


def observe(w: World, n: str) -> None:
    p = w.people[n]
    if p.destination or not p.alive:
        return
    for f in w.facts.values():
        if f.subject != p.place and (f.subject not in w.goods or w.goods[f.subject].site != p.place):
            continue
        subject = f.subject + " " + f.property
        if any(
            x.about == subject and x.via == "seen" and x.at >= f.since and x.claim == f.value
            for x in w.beliefs[n]
        ):
            continue
        event = w.emit(n, "observed", f"{subject} · {f.value}", causes=[f.source])
        learn(w, n, subject, f.value, n, "seen", event, 98)


def visible(w: World, n: str) -> list[Page]:
    p = w.people[n]
    return [
        x
        for x in w.pages
        if not p.destination and x.place == p.place and (x.public or x.owner == n) and x.condition > 0
    ]


def write(
    w: World,
    n: str,
    title: str,
    about: str,
    claim: str,
    language: str = "common",
    *,
    public: bool = False,
    attributed: str = "",
    source: int = 0,
) -> Page:
    p = w.people[n]
    if (
        not p.alive
        or p.destination
        or language not in w.literacy[n]
        or not all(x.strip() for x in (title, about, claim))
        or any(x.title == title for x in visible(w, n))
    ):
        raise Invalid("Cannot make that record here")
    i = w.emit(n, "written", f"{title} · {claim}", causes=[source])
    page = Page(
        title=title,
        author=n,
        owner=n,
        place=p.place,
        language=language,
        claim=claim,
        about=about,
        source=i,
        written=w.at,
        original=i,
        public=public,
        attributed=attributed or n,
        technical=assets.knows(w, n, about, claim),
    )
    w.pages.append(page)
    return page


def read(w: World, n: str, title: str, *, copy_as: str = "", language: str = "") -> None:
    candidates = [x for x in visible(w, n) if x.title == title]
    if len(candidates) != 1:
        raise Invalid("The record is unavailable or ambiguous")
    page = candidates[0]
    if page.language not in w.literacy[n] or (language and language not in w.literacy[n]):
        raise Invalid("Cannot translate this language")
    text = page.claim
    if page.condition < 35:
        text = text[: max(1, len(text) * page.condition // 35)] + " […]"
    event = w.emit(n, "read", f"{title}, signed {page.attributed} · {text}", causes=[page.source])
    learn(w, n, page.about, text, page.attributed, "read", event, 55 if page.condition >= 35 else 20)
    if page.technical and text == page.claim:
        assets.study(w, n, page.about, text, event)
    if copy_as:
        copy = write(
            w,
            n,
            copy_as,
            page.about,
            text,
            language or page.language,
            source=event,
            attributed=page.attributed,
        )
        copy.original = page.original
        copy.technical = page.technical and text == page.claim


def daily(w: World) -> None:
    for n, notes in w.beliefs.items():
        if not w.people[n].alive:
            continue
        for x in notes:
            if w.at - x.at >= w.config.memory_days * DAY:
                x.confidence = max(0, x.confidence - (2 if x.via == "seen" else 4))
        notes[:] = [x for x in notes if x.confidence]
    for page in w.pages:
        if not page.condition:
            continue
        wear = (
            w.config.rain_wear
            if w.weather[w.sites[page.place]] in {"rain", "storm"}
            else w.config.ordinary_wear
        )
        if page.place == "Hall" and "record book" in w.titles:
            wear += int(w.titles["record book"].condition < 40) * 2
        page.condition = max(0, page.condition - wear)
        if not page.condition:
            w.emit("", "illegible", page.title, [], [page.source])


def context(w: World, n: str) -> str:
    return "\n".join(
        f"Day {x.at // DAY + 1}, {x.via} ({x.source}), {'disputed' if x.disputed else 'uncertain' if x.confidence < 60 else 'likely'}: {x.about} — {x.claim[:150]}"
        for x in w.beliefs[n][-4:]
    )


def options(w: World, n: str) -> list[Opportunity]:
    choices = [
        Opportunity(kind="read", owner="knowledge", item=x.title, site=x.place, cause=x.source)
        for x in visible(w, n)
        if x.language in w.literacy[n]
        and not any(k.about == x.about and k.at >= x.written and k.via == "read" for k in w.beliefs[n])
    ]
    if w.literacy[n] and w.beliefs[n]:
        last = w.beliefs[n][-1]
        if not any(x.author == n and x.about == last.about and x.claim == last.claim for x in w.pages):
            choices.append(
                Opportunity(
                    kind="write",
                    owner="knowledge",
                    item=last.about,
                    site=w.people[n].place,
                    cause=last.event,
                )
            )
    return choices


def apply(w: World, n: str, a: Intention) -> None:
    if a.kind == "read":
        read(w, n, a.item)
    elif a.kind == "copy":
        read(w, n, a.item, copy_as=a.text, language=a.target)
    elif a.kind == "write":
        write(w, n, f"{n} · {a.item} · {w.at}", a.item, a.text, source=a.cause, public=True)
    else:
        raise Invalid("Unknown document operation")
