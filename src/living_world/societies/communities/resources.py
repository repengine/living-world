"""Versioned geography, industrial capital and conserved accounts for community worlds."""

from typing import Literal

from ...domain import Record


class Resource(Record):
    name: str
    location: str
    stock: int
    limit: int
    growth: int
    drawn: int = 0
    recovered: int = 0


class Territory(Record):
    resources: dict[str, Resource]
    harbor: str = ""
    waterway: str
    travel_days: int
    capacity: int
    farmland: int


class Field(Record):
    town: str
    owner: str
    strips: int
    soil: int = 80
    sown: int = 0
    growth: int = 0
    tended: int = 0
    last_crop: int = -1
    tended_day: int = -1
    rotation: int = -1
    previous: int = 0


class Asset(Record):
    town: str
    owner: str
    tool: str
    maker: str
    quality: int
    condition: int
    original: int
    source: int = 0


class Home(Record):
    town: str
    delegate: str
    pooled: bool = True
    rent: int = 0
    owner: str = ""
    reserve: int = 2
    capacity: int = 36


class Market(Record):
    delegate: str
    prices: dict[str, int] = {}
    unfilled: dict[str, int] = {}
    traded: dict[str, int] = {}
    bids: dict[str, int] = {}
    output: dict[str, int] = {}
    needs: dict[str, int] = {}
    capacity: int = 320
    throughput: int = 0
    food_loss: int = 0
    casualties: int = 0
    fallback: dict[str, int] = {}
    last: dict[str, int] = {}


class Cargo(Record):
    sender: str
    buyer: str
    route: str
    agent: str
    item: str
    units: int
    paid: int
    due: int
    sent: int
    source: int


class Lease(Record):
    employer: str
    worker: str
    task: str
    hours: int
    wage: int
    due: int
    source: int


class Economy(Record):
    version: Literal[1] = 1
    stock: dict[str, dict[str, int]] = {}
    cash: dict[str, int] = {}
    opening: dict[str, int] = {}
    produced: dict[str, int] = {}
    consumed: dict[str, int] = {}
    spoiled: dict[str, int] = {}
    land: dict[str, Territory] = {}
    fields: dict[str, Field] = {}
    assets: dict[str, Asset] = {}
    homes: dict[str, Home] = {}
    markets: dict[str, Market] = {}
    freight: list[Cargo] = []
    demand: dict[str, int] = {}
    contracts: list[Lease] = []
    arrears: dict[str, dict[str, int]] = {}
    lapsed: dict[str, int] = {}
    experience: dict[str, dict[str, int]] = {}
    methods: dict[str, list[str]] = {}
    rations: dict[str, int] = {}
    danger: dict[str, int] = {}
    work: dict[str, int] = {}
    last_day: int = -1
    endowed: dict[str, int] = {}
    flows: dict[str, int] = {}
    deliveries: dict[str, int] = {}
    outside_sold: dict[str, int] = {}
    lost_crops: int = 0
    loan_due: dict[str, dict[str, int]] = {}
    defaulted: dict[str, dict[str, int]] = {}
    tools: dict[str, str] = {}
    task_log: dict[str, dict[str, int]] = {}
    enrollment: dict[str, int] = {}
    pledge: dict[str, bool] = {}
    payroll: dict[str, int] = {}
    ration_days: int = 0
    missed_meals: int = 0
    hunger_deaths: int = 0
    outside_routes: dict[str, int] = {}
    route_day: int = -1
    route_load: dict[str, int] = {}
    routes: dict[str, int] = {}
    last_harvest: dict[str, int] = {}
    eaten: dict[str, int] = {}
    relief: dict[str, int] = {}
    wages: dict[str, int] = {}
    days_worked: dict[str, int] = {}
    in_kind: dict[str, int] = {}
    impairment: dict[str, int] = {}
