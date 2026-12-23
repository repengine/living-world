"""Persistent productive capacity, skill evidence and outstanding economic claims."""

from pydantic import Field

from ...domain import Record


class Component(Record):
    name: str
    condition: int = Field(ge=0, le=100)
    quality: int = Field(ge=1, le=100)
    defect: int = 0
    wear: int = 0
    repairer: str = ""
    source: int = 0


class Construction(Record):
    maker: str
    built: int
    parts: list[Component]
    last_service: int = -1


class Competence(Record):
    familiarity: int = 0
    understanding: int = 0
    judgment: int = 0
    potential: int = 100
    contexts: dict[str, int] = {}
    techniques: dict[str, int] = {}
    last_feedback: int = 0


class Observation(Record):
    condition: int = 100
    at: int
    source: int
    detail: str


class Mandate(Record):
    agent: str
    purpose: str
    ceiling: int
    active: bool = True
    source: int = 0


class Discrepancy(Record):
    by: str
    office: str
    amount: int
    source: int
    discovery: int = 0


class Charge(Record):
    act: str
    suspect: str
    scene: str
    source: int
    witnesses: list[str]
    lodged: dict[str, dict[str, int]] = {}
    verified: dict[str, int] = {}
    disposed: int = 0


class Material(Record):
    incidents: list[Charge] = []
    detention: dict[str, int] = {}
    retired: int = 0
    counterfeit: int = 0
    works: dict[str, Construction] = {}
    observations: dict[str, dict[str, Observation]] = {}
    skills: dict[str, dict[str, Competence]] = {}
    mandates: dict[str, Mandate] = {}
    diversions: list[Discrepancy] = []
    wages: dict[str, dict[str, int]] = {}
    tax: dict[str, int] = {}
    treasury: dict[str, str] = {}
    demand: dict[str, int] = {}
    prices: dict[str, dict[str, int]] = {}
    issued: int = 0
    base_cash: int = 0
    effects: dict[str, int] = {}
    last_day: int = -1
    estates: dict[str, str] = {}
    listings: dict[str, dict[str, int]] = {}
    paid: dict[str, int] = {}
    last_provision: int = -1
    arrears: dict[str, int] = {}
    withdrawn: list[str] = []
    turnover: dict[str, int] = {}
    hours: dict[str, int] = {}
    shortfalls: dict[str, int] = {}
