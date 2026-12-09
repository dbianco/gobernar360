# Task 17: Alerts on targets and a weekly digest - DONE

## Task description

The platform emailed about late milestones, months without a light and tenders about to close. What a
mayor wants to hear of was missing: an indicator that drifts from its target, a light that turns red, a
commitment that becomes overdue; and one email a week with what changed.

## What was built

Three more kinds of notification, of the platform and not of a dashboard (`platform/watch.py`), and the
digest (`platform/digest.py`). `gobernar360 notify` queues all of them, as it did the others.

- **An indicator drifts** (`indicator_off_target`) when it misses its target at the close of the last month
  and got worse two months in a row. Only closed months count: today's figure changes all the time. It is
  sent once while the streak lasts, because its event is the month the streak began; an improvement ends it,
  and getting worse again is another one.
- **A light turns red** (`status_light_red`), this month's or the last one's, when the month before was
  not red. A dashboard that stays red is not told again.
- **A commitment becomes overdue** (`commitment_overdue`) the day after its date. Whoever owes it is told,
  if still an active member. One taken in a dashboard (the cabinet) is also told to the recipients of that
  dashboard's alerts; an informal one never reaches anybody else, as in the rest of the platform. A new date
  that passes again is another event.
- **The weekly digest** (`weekly_digest`) goes to the addresses in *Configuración > Correos > Resumen
  semanal* (`municipality_settings.digest_emails`), which is empty at first: then nobody receives it. It is
  sent the first time `notify` runs in a week, about the week that ended (Monday to Sunday), and not at all when
  there is nothing to tell. It says the lights that were set, the indicators that miss their target, and what
  each dashboard adds with its `get_digest` (projects, complaints, surveys and the cabinet).

All of them can be turned off in *Mi cuenta* and have a text that can be edited in *Configuración*.

## Worth knowing

- An indicator needs a target for the year of the month that closed, and three monthly snapshots
  (`snapshot-indicators`).
- The digest names projects and milestones, and otherwise only counts. It never names a resident.
- Its addresses need no account and no permission on the dashboards: an administrator of the
  municipality decides who reads it.

## How to judge completion

- [x] Each alert goes out once per event and address, and the digest once a week.
- [x] Each kind can be turned off; nothing is sent for a suspended municipality, nor about another one.
- [x] An informal commitment is told to nobody but whoever owes it.
- [x] The digest's text is a template that can be edited in Configuración.
- [x] The common gate of `todo.md`.

By hand: put a light in red, run `uv run gobernar360 notify` and read the message in Mailpit.
