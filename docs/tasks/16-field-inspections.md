# Task 16: Field inspections with photos (installable web app) - DELIVERY 1 BUILT (installable and without signal pending)

Priority: **medium**. Design: `docs/superpowers/specs/2026-12-09-field-inspections-design.md`; plan of delivery 1:
`docs/superpowers/plans/2026-12-09-field-inspections.md`.

**Delivery 1 (built, online):** the day's list (*Visitas*), giving a visit from a record, an inspection with a
note, up to 6 photos and the phone's position, its history in the record (projects and complaints, which are now
linkable). Ids of inspections and photos are made by the client, so sending twice is harmless. **Delivery 2
(pending):** the web manifest, a service worker for the app's own files, the queue in IndexedDB (one user, one
municipality, emptied on signing out, asking first when something is unsent), `worker-src 'self'` in the Caddyfile,
and the e2e with the browser offline. The check by hand on a real phone (last part of *How to judge completion*)
is still to do.
Read first: `docs/tasks/14-public-complaints.md` and `docs/tasks/07-geographic-layer.md`; in `CLAUDE.md`, the
"Geographic layer", "Complaints" and "Commitments" parts; in the code, `platform/photos.py`,
`dashboards/complaints/intake.py` (photos sent one by one) and `frontend/src/public/complaints/`.

## Task description

Whoever inspects a work or visits a complaint writes it on paper and loads it later, or never. This task lets
them do it where they are, on their phone, even where the signal comes and goes.

1. **The day's list.** What somebody has to visit: works and complaints given to them, in the order they choose,
   with the way there (a link to the phone's maps).
2. **An inspection.** On a record: when, by whom, a short note, up to a few photos and the place the phone says. It
   stays in the record's history and never changes; another one corrects it.
3. **Without signal.** What is recorded waits in the phone and is sent by itself when there is signal. The person
   sees what has not been sent yet. Nothing is lost by closing the browser, and nothing is sent twice.
4. **Installable.** The web app can be added to the phone's home screen and opens without signal with the last list
   it had.

## Already there to build on

- `platform/photos.py` takes the GPS position and the rest of the metadata out, limits the size, and serves a photo
  only to whoever may see its record. Photos are kept in the database, so backups already have them.
- `shrinkPhoto.ts` makes a photo small before sending it, and `PlaceField` marks a place with the phone's position.
- Linkable records (`DashboardModule.linkable`) let an inspection point at a project without importing Projects. A
  complaint is not linkable today: decide whether it becomes so, or the inspection is declared by each dashboard.
- The frontend has display settings, the bottom menu and tests of phone width.

## To decide before starting

- **Whether it is a dashboard or part of the platform.** Suggested: part of the platform, like commitments, since it
  is about records of several dashboards.
- **Who gives the visits.** Suggested: whoever may edit the record, to any member; the list is the member's own.
- **What a photo in a project is for the public.** Suggested: never published.

## Design notes

- **An id made in the phone** (UUID) is what makes sending twice harmless: the same id answers what was stored.
- The queue goes in IndexedDB and is emptied when signing out: the phone may be shared. What waits belongs to one
  user and one municipality, and is never sent as another.
- The service worker keeps the app's own files and the day's list, and **no other answer of the API**: answers are of
  whoever asked and have `Cache-Control: no-store`. The content security policy of `deploy/web/Caddyfile` may need
  `worker-src`.
- The time of an inspection is the phone's, with the server's beside it: a wrong clock must show.

## How to judge completion

- `pytest`: an inspection sent twice with the same id is stored once; a photo is not served to whoever cannot see
  the record nor to another municipality; the position is checked by the same code as a typed one; isolation
  of every new table.
- `npm test` and `npm run e2e`: with the browser offline, record an inspection with a photo, close and open the page,
  go online, and find it once in the record; signing out with something unsent asks first.
- The common gate of `todo.md`.

By hand, on a real phone: install it, put it in airplane mode, inspect two works, take it out of airplane mode and look
at both in the office.

## Out of scope

Checklists by kind of work, signatures on the screen, routes, background position tracking, a native app.
