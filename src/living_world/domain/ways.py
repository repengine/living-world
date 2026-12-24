"""Routes, scoped permissions and physical movement vocabulary."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Literal

from pydantic import Field

from . import Invalid, Record
from .perception import Boundary
from .resources import RoomOffer


class Invitation(Record):
    """The terms actually offered to a traveling household."""

    host: str
    home: str
    site: str
    guest: str
    consent: dict[str, int]
    escort: str = ""
    continuing: bool = False


class Party(Record):
    """A local escort, invited household or public muster for one journey."""

    leader: str
    others: list[str]
    source: int = Field(gt=0)
    destination: str
    invitation: Invitation | None = None
    local_stop: str = ""

    @property
    def members(self) -> list[str]:
        return [self.leader, *self.others]

    @property
    def guests(self) -> list[str]:
        if not self.invitation:
            return []
        return self.members if self.invitation.guest == self.leader else self.others


class Move(Record):
    """Permission or request bound before a change of residence."""

    @property
    def posted(self) -> bool:
        return self.kind == "request" and not self.home

    kind: Literal["request", "invited", "return", "rental", "title", "outside", "arrival", "ward"]
    guest: str
    home: str
    site: str
    town: str
    host: str = ""
    party: Party | None = None
    continuing: bool = False


class Way(Record):
    lines: dict[str, Boundary] = {}
    surfaces: list[str] = []
    minutes: int = Field(default=15, ge=1, le=1440)
    origins: list[str] = []
    directory: bool = False
    listed: bool = True
    closed_until: int = Field(default=0, ge=0)
    approach: str = ""
    protected: bool = False
    risk: int = Field(default=0, ge=0, le=4)
    skill: str = "climb"
    description: str = ""


class Upkeep(Record):
    """Work visible at a visited service, and whether I have already contributed."""

    method: Literal["build", "repair"]
    contributed: bool


class SupplyReport(Record):
    """A personal, dated estimate of the harvest still available at a source."""

    site: str
    day: int = Field(ge=0)
    source: int = Field(gt=0)
    available: int = Field(ge=0)
    # Supply at a service can include more than the raw source.
    service: int | None = Field(default=None, ge=0)
    rationed: bool = False
    work: dict[str, Upkeep] = {}


class PriceList(Record):
    """A person's view of one market at one instant."""

    site: str
    at: int = Field(ge=0)
    prices: dict[str, int]
    bids: dict[str, int]
    empty: list[str] = []
    source: int = Field(default=0, ge=0)


class RepairNeed(Record):
    """The damage a visitor saw before heading for the stalls."""

    who: str
    home: str = ""
    condition: int = Field(ge=0)
    source: int = Field(ge=0)

    @property
    def item(self) -> str:
        return self.home + " roof" if self.home else "clothes"


class RoomReport(Record):
    """What a sign actually announced, distinct from a reservation or current vacancy."""

    sign: str = ""
    offer: RoomOffer
    site: str
    at: int = Field(ge=0)
    source: int = Field(default=0, ge=0)
    places: int | None = Field(default=None, ge=0)
    dry: bool | None = None


class Directions(Record):
    """A resident's last information. A reported address can be out of date."""

    rooms: dict[str, RoomReport] = {}
    board: PriceList | None = None
    paths: dict[str, Way] = {}
    destinations: dict[str, str] = {}
    sources: dict[str, int] = {}
    seen: int = 0
    surveyed: dict[str, SupplyReport] = {}


class Permission(Record):
    use: Literal["enter", "mend"]
    person: str
    authority: str
    town: str
    subject: str
    expires: int
    source: int
    revoked: int = 0


def crossing(text: str, sites: Iterable[str]) -> str:
    """An approach without a unique reachable end cannot commit a movement."""
    match = re.fullmatch(
        r"(?:cross|traverse|(?:walk|climb|scramble|make my way) (?:over|across)) "
        r"(?:(?:the |a |an )?(?:(?:old|dangerous|broken|guarded|narrow|slippery|unstable) )*"
        r"(?:bridge|pass|beam|walkway|gate|road|ford|ridge|path|stairs|river|canal|span) )?"
        r"(?:to |into |towards? )?(?:the )?(.+)",
        text.strip(),
        re.I,
    )
    if not match:
        return ""
    candidates = [s for s in sites if match[1].casefold() == s.casefold()]
    if len(candidates) != 1:
        raise Invalid("Name one reachable destination for the crossing.")
    return candidates[0]


def expressive(text: str) -> bool:
    return bool(
        re.fullmatch(
            r"(?:sketch|sing|hum|whistle|stretch|sit|watch|wave|bow|smile|dance|whisper|tap|nod|listen)"
            r"(?: [\w’' -]{1,100})?",
            text,
            re.I,
        )
        and not re.search(r"\b(?:and|then|until|give|steal|take|kill|grant|force|attack)\b", text, re.I)
    )
