"""Founding locations belong to the setting. There are no alternative movement rules."""

from pydantic import TypeAdapter

from ..domain import Invalid, Record
from ..domain.perception import Reach
from ..domain.state import DATA, World
from ..domain.ways import Way


class District(Record):
    services: dict[str, str]
    homes: dict[str, str]
    fields: str = ""
    resources: dict[str, str] = {}
    equipment: dict[str, str] = {}
    assembly: str = ""

    def start(self, home: str) -> str:
        return self.assembly or self.homes[home]

    def place(self, w: World, town: str) -> None:
        e = w.economy
        for name, site in self.homes.items():
            if name not in e.homes or e.homes[name].town != town:
                raise Invalid("No such residence in this settlement.")
            e.homes[name].site = site
        for field in e.fields.values():
            if field.town == town and self.fields:
                field.site = self.fields
        for key, site in self.resources.items():
            raw = e.land[town].resources.get(key)
            if not raw or raw.service:
                raise Invalid("Give an independent source a location or move its service.")
            raw.location = site
        for name, site in self.equipment.items():
            if name not in e.assets or e.assets[name].town != town:
                raise Invalid("No such equipment in this settlement.")
            e.assets[name].site = site


class Layout(Record):
    reach: Reach
    label: str
    ways: dict[str, Way]
    towns: dict[str, District]


def layouts() -> dict[str, Layout]:
    return TypeAdapter(dict[str, Layout]).validate_json((DATA / "locations.json").read_bytes())


def select(key: str) -> Layout:
    if result := layouts().get(key):
        return result
    raise Invalid("Choose a settlement layout.")
