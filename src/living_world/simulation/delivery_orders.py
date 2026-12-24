"""Player wording for obtaining supplies and offering them to a present person."""

import re

from ..domain.accounts import room
from ..domain.participation import Delivery
from ..domain.presence import can_answer, can_work, together
from ..domain.resources import PACK
from ..domain.state import Appeal, H, Invalid, Task, World
from . import assistance, attendance, prices


def suggestions(w: World, n: str, request: Appeal) -> list[str]:
    if not can_answer(w, request, n) or n in request.refused or n in request.informed:
        return []
    out = []
    k = request.person
    direct, _ = assistance.direct_supply(w, request, n)
    if direct:
        out.append(f"answer {direct} {request.item} {k}")
    if direct < request.amount and can_work(w, n) and request.due - w.at >= H + attendance.HANDOFF:
        if request.item == "water":
            qty = min(request.amount, room(w, n), room(w, k))
            if qty > direct:
                out.append(f"answer by bringing {qty} water to {k}")
        elif request.item != "coins":
            price = max(1, prices.estimate(w, n, request.item))
            qty = min(request.amount, w.people[n].coins // price, PACK)
            if qty > direct:
                out.append(f"answer by buying {qty} {request.item} for {k} up to {qty * price} coins")
    out.append("refuse " + k)
    return out


def parse(w: World, n: str, text: str) -> Task | None:
    # A shopper or carrier can choose to make a gift despite a pending request.
    # Only an explicit answer binds its terms and identifies the prior request.
    answer = False
    if response := re.fullmatch(r"answer by (bring|buy)ing (.+)", text):
        text = response[1] + " " + response[2]
        answer = True
    if draw := re.fullmatch(r"bring (\d+) water (?:to|for) ([\w -]+)", text):
        units, name = draw.groups()
        verb, item, limit = "carry", "water", 0
    elif buy := re.fullmatch(r"buy (\d+) ([\w -]+?) for ([\w -]+?) up to (\d+) coins?", text):
        units, item, name, maximum = buy.groups()
        verb, limit = "buy", int(maximum)
        if not limit:
            raise Invalid("Choose a recipient here, a quantity and a spending limit.")
    elif answer:
        raise Invalid("Choose how to collect supplies for the requester.")
    else:
        return None
    k = next((other for other in w.people if other.casefold() == name and together(w, n, other)), "")
    if not k or not int(units):
        raise Invalid("Choose a recipient here and an amount to bring.")
    if answer:
        if (
            not (a := w.appeals.get(k))
            or a.item != item
            or int(units) > a.amount
            or not can_answer(w, a, n)
        ):
            raise Invalid("Choose the supplies and amount still requested.")
        request = assistance.order(a, deadline=a.due, budget=limit)
    else:
        request = Delivery(recipient=k, method="carry" if verb == "carry" else "give", budget=limit)
    return Task(actor=n, verb=verb, item=item, units=int(units), delivery=request)
