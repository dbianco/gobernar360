# Task 13: Resident surveys feeding indicators - DONE

## Task description

The municipality asks its residents what they think of the services with short surveys, shared with an
address or a QR code, and follows the answers as indicators. It closes the gap between what the records
say (how long a street light takes to be mended) and what people perceive.

Asked for by the project's owner on 2026-12-07, from the proposal in `todo.md`.

## What was built

- **The dashboard `surveys`** ("Encuestas", group *Comunidad*). An editor writes a draft: up to ten
  questions, answered with a rating from "muy mal" to "muy bien" or choosing one of up to ten options.
  There is no free text, because people write who they are in it. A dashboard administrator opens it, and
  from then on what it asks is fixed; the last day and whether the public page lists it can change. It
  closes by hand or after its last day, for good. To repeat it, it is copied.
- **Answering** is at `/p/<address>/encuestas/<code>`, without an account. The code is made up, so one that
  is not listed is found only by who has the address. No question is compulsory.
- **Nobody's answers.** Of each one is kept the day and, if they wanted to say it, the zone of the map: no
  person, hour or network address. Nobody sees a single answer. There are no results with fewer answers
  than the municipality's small-count threshold (Configuración > Mapas y zonas, 5 by default), and zones
  under it are hidden, from everybody, with the same rule as the map (`geo/suppression.py`), also for each
  question.
- **Indicators.** A rating can be about a service (general, cleaning, lighting, streets, parks, safety,
  health, attention). Each is an `IndicatorDefinition`, `surveys.satisfied_<topic>`: the share that said
  "bien" or "muy bien" in the year up to a day, in every survey that asked. They have targets, history and
  can be published like any other, and their past can be rebuilt, because answers keep their day.
- **A QR code** to print, made in the browser (`platform/SharePanel.tsx`, with `uqr`). The residents' form
  for complaints has one too.

## What the numbers mean, and what they do not

- They are of whoever wanted to answer. It is not a sample, and the screens say so.
- One answer per browser is a courtesy: the browser makes up a number, and the survey keeps a hash of it
  apart from the answers. Who empties the browser's storage can answer again.
- Against many: 30 answers a day from an address, which a school or a library may share, and 5000 a day for
  a municipality (`GOBERNAR360_SURVEY_ANSWERS_PER_ADDRESS`, `..._PER_MUNICIPALITY`), and a field people do
  not see.
- With a survey open, somebody who looks at the results before and after one answer can guess it. Results
  that matter are read once it is closed.
- One verified person, one answer needs CiDi (task 22).

## How to judge completion

- [x] Answers are tied to no person; one per browser and survey, and the screens say its limits.
- [x] Results by zone follow the small-count rule, also for administrators.
- [x] A survey's result is an indicator with history and targets.
- [x] Drafts, closed surveys and results are in no public route; a survey of one municipality is not
      reachable from another.
- [x] The common gate of `todo.md`.

By hand, on the demo data: as `carga@noetinger.test` write a survey; as `admin@noetinger.test` open it and
read its QR code with a phone (or open `/p/noetinger/encuestas/barrio24`, which the demo has open); answer
it; and see the summary and the results by zone.
