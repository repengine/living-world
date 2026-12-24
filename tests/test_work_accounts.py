"""A question about work can elicit a lived reason for changing or staying."""

from pathlib import Path

import pytest
from operations import through

from living_world.application.journal import Ledger
from living_world.domain import DAY, Invalid, accounts
from living_world.domain.state import Command, H, World
from living_world.settings.coast import opening
from living_world.simulation import decisions, methods, self_report


def encounter(db: Ledger, n: str, skill: str, material: str) -> tuple[int, World]:
    w = opening(42, False)
    p = w.people[n]
    p.traits.update(risk=43, curiosity=74, ambition=32)
    p.aptitude[skill] = 81
    accounts.endow(w, "Iona", 0, {material: 1, "ore": 1, "food": 3})
    db.start("home", w)
    db.enter("home", "visit", "Iona")
    db.run("visit", Command(kind="action", text=f"give 1 food {n}"))
    db.run("visit", Command(kind="order", text="authorize meals and water"))
    through(db, "visit", 2 * DAY)
    return db.run("visit", Command(kind="say", target=n, text="How has work gone?"))


@pytest.mark.parametrize("name,skill,sample", [("Luz", "grind", "grain"), ("Corin", "chop", "wood")])
def test_a_visitor_can_learn_what_mattered_and_what_came_of_the_gift(
    tmp_path: Path, name: str, skill: str, sample: str
) -> None:
    db = Ledger(tmp_path)
    rev, before = encounter(db, name, skill, sample)
    p = before.people[name]
    assert f"short of {sample}" in before.trail[-1] and not p.development.aims
    offered = self_report.work(p, "Iona", before.at)
    assert offered.words in before.trail[-1] and p.development.source in offered.basis
    assert not offered.claim("I decline.") and not self_report.work(p, "Alys", before.at).basis
    assert p.development.review and not p.development.review.content
    for given in (sample, "ore"):
        db.fork("visit", given, rev)
        _, received = db.run(given, Command(kind="action", text=f"give 1 {given} {name}"))
        resident = received.people[name]
        hoped = resident.development
        assert not received.people["Iona"].development.aims
        assert (hoped.source != p.development.source) == (given == sample)
        _, later = through(db, given, received.at + 3 * H)
        news = self_report.work(later.people[name], "Iona", later.at)
        selected = later.people[name].development
        final, after = Ledger(tmp_path).run(
            given, Command(kind="say", target=name, text="How has work gone?")
        )
        [record] = [e for e in after.events if e.kind == "work recollection" and e.actor == name]
        [reply] = [e for e in after.events if e.kind == "reply" and e.actor == name]
        assert news.words in reply.text == after.trail[-1] and set(news.basis) <= set(record.causes)
        assert not record.audience and not reply.for_viewer("Alys") and not record.for_viewer("Iona")
        assert not set(reply.causes).intersection(news.basis)
        assert "coins" not in reply.text and selected.choice not in reply.text
        assert after.people["Iona"].skills == before.people["Iona"].skills
        assert methods.familiar(after, "Iona") == methods.familiar(before, "Iona")
        assert record.number not in {e.number for e in db.history(given, viewer="Iona")}
        assert reply.skill == skill
        if given != "ore" and name == "Luz":
            [attempt] = selected.aims["mastery"].attempt_sources
            incident = next(e for e in db.history(given, limit=after.serial) if e.number == attempt)
            assert (
                incident.check
                and incident.check.result == "setback"
                and not selected.aims["mastery"].proof
            )
            assert (
                attempt in news.basis
                and "ruined the sample" in news.words
                and "frustrated" in news.words
            )
            assert not later.people[name].inventory[sample]
            falsehood = later.model_copy(deep=True)
            trial = falsehood.people[name].development.outlook["skill in " + skill].evidence[-1].trial
            assert trial and trial.outcome == "setback"
            trial.outcome = "success"
            with pytest.raises(Invalid, match="trial result"):
                falsehood.check()
            assert incident.at - received.at == 3 * H and incident.changes[sample] == -1
        elif given != "ore":
            assert selected.review and selected.review.content and not selected.aims
            assert set(selected.review.satisfactions + [selected.source]) <= set(news.basis)
            assert "chose to carry on" in news.words and later.people[name].inventory[sample] == 1
        else:
            assert news == offered and not selected.aims and later.people[name].inventory[given] == 1
        assert db.replay(given) == final
    assert db.replay("visit") == rev


def test_willingness_and_a_protected_detail_limit_the_options_for_a_local_reply(tmp_path: Path) -> None:
    db = Ledger(tmp_path)
    _, w = encounter(db, "Luz", "grind", "grain")
    p = w.people["Luz"]
    w.local, w.model = True, decisions.MODEL
    words = "How is work?"
    choices = decisions.recollections(w, p.name, "Iona", words)
    assert "short of grain" in choices[0]

    def decline(question: decisions.Question) -> decisions.Reply:
        assert question.role == "recall" and question.options == choices
        return decisions.Reply(choice=len(choices))

    answer = decisions.speech(w, p.name, "Iona", words, decline)
    assert answer == choices[-1] and not self_report.work(p, "Iona", w.at).claim(answer)
    p.protected.append("grain")
    assert all("grain" not in option for option in decisions.recollections(w, p.name, "Iona", words))
    p.protected.clear()
    p.bonds["Iona"].resentment = p.bonds["Iona"].trust
    assert not self_report.work(p, "Iona", w.at).basis
