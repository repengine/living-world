"""Player wording for obtaining supplies and offering them to a present person."""

import re

from ..domain.accounts import room
from ..domain.participation import Delivery
from ..domain.presence import can_work, together
from ..domain.requests import RequestMemory
from ..domain.resources import PACK
from ..domain.state import H, Invalid, Task, World
from . import assistance, attendance, errands, itineraries, prices, request_news


def suggestions(w: World, n: str, request: RequestMemory) -> list[str]:
    if not request_news.can_offer(w, n, request):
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
            delivery = assistance.order(request, deadline=request.due)
            for source in errands.make_offers(
                w, n, request.item, request.amount, delivery, routine=False
            ):
                task = source.task
                if task.handoff_units <= direct:
                    continue
                try:
                    steps = errands.stops(w, task, preview=True)
                    itineraries.estimate(w, n, steps, due=request.due, preview=True)
                except Invalid:
                    continue
                out.append(
                    f"answer by making {task.handoff_units} {request.item} for {k} using {task.item}"
                )
    out.append("refuse " + k)
    return out


def parse(w: World, n: str, text: str) -> Task | None:
    # A shopper or carrier can choose to make a gift despite a pending request.
    # Only an explicit answer binds its terms and identifies the prior request.
    answer = text.startswith("answer by ")
    if response := re.fullmatch(r"answer by (bringing|buying|making) (.+)", text):
        action = {"bringing": "bring", "buying": "buy", "making": "make"}
        text = action[response[1]] + " " + response[2]
    skill = ""
    if draw := re.fullmatch(r"bring (\d+) water (?:to|for) ([\w -]+)", text):
        units, name = draw.groups()
        verb, item, limit = "carry", "water", 0
    elif buy := re.fullmatch(r"buy (\d+) ([\w -]+?) for ([\w -]+?) up to (\d+) coins?", text):
        units, item, name, maximum = buy.groups()
        verb, limit = "buy", int(maximum)
        if not limit:
            raise Invalid("Choose a recipient here, a quantity and a spending limit.")
    elif make := re.fullmatch(r"make (\d+) ([\w -]+?) for ([\w -]+?) using ([\w-]+)", text):
        units, item, name, skill = make.groups()
        verb, limit = "work", 0
    elif answer:
        raise Invalid("Choose how to collect supplies for the requester.")
    else:
        return None
    k = next((other for other in w.people if other.casefold() == name and together(w, n, other)), "")
    if not k or not int(units):
        raise Invalid("Choose a recipient here and an amount to bring.")
    if answer:
        if (
            not (a := w.people[n].requests.get(k))
            or a.item != item
            or int(units) > a.amount
            or not request_news.can_offer(w, n, a)
        ):
            raise Invalid("Choose the supplies and amount still requested.")
        request = assistance.order(a, deadline=a.due, budget=limit)
    else:
        request = Delivery(recipient=k, method="carry" if verb == "carry" else "give", budget=limit)
    if skill:
        return errands.making(n, skill, item, int(units), request, routine=False)
    return Task(actor=n, verb=verb, item=item, units=int(units), delivery=request)
