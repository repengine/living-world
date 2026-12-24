"""Check individual evidence in the unabridged histories of the two trading towns."""

from living_world.domain.state import DAY, Event, World


def local_decisions(w: World) -> list[Event]:
    """A remote signature can reach the actor only through the local desk."""
    choices = []
    for review in w.events:
        if review.kind not in {"trade decision", "trade posting"}:
            continue
        assert review.site == w.services[review.town]["market"]
        mail = []
        for source in review.causes:
            cause = w.current_event(source)
            assert cause and source < review.number and cause.at <= review.at
            if cause.kind == "trade circular":
                assert (
                    cause.channel == "notice"
                    and cause.town == review.town
                    and cause.site == review.site
                )
                for prior in cause.causes:
                    author = w.current_event(prior)
                    assert author and author.town != review.town and author.at + DAY <= cause.at
                    assert prior not in review.causes
                mail.append(cause)
            elif cause.kind == "dispatch":
                assert review.actor in cause.audience
                assert cause.movement and cause.movement.recipient == review.town + " market"
            else:
                assert cause.actor == review.actor or review.actor in cause.audience
        if review.kind == "trade decision":
            assert not review.audience and review.choice and mail
            choices.append(review)
    return choices
