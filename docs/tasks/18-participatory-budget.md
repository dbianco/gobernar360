# Task 18: Participatory budget voting

Priority: **low**, only if a municipality asks for it.
Read first: `docs/tasks/11-budget.md`, `docs/tasks/13-resident-surveys.md`, `docs/tasks/22-cidi-resident-identity.md`; in
`CLAUDE.md`, "Residents", "Surveys dashboard" and "Government plan".

## Task description

The municipality sets an amount aside; residents propose works and vote which are done (the Mendoza model).

1. **A call:** its amount, its zones if it is split by zone, and the dates to propose, to study and to vote.
2. **Proposals** from the public page: title, what and where. An employee accepts it for the vote with its cost, joins
   it to another like it, or leaves it out saying why. The reason is public.
3. **The vote:** each person chooses up to so many works. One person, one vote.
4. **The result** is frozen when it closes: what got in, until the amount is used, and why. It can be checked again
   from what was stored.
5. **What was voted becomes projects**, linked to the budget line, and the page follows them.

## What exists already

- Residents who signed in with CiDi (`platform/residents.py`). `VerifiedResident` asks for level 2, and `resident.person`
  is the same for the same person in that municipality: a unique index on `(call_id, person)` is one vote each.
- `DashboardModule.resident_router` for what they do, `public_content` for what anybody reads.
- Budget lines and projects as linkable records.

## Blocked in practice by

- **The real CiDi.** With the fake, anybody is anybody. It can be built and tried, and **no real vote may be held**
  until the real one is connected. Voting by typing a DNI was discarded: it proves nothing.
- **Rules of the municipality** (usually an ordinance): who votes (age, address in the town, foreigners), how many
  works, what happens with a tie, and how whoever has no CiDi votes. CiDi does not say where somebody lives as far
  as we know: ask the Province.

## Design notes

- **The vote is secret.** Store who voted and what was voted in two tables with nothing that ties them, neither an id
  nor an hour, as surveys do with `surveys_devices` and `surveys_responses`. So a vote cannot be changed: say it
  before it is cast.
- Counts are not shown while it is open.
- Names in proposals go through `names_a_person` before being published.
- A vote at the counter, for whoever has no CiDi, needs its own rule against voting twice. Decide it with the
  municipality or leave it out.

## How to judge completion

- One vote per person, also with two requests at once; nobody of another municipality; level 1 is refused.
- No query joins a vote to a person: a test looks at the columns of both tables.
- The result is the same computed again from the stored votes, and does not change after closing.
- The common gate of `todo.md`.
