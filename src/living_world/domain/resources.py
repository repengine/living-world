"""Versioned geography, industrial capital and conserved accounts for community worlds."""

from typing import Literal

from pydantic import ConfigDict, NonNegativeInt, PositiveInt

from ..domain import Record
from .expectations import Expectation
from .recovery import Recovery
from .shipments import FreightReport, Shipments

PACK = 12
JAR = 3
PANTRY = 8


class Batch(Record):
    """One material operation with an identified payer, method and workspace."""

    worker: str
    skill: str
    account: str
    town: str
    hours: int
    rank: int
    improvised: bool
    detail: str
    station: str = ""
    equipment_source: int = 0
    plot: str = ""
    stage: str = ""
    price: dict[str, int] = {}
    inputs: dict[str, int] = {}
    implements: dict[str, int] = {}
    providers: dict[str, str] = {}
    raw: dict[str, int] = {}
    # Living capital must be available, but is not consumed by this operation.
    requires: dict[str, int] = {}
    outputs: dict[str, int] = {}
    seed: int = 0
    grain: int = 0
    payer: str = ""
    wage: int = 0
    employer: str = ""
    authority: int = 0
    approval: int = 0
    appointment: str = ""
    privilege: str = ""
    premium: int = 0
    period: int = -1
    entitlement: int = 0
    container: str = ""
    # Water collected at an earlier stop travels in the worker's own jar.
    carried_water: int = 0

    @property
    def store(self) -> str:
        return self.container or self.account

    def places(self) -> list[str]:
        return [k for k in (self.plot, self.station) if k]

    @property
    def lender(self) -> str:
        """An employer can provide materials without lending personal equipment."""
        return self.account if self.account == self.town + " market" else self.worker

    def supplies(self, *, consumed_only: bool = False) -> dict[str, dict[str, int]]:
        result: dict[str, dict[str, int]] = {self.account: {}}
        for item, qty in self.inputs.items():
            owner = self.providers.get(item, self.account)
            result.setdefault(owner, {})[item] = qty
        for item, qty in self.price.items():
            result[self.account][item] = result[self.account].get(item, 0) + qty
        if self.seed:
            result[self.town + " seed"] = {"grain": self.seed}
        if self.grain:
            result[self.account]["grain"] = self.grain
        if not consumed_only:
            for item, qty in self.implements.items():
                held = result.setdefault(self.lender, {})
                held[item] = held.get(item, 0) + qty
        if self.container:
            contents: dict[str, int] = {}
            for row in result.values():
                for k, qty in row.items():
                    contents[k] = contents.get(k, 0) + qty
            return {self.container: contents}
        return result


class Resource(Record):
    name: str
    # A source occupies a particular site or shares a service address.
    feature: str
    location: str = ""
    service: str = ""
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
    site: str
    town: str
    owner: str
    strips: int
    soil: int = 80
    sown: int = 0
    growth: int = 0
    tended: int = 0
    last_crop: int = -1
    harvest_event: int = 0
    tended_day: int = -1
    rotation: int = -1
    previous: int = 0


class Implement(Record):
    """Units lent to one operation and returned intact with its output."""

    methods: dict[str, PositiveInt]
    personal: NonNegativeInt = 0
    market: NonNegativeInt = 0
    price: PositiveInt


class Equipment(Record):
    """The kind of fitted equipment a method can use. A label only identifies an opening asset."""

    tool: str
    label: str = ""
    shared: bool = False


class Asset(Record):
    site: str = ""  # Fixed equipment
    depot: str = ""  # Portable equipment awaiting collection
    town: str
    owner: str
    tool: str
    maker: str
    quality: int
    condition: int
    original: int
    source: int = 0

    @property
    def carried(self) -> bool:
        return self.tool != "roof" and not self.site and not self.depot and bool(self.original)


class RoomOffer(Record):
    """Standing authorization to sell overnight use. The signatory retains title."""

    model_config = ConfigDict(frozen=True)
    host: str
    fee: PositiveInt
    source: NonNegativeInt


class Home(Record):
    town: str
    site: str
    delegate: str
    pooled: bool = True
    rent: NonNegativeInt = 0
    tenant: str = ""
    next_rent: NonNegativeInt = 0
    rent_fund: str = ""
    owner: str = ""
    served: int = 0
    reserve: int = 2
    sign: str = ""
    offer: RoomOffer | None = None
    beds: NonNegativeInt = 4
    pantry_capacity: NonNegativeInt = 36


class Allowance(Record):
    author: str
    agent: str = ""
    signed: int = 0
    expires: int
    limit: int
    committed: int = 0
    revoked: bool = False


class AccountLine(Record):
    event: int
    at: int
    text: str


class Quote(Record):
    """A specific affordable quantity on a posted bid or ask."""

    town: str
    item: str
    requested: int
    affordable: int
    amount: int
    price: int
    seller: str
    buyer: str
    payer: str
    issuer: str

    def holds(self) -> dict[str, dict[str, int]]:
        if not self.amount:
            return {}
        return {self.seller: {self.item: self.amount}, self.payer: {"coins": self.price * self.amount}}


class ProductionEntry(Record):
    event: PositiveInt
    at: NonNegativeInt
    received: dict[str, PositiveInt]


class Posting(Record):
    """A signed offer at one market. Distributed copies outlive a change of mind."""

    town: str
    author: str
    mandate: NonNegativeInt
    source: NonNegativeInt
    sent: NonNegativeInt
    expires: PositiveInt
    demand: dict[str, NonNegativeInt]
    committed: dict[str, PositiveInt] = {}
    surplus: dict[str, NonNegativeInt]
    bids: dict[str, PositiveInt]

    def remaining(self, item: str) -> int:
        """The live ceiling can fall before the buyer hears about a departure."""
        return self.demand.get(item, 0) - self.committed.get(item, 0)


type Quotation = Literal["counter", "accept", "decline", "withdraw"]


class Revision(Record):
    """An answer to one line of a particular pair of signed postings."""

    item: str
    reply: Quotation | Literal["statement"]
    request: NonNegativeInt
    sale: NonNegativeInt
    units: PositiveInt
    price: PositiveInt
    sent: NonNegativeInt
    expires: PositiveInt
    source: PositiveInt
    answers: NonNegativeInt = 0
    tariff: NonNegativeInt = 0
    releases: dict[PositiveInt, PositiveInt] = {}

    def account(self) -> str:
        sent = sum(self.releases.values())
        charge = sent * self.price + len(self.releases) * self.tariff
        return f"{sent} of {self.units} {self.item} dispatched for {charge} coins including toll. {self.units - sent} unfilled."


class Circular(Record):
    destination: str
    terms: Posting
    due: PositiveInt
    receipt: NonNegativeInt = 0
    revision: Revision | None = None

    @property
    def source(self) -> int:
        return self.revision.source if self.revision else self.terms.source

    @property
    def sent(self) -> int:
        return self.revision.sent if self.revision else self.terms.sent

    @property
    def expires(self) -> int:
        return self.revision.expires if self.revision else self.terms.expires


class Market(Record):
    inbound: dict[int, FreightReport] = {}
    posting: Posting | None = None
    news: dict[str, Circular] = {}
    correspondence: list[Circular] = []
    considered: dict[int, int] = {}
    filled: dict[PositiveInt, dict[PositiveInt, PositiveInt]] = {}
    production: list[ProductionEntry] = []
    issues: dict[int, dict[str, int]] = {}
    carts: dict[str, int] = {}
    receipts: list[AccountLine] = []
    delegate: str
    suspended: bool = False
    mandate_author: str = ""
    standing_loads: int = 0
    last_loading: int = -1
    trading_day: int = -1
    mandate_source: int = 0
    prices: dict[str, int] = {}
    unmet: dict[str, int] = {}
    unfilled: dict[str, int] = {}
    traded: dict[str, int] = {}
    bids: dict[str, int] = {}
    output: dict[str, int] = {}
    needs: dict[str, int] = {}
    capacity: int = 320
    throughput: int = -1
    meal_offer: int = 0
    food_loss: int = 0
    casualties: int = 0
    fallback: dict[str, int] = {}
    last: dict[str, int] = {}


class TradeReview(Record):
    """Scope of today's trading visit. Individual letters cannot authorize unrelated work."""

    regular: bool
    approvals: list[PositiveInt] = []
    replacements: dict[PositiveInt, PositiveInt] = {}


class Consignment(Record):
    """One accepted bid. Cargo does not exist until the loading work finishes."""

    seller: str
    buyer: str
    payer: str
    item: str
    units: int
    price: int
    tariff: int
    store: str = ""
    recipient: str = ""
    mandate: int = 0
    receipt: NonNegativeInt = 0
    amendment: NonNegativeInt = 0
    rate: NonNegativeInt = 0
    acceptance: int = -1
    offer: int = -1

    @property
    def route(self) -> Literal["road", "outside"]:
        return "outside" if "outside" in {self.seller, self.buyer} else "road"


# Expiry day, then the receipt that last identified these particular goods.
# Zero is the unrecorded origin of starting stock or external additions.
type Dates = dict[int, dict[int, int]]
type StockDates = dict[str, dict[str, Dates]]


class Storage(Record):
    """The exposed lifetime is measured in complete days after production."""

    lifetime: PositiveInt | None = None
    rate: PositiveInt
    period: PositiveInt = 1
    capacity: PositiveInt = 1
    divisor: PositiveInt = 1


class Cargo(Record):
    dates: Dates = {}
    destination: str
    site: str
    sender: str
    buyer: str
    route: Literal["road", "outside"]
    agent: str
    item: str
    units: int
    paid: int
    held: bool = False
    due: int
    sent: int
    source: int


class Lease(Record):
    town: str
    site: str
    employer: str
    worker: str
    task: str
    wage: int
    due: int
    source: int


class Payable(Record):
    """An allowance has no worker. An heir may own a worker's unpaid claim."""

    worker: str
    amount: int


class Settlement(Record):
    """One change to a particular entitlement, regardless of who later owns it."""

    performance: int
    payer: str
    recipient: str
    stage: Literal["awaiting delivery", "due", "cash", "redemption", "succession", "lapsed"]
    balance: int
    coins: int = 0
    redeemed: int = 0
    lapsed: int = 0


class Release(Record):
    """The decision authorizing a pickup and its distinct funding channels."""

    official: str = ""
    author: str = ""
    signed: int = 0
    approved: int = 0
    public: NonNegativeInt = 0
    donated: NonNegativeInt = 0
    donor: str = ""
    offer: int = 0
    day: int


class Parcel(Record):
    """Held goods plus any additional collection, with a named owner and destination."""

    beneficiary: str
    held: int = 0
    purchased: int = 0
    earned: int = 0
    claims: dict[int, int] = {}
    barter: int = 0
    issuer: str = ""
    price: int = 0

    def amount(self) -> int:
        return self.held + self.purchased + self.earned + self.barter


class MarketVisit(Record):
    """The offer observed at one actual stall, before this person's claim."""

    model_config = ConfigDict(frozen=True)

    town: str
    site: str
    at: int
    price: int
    stock: int
    funds: int
    private: int
    consumed: int


class Access(Record):
    """First consideration, optional sight of a stall, and deliveries by channel."""

    market: MarketVisit | None = None
    funds: int
    willing: bool
    able: bool
    purchased: int = 0
    pantry: int = 0
    household: int = 0
    guardian: int = 0
    earned: int = 0
    given: int = 0
    bartered: int = 0
    public: int = 0
    donated: int = 0
    public_stock: int = 0
    public_funds: int = 0
    inquiry: int = 0
    requests: list[int] = []
    limits: list[str] = []


class Exposure(Record):
    day: int
    town: str
    home: str
    age: int
    wealth: str
    required: int
    intended: int
    eaten: int
    drink_required: int
    drank: int
    delivered_by: str = ""
    missed: int
    missed_drinks: int
    hunger: int
    thirst: int
    ill: bool
    health: int
    traveler: bool
    access: Access | None = None
    prior_health: int = 0
    harm: int = 0
    mechanism: str = ""
    sheltered: bool = True
    clothing: int = 0
    cold_hours: int = 0
    rest: Recovery | None = None
    sleep_loss: NonNegativeInt = 0
    cared_hours: int = 0
    food_injury: int = 0
    water_injury: int = 0
    limits: list[str] = []
    source: int = 0


class Totals(Record):
    days: int = 0
    required: int = 0
    eaten: int = 0
    missed: int = 0
    drink_required: int = 0
    drank: int = 0
    missed_drinks: int = 0


class KitchenStep(Record):
    """Begin includes collection. Finish includes bringing the output to the market."""

    processed: int
    walking: int
    effort: int
    cart: str
    drawn: int
    implements: dict[str, int]
    worker: str
    skill: str
    station: str
    begin: int
    finish: int
    inputs: dict[str, int]
    water: int
    outputs: dict[str, int]
    wage: int


class Stores(Record):
    at: int
    until: int
    promised_hours: int = 0
    held: dict[str, int] = {}
    kitchen: list[KitchenStep] = []
    timely: int = 0
    intended: int = 0
    carried: int = 0
    day: int
    population: int
    dependents: int
    workers: int
    hours: int
    ill: int
    food: int
    pantries: int
    grain: int
    flour: int
    fish: int
    seed: int
    fuel: int
    reserve: int
    water: int
    withdrawals: int
    spoiled: int
    pending: dict[str, int]
    first_delivery: int
    price: int
    cash: int
    claims: int
    purchasing_power: int
    millers: int
    cooks: int
    processable: int
    ready: int
    limits: list[str]


class WaterClaim(Record):
    """Water is measured separately from dry goods. Pending trips are still at the source."""

    draw: int
    servings: dict[str, int] = {}
    shared: int = 0
    recipient: str = ""
    household: bool = False


class Waterworks(Record):
    site: str
    owner: str
    town: str
    flow: int
    remaining: int
    source: int
    condition: int = 0
    stored: int = 0
    captured: int = 0
    drawn: int = 0
    lost: int = 0
    last_work: int = -1
    maintainers: list[str] = []

    def needs_repair(self) -> bool:
        return not self.remaining and self.condition <= 5


class Load(Record):
    """Supplies under another party's title. An interrupted trip still has a carrier."""

    source: int
    authority: int
    author: str
    order: Batch | None = None
    expectation: Expectation | None = None
    town: str
    manifest: dict[str, int] = {}
    outbound: bool = False
    capacity: int
    cart: str = ""
    performance: int = 0
    seed: int = 0

    @property
    def account(self) -> str:
        return f"load {self.source}"


class Economy(Record):
    loads: dict[str, Load] = {}
    hiring: dict[str, Allowance] = {}
    relief_authority: dict[str, Allowance] = {}
    occupied: dict[str, str] = {}
    version: Literal[1] = 1
    stock: dict[str, dict[str, int]] = {}
    cash: dict[str, int] = {}
    opening: dict[str, int] = {}
    produced: dict[str, int] = {}
    consumed: dict[str, int] = {}
    spoiled: dict[str, int] = {}
    storage: dict[str, Storage] = {}
    equipment: dict[str, Equipment] = {}
    implements: dict[str, Implement] = {}
    dates: StockDates = {}
    # Outstanding receipts span stores, reservations and freight, irrespective of owner.
    outstanding: dict[str, Dates] = {}
    land: dict[str, Territory] = {}
    fields: dict[str, Field] = {}
    assets: dict[str, Asset] = {}
    homes: dict[str, Home] = {}
    markets: dict[str, Market] = {}
    freight: list[Cargo] = []

    circulars: list[Circular] = []
    demand: dict[str, int] = {}
    contracts: list[Lease] = []
    # payer -> current creditor -> performance event -> outstanding claim
    payables: dict[str, dict[str, dict[int, Payable]]] = {}

    def owed(self, payer: str, creditor: str) -> int:
        return sum(bill.amount for bill in self.payables.get(payer, {}).get(creditor, {}).values())

    @property
    def arrears(self) -> dict[str, dict[str, int]]:
        return {
            payer: {name: self.owed(payer, name) for name in creditors}
            for payer, creditors in self.payables.items()
        }

    lapsed: dict[str, int] = {}
    experience: dict[str, dict[str, int]] = {}
    last_experience: dict[str, int] = {}
    familiar: list[str] = []
    methods: dict[str, list[str]] = {}
    rations: dict[str, int] = {}
    danger: dict[str, int] = {}
    work: dict[str, int] = {}
    last_day: int = -1
    endowed: dict[str, int] = {}
    flows: dict[str, int] = {}
    shipments: Shipments = Shipments()

    @property
    def deliveries(self) -> dict[str, int]:
        return self.shipments.delivered

    @property
    def outside_sold(self) -> dict[str, int]:
        return self.shipments.imports.sent

    @property
    def routes(self) -> dict[str, int]:
        return self.shipments.routes

    lost_crops: int = 0
    loan_due: dict[str, dict[str, int]] = {}  # absolute seconds
    loan_source: dict[str, dict[str, int]] = {}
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
    last_harvest: dict[str, int] = {}
    eaten: dict[str, int] = {}
    relief: dict[str, int] = {}
    wages: dict[str, int] = {}
    days_worked: dict[str, int] = {}
    in_kind: dict[str, int] = {}
    impairment: dict[str, int] = {}
    dehydrated: dict[str, int] = {}
    injury: dict[str, int] = {}
    rollups: dict[str, Totals] = {}
    exposures: dict[str, Exposure] = {}
    deaths_by_cause: dict[str, int] = {}
    morning: dict[str, Stores] = {}
    previous_morning: dict[str, Stores] = {}
    closing: dict[str, Stores] = {}
    before: dict[str, Stores] = {}
    before_meals: dict[str, Stores] = {}
    access: dict[str, Access] = {}
    after: dict[str, Stores] = {}
    relief_line: dict[str, int] = {}
    required_meals: int = 0
    drink_days: int = 0
    missed_drinks: int = 0
    away_days: int = 0
    water_until: dict[str, int] = {}
    projects: dict[str, Waterworks] = {}
    jar: dict[str, int] = {}
    cisterns: dict[str, int] = {}
    water_used: dict[str, int] = {}
    drink_credit: dict[str, int] = {}
    delivered_by: dict[str, str] = {}
    trips: dict[str, int] = {}
    collected: int = 0
    spilled: int = 0
    consumed_water: int = 0
    conserved: dict[str, bool] = {}
    water_line: dict[str, int] = {}
    food_line: dict[str, int] = {}
    denied_work: dict[str, int] = {}
    water_limits: dict[str, str] = {}
    water_obstacles: dict[str, list[str]] = {}
    aid_source: dict[str, int] = {}
    donate: dict[str, bool] = {}
    cultivate: dict[str, bool] = {}
    sequence: int = 0
    work_lost: dict[str, int] = {}
    travelers: dict[str, int] = {}
