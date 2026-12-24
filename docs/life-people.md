# People, ordinary days and mutual obligations

> **Historical reference.** Earlier runtime only. See [current design](../DESIGN.md)
> and [engineering rules](../AGENTS.md) for consolidation. Prior trial authority is closed.

This note covers phases 3–6 and 16–17 of [Autonomous life](../AUTONOMOUS_LIFE.md).
It describes the experimental version 4 world. Earlier archives keep their original rules.

## A quiet day

Consider two neighbors with time to spare after work. Corin may go fishing.
Fara may head to the inn. A storm raises the cost of going out, especially for
someone cautious. Recent company can make an hour alone more attractive.
A shared task may give them a reason to meet again. Neither visit requires a plot,
a conversation or a change of occupation.

The engine reads [sixty authored profiles](../settings/greyhaven/traits.txt)
at the opening. Each includes ten traits, six aptitudes, a pastime and a value.
Their earlier history, private worries, relationships, employment, household and
starting plans are separate inputs. Newcomers start from neutral defaults.
The profiles are starting tendencies. A person's calendar, preferences, experience,
body and view of each neighbor can change while their original aptitudes remain fixed.

## Reading a decision

1. Advance the body one hour for the actual activity. Food comes from a person's
   finite stock. Meals, chores and washing replenish carried water in a settlement.
   Rest relieves fatigue and minor injuries. Prolonged exposure to bad weather can
   lead to illness. Severe deprivation and injury produce a private warning before
   further hours can cost health. On death, estate settlement runs separately.
2. Track unmet needs from 0 to 100. Company, attachment, solitude, recreation,
   curiosity, novelty, recognition, competence, purpose, autonomy and security
   respond differently to work, contact, repetition, inactivity and hardship.
   High pressures and pain accumulate stress. These values are game abstractions.
3. Build personally available choices from the current place, known opportunities,
   plans, calendar and present company. Each score records the starting value,
   need, trait, relationship, material incentive, calendar pressure, inertia,
   cost and risk. In an unattended routine the engine selects a familiar action
   and records a seeded draw if alternatives tie. Computing the menu is read-only.
4. A private decision may instead be due for an unanswered question, hardship,
   a review, an application or an opportunity to spend time with others.
   Choosing an ordinary activity remains valid. A decision to leave a question
   unanswered suppresses repeated prompts for that question. Private reasons
   stay in the person's own context and the inspection record.
5. A review may preserve an existing pattern, postpone or abandon a project,
   adopt a goal, or give a familiar pastime greater weight when rested and free.
   Reviews recur over days. Hunger, pain and competing obligations still matter.
   The engine skips private deliberation for the player.

## What counts as contact

Being nearby makes someone visible. It creates no friendship. Overlapping work
or a gathering counts through the actual crew. Solitary leisure can satisfy
several needs without involving anyone. Successful joint meetings, exchanges
of words and a missed appointment have different effects on a person's
familiarity, affection, respect, trust and resentment. The two directions can differ.

A question reaches a listener who is present and awake. The listener can answer,
decline, close, stay silent, or answer with a question of their own. One follow-up
may reopen the exchange. A repeated question, a short acknowledgement or a terminal
reply ends it. The novelty check compares the question's words after case and
whitespace normalization and requires at least three words. It cannot determine
semantic equivalence. Questions expire after two hours. A letter takes time to
reach a known correspondent and requires literacy. Testimony enters the listener's
evidence with the speaker as source. It cannot rewrite physical facts.

An offer binds its two participants only after an independently chosen acceptance
of the same time, place, purpose, duration, quantity and price. A counteroffer needs
fresh assent and preserves the original roles. Under rule package 5 each
proposal has one alternative date. The proposer may accept it, decline, close
the exchange or leave it unanswered. A new approach can happen later. This
prevents two people saying “tomorrow” from shifting the meeting by a day
every time either person speaks. Offers name who teaches, buys or lends,
and show the proposed time relative to the present day. Consent reserves time. At completion
each participant must independently attend the right meeting. Only then can a
lesson, loan, sale or application proceed. The responsible resolver rechecks
physical access, funds, stock, capacity or skill. Someone who turned up alone
can remember being stood up. An uninvolved bystander hears no private explanation.
Closed turns and settled meetings leave the active queues after three days.
The event history and relationship effects persist.

## A change of livelihood

A resident may travel to the yard to seek an apprenticeship or to the keep to
seek a sentry post. The relevant officeholder must be present to receive the
application. The parties can refuse or renegotiate it. A completed apprenticeship
agreement requires access to the slip. Guard service requires an available issue
of equipment. A successful change updates the work site and future schedule.
Moving house is a separate arrangement with the keeper of rooms at the inn or
lodge, subject to remaining capacity. The previous household affiliation survives
taking a bed. These are specific opportunities in the two settlements. The
prototype has no general hiring market or negotiation of arbitrary career terms.

## Checking the claims

Run the following offline from `v4/`.

```sh
.venv/bin/python -m pytest tests/test_life_people*.py tests/test_life_engine.py
```

The paired tests vary food, weather, fatigue, relationship history, attendance
and consent. They also check that an unseen thought stays private, an unanswered
question can lapse and accepting an invitation cannot transfer inventory early.
These fixtures establish the rules that make a conversation or career change
possible. Judging the quality and frequency of either in actual play requires a
separate model trial.
