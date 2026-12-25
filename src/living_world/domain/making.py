"""Small artifacts are distinct property. A method prescribes work, never its outcome."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from pydantic import Field

from . import Invalid, Record
from .counts import increase

if TYPE_CHECKING:
    from .state import World


class Process(Record):
    skill: str
    materials: tuple[str, ...]
    hours: int
    form: str


PROCESSES = {
    "carve": Process(skill="build", materials=("wood", "boards"), hours=2, form="carving"),
    "shape": Process(skill="build", materials=("wood", "boards", "scrap"), hours=2, form="model"),
    "sew": Process(skill="sew", materials=("cloth",), hours=2, form="cover"),
    "fold": Process(skill="sew", materials=("cloth",), hours=1, form="folded cloth"),
    "braid": Process(skill="weave", materials=("wool", "cloth"), hours=2, form="cord"),
    "weave": Process(skill="weave", materials=("wool",), hours=3, form="cover"),
    "assemble": Process(skill="repair", materials=("parts", "scrap"), hours=2, form="assembly"),
}
FINISHES = {
    "line": ("cloth", "sew"),
    "bind": ("wool", "weave"),
    "mount": ("boards", "build"),
    "trim": ("scrap", "repair"),
}


def label(text: str) -> str:
    name = " ".join(text.casefold().split())
    if (
        not re.fullmatch(r"[a-z][a-z '-]{0,47}", name)
        or re.search(
            r"\b(?:and|then|now|to|from|by|for|with|using|out of|give|take|drop|steal|attack|make|as|into|grant|install|pay|until|before|after|get|so)\b",
            name,
        )
        or len(name.split()) > 6
    ):
        raise Invalid("Give the small item a short, unambiguous name.")
    return name


class Design(Record):
    name: str
    method: str
    material: str
    finish: str = ""

    def validate_terms(self) -> None:
        if (
            label(self.name) != self.name
            or self.method not in PROCESSES
            or self.material not in PROCESSES[self.method].materials
            or self.finish
            and self.finish not in FINISHES
        ):
            raise Invalid("Choose an ordinary process and suitable materials.")

    def inputs(self) -> dict[str, int]:
        self.validate_terms()
        parts = {self.material: 1}
        if self.finish:
            extra = FINISHES[self.finish][0]
            increase(parts, extra, 1)
        return parts

    @property
    def process(self) -> Process:
        return PROCESSES[self.method]

    @property
    def hours(self) -> int:
        return self.process.hours + int(bool(self.finish))

    def describe(self) -> str:
        text = f"{self.method} a {self.name} from {self.material}"
        if self.finish:
            text += f" and {self.finish} it with {FINISHES[self.finish][0]}"
        return text


class Piece(Record):
    origin: int
    source: int
    design: Design
    maker: str
    owner: str
    holder: str
    quality: int = Field(ge=0, le=5)
    condition: int = Field(ge=0)
    loan: int = 0
    installed: str = ""


class Inscription(Record):
    town: str
    site: str
    surface: str
    text: str
    observer: str
    source: int
    replaced: int = 0


class Workshop(Record):
    pieces: dict[int, Piece] = {}
    learned: dict[str, dict[str, int]] = {}
    inscriptions: list[Inscription] = []

    def check(self, w: World) -> None:
        for identity, x in self.pieces.items():
            x.design.validate_terms()
            if (
                not 0 < identity == x.origin <= x.source <= w.serial
                or x.maker not in w.people
                or x.owner not in w.people
                and x.owner not in w.towns
                or x.holder not in w.people
                and x.holder not in w.economy.stock
                or x.installed
                and (x.installed not in w.economy.homes or x.design.process.form != "cover")
            ):
                raise Invalid("Invalid artifact history or custody.")
        for n, book in self.learned.items():
            if n not in w.people or any(
                i not in self.pieces or self.pieces[i].design.name != name for name, i in book.items()
            ):
                raise Invalid("Missing method evidence.")
        for m in self.inscriptions:
            if (
                m.site not in w.ways.get(m.town, {})
                or m.observer not in w.people
                or not 0 < m.source <= w.serial
                or m.replaced
                and not m.source < m.replaced <= w.serial
            ):
                raise Invalid("Invalid local inscription.")
