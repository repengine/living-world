"""Negotiation is a sequence of independent acts. Institutions never get a turn."""

from ...domain import DAY
from .events import Chronicle
from .state import SPECIES, Choice, Exchange, H
from .views import inbox, present


class Social(Chronicle):
    def send(self, n: str, c: Choice, source: int, motion: int = 0) -> bool:
        w = self.w
        p = w.people[n]
        t = c.target
        if t not in w.people or t == n:
            return False
        q = w.people[t]
        local = present(q, p.place) and present(p, p.place)
        if (
            not local
            and not motion
            and not (
                c.office in w.offices
                and n in w.offices[c.office].members
                and t in w.offices[c.office].members
            )
            and t not in p.ties
            and t not in p.opinions
            and not any(m.source == t for m in p.recent)
        ):
            return False
        if any(
            x.sender == n
            and x.recipient == t
            and x.status in ("sent", "delivered")
            and x.terms.speech == c.speech
            for x in w.letters
        ):
            return False
        fingerprint = t + " " + c.speech.strip().casefold()
        if p.recent_messages.get(fingerprint, -DAY) > w.at - 6 * H:
            return False
        p.recent_messages[fingerprint] = w.at
        distance = 0 if local else H if w.sites[p.place] == w.sites[q.place] else 12 * H
        i = self.emit(n, "sent", f"To {t} · {c.act} · {c.speech}", source)
        w.letters.append(
            Exchange(
                sender=n,
                recipient=t,
                terms=c,
                cause=i,
                delivery=w.at + distance,
                expires=w.at + distance + 2 * DAY,
                motion=motion,
                channel="speech" if local else "letter",
            )
        )
        return True

    def mail(self) -> None:
        w = self.w
        keep = []
        for x in w.letters:
            n = x.recipient
            p = w.people[n]
            if x.status in ("delivered", "sent"):
                if x.expires <= w.at:
                    x.status = "expired"
                    self.emit(n, "expired", x.terms.speech, x.cause, seen=[n] if x.delivered else [])
                elif x.delivery <= w.at and x.status == "sent" and present(p, p.place):
                    x.delivered = self.emit(x.sender, "report", x.terms.speech, x.cause, seen=[n])
                    x.status = "delivered"
                    if x.terms.act == "letter":
                        x.status = "read"
                        if x.terms.speech:
                            self.wake(n, "News from " + x.sender, x.delivered)
                    else:
                        self.wake(n, "Request from " + x.sender, x.delivered)
            if x.expires + DAY > w.at:
                keep.append(x)
        w.letters = keep
        for n in {x.recipient for x in keep if x.status == "delivered"}:
            p = w.people[n]
            pending = inbox(w, n)
            if pending and pending.delivered > p.last_report and not p.signal:
                self.wake(n, "Unanswered request", pending.delivered)

    def authority(self, n: str, c: Choice, source: int) -> bool:
        w = self.w
        g = w.offices.get(c.office)
        if g is None or n not in g.members:
            return False
        if c.act == "propose" and g.quorum > 1:
            motion = self.emit(n, "motion", f"{c.office} fee {c.price} · {c.speech}", source)
            w.ballots[motion] = {n: True}
            for t in g.members:
                if t != n:
                    self.send(n, c.model_copy(update={"target": t}), motion, motion)
            return True
        if c.target not in g.members or not g.permits(n, c.act):
            return False
        if c.act == "delegate":
            if c.item not in g.rights or c.item == "delegate":
                return False
            g.delegates[c.target] = sorted(set(g.delegates.get(c.target, [])) | {c.item})
            self.emit(
                n, "delegation", f"{c.target} may {c.item} for {c.office}", source, seen=[n, c.target]
            )
            return True
        return self.send(n, c, source)

    def lodgings(self, n: str) -> str:
        return self.w.people[n].home

    def consent(self, n: str, x: Exchange) -> bool:
        w = self.w
        c = x.terms
        p = w.people[x.sender]
        q = w.people[n]
        together = present(p, q.place) and present(q, q.place)
        if c.act == "fulfill":
            if n not in p.promises or p.completed_work <= p.commitments.get(n, 0):
                return False
            p.fulfilled.append(p.completed_work)
            del p.promises[n]
            p.commitments.pop(n, None)
            self.emit(x.sender, "fulfilled", n, x.cause, p.completed_work, seen=[x.sender, n])
        if c.act == "enlist":
            army = w.offices.get("Garrison")
            if not (
                army
                and army.permits(n, "recruit")
                and together
                and q.place == army.site
                and p.age >= SPECIES[p.species].adult
                and not p.employment
                and len(army.members) < 9
            ):
                return False
            p.terms["Garrison"] = "Serve at Keep for wages per shift"
            p.employment = "Garrison"
            army.members.append(x.sender)
            p.shift = army.site
            p.work = "soldier"
        if c.act == "lodge":
            if (
                not together
                or q.work not in {"innkeeper", "publican"}
                or q.place != self.lodgings(n)
                or p.coins < c.price
                or not c.price
            ):
                return False
            p.previous_home = p.home
            p.bed = n
            p.home = self.lodgings(n)
            p.residence = q.residence
            p.rent = c.price
            p.due_rent = w.at + DAY
            p.coins -= c.price
            q.coins += c.price
        if c.act == "offer":
            a = w.goods.get(c.item)
            if not (
                together
                and a
                and a.owner == a.keeper == x.sender
                and a.site == p.place
                and q.coins >= c.price
                and c.price == a.price
            ):
                return False
            a.owner = a.keeper = n
            a.price = 0
            q.coins -= c.price
            p.coins += c.price
        return True

    def reply(self, n: str, c: Choice, source: int) -> bool:
        w = self.w
        x = inbox(w, n)
        if not x or (c.target and c.target != x.sender):
            return False
        g = w.offices.get(x.terms.office)
        p = w.people[n]
        if x.motion:
            if c.vote is None or g is None or n not in g.members:
                return False
            votes = w.ballots[x.motion]
            votes[n] = c.vote
            x.status = "voted"
            self.emit(n, "ballot", str(c.vote), source, x.delivered)
            if sum(votes.values()) >= g.quorum and sum(votes.values()) - int(c.vote) < g.quorum:
                g.policy = x.terms.speech
                g.fee = x.terms.price
                self.emit(n, "ratified", g.policy, source, x.motion, seen=g.members, fee=g.fee)
            return True
        x.status = {
            "accept": "accepted",
            "counter": "countered",
            "decline": "declined",
            "ignore": "ignored",
            None: "ignored",
        }[c.response]
        if x.status == "accepted" and not self.consent(n, x):
            x.status = "blocked"
        if x.status == "accepted":
            if x.terms.act == "order":
                p.terms[x.terms.office] = x.terms.speech
            if c.promise:
                p.promises[x.sender] = c.promise
                p.commitments[x.sender] = source
            if x.terms.promise:
                w.people[x.sender].promises[n] = x.terms.promise
                w.people[x.sender].commitments[n] = source
        if x.status != "ignored":
            p.opinions[x.sender] = c.reflection or x.status
        x.answered = self.emit(
            n, x.status, f"{x.sender} · {x.terms.act} · {c.speech}", source, x.delivered
        )
        if x.status != "ignored":
            return self.send(
                n,
                Choice(
                    act="ask" if x.status == "countered" else "letter",
                    intent=x.status,
                    target=x.sender,
                    speech=x.status + " " + c.speech,
                ),
                x.answered,
            )
        return True

    def interact(self, n: str, c: Choice, source: int) -> bool:
        w = self.w
        p = w.people[n]
        if c.act in ("order", "propose", "delegate"):
            return self.authority(n, c, source)
        if c.act in ("reply", "ballot"):
            return self.reply(n, c, source)
        if c.act == "offer":
            a = w.goods.get(c.item)
            if not a or n != a.owner or n != a.keeper or p.place != a.site:
                return False
            if not self.send(n, c, source):
                return False
            a.price = c.price
            return True
        if c.act == "resign" and p.employment:
            g = w.offices[p.employment]
            if n == g.chair:
                return False
            g.members.remove(n)
            g.delegates.pop(n, None)
            p.terms.pop(p.employment, None)
            p.employment = ""
            p.work = p.vocation
            p.shift = p.home
            self.emit(n, "resigned", p.work, source, seen=[n, g.chair])
            return True
        if c.act == "pay":
            if (
                (c.give == 0 and (c.office or not c.share))
                or c.target not in w.people
                or c.target == n
                or not present(w.people[c.target], p.place)
            ):
                return False
            recipient = w.people[c.target]
            payer = w.offices.get(c.office)
            if c.office:
                if (
                    not payer
                    or not payer.permits(n, "spend")
                    or payer.funds < c.give
                    or payer.quorum > 1
                ):
                    return False
                payer.funds -= c.give
            else:
                if p.coins < c.give or p.food < c.share:
                    return False
                p.coins -= c.give
                p.food -= c.share
                recipient.food += c.share
                if c.target in p.debts:
                    p.debts[c.target] = max(0, p.debts[c.target] - c.give)
            recipient.coins += c.give
            self.emit(
                n,
                "paid",
                c.target,
                source,
                seen=[n, c.target],
                coins=c.give,
                food=0 if c.office else c.share,
            )
            return True
        if c.act == "fulfill" and c.target in p.promises:
            if p.completed_work <= p.commitments.get(c.target, 0):
                return False
            return self.send(n, c, source)
        return c.act in {"ask", "letter", "enlist", "lodge"} and self.send(n, c, source)
