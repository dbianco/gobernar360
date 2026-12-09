# Field inspections with photos

Brief: `docs/tasks/16-field-inspections.md`. Built in two deliveries; this document designs both, and
the plan of the first one is written next.

## Intent

Whoever inspects a work or visits a complaint writes it on paper and loads it later, or never. The
platform gives them, on their phone, the list of what they have to visit, and lets them record an
inspection (a note, a few photos, the place the phone says) where they are, even with a bad signal.
The record keeps the history, and whoever manages it sees what was found without asking.

## Goals, non-goals

- Goals: the day's list with the way there; an inspection that never changes and is corrected by another;
  photos kept like those of complaints; sending twice is harmless; later, installable and usable without
  signal.
- Non-goals (brief): checklists by kind of work, signatures on the screen, routes, background position
  tracking, a native app.
- Anti-goals: a photo or an inspection reaching the public page, a report or the open data; a member
  seeing the photos of a record they may not see; the phone's position kept beyond what the member sent.

## Approaches (decided with the product owner on 2026-12-09)

A. **Platform, on `subjects.py` (chosen).** Three tables of the platform; the record is a `Subject`, as
for commitments; complaints become linkable. B. Each dashboard declares its inspections: duplicates the
list, queue and phone screen. C. Only works first: leaves the day's list half done. Two deliveries
(chosen): **1** the list, the visits and the inspections with photos, online; **2** installable and
without signal. The id of an inspection and of a photo is made by the client from delivery 1, so delivery
2 changes no API.

## Delivery 1: the platform

### Tables (all tenant tables with `enable_tenant_rls`; migration 0045 and `SCHEMA_REVISION`)

- `field_visits`: `SubjectMixin` + `subject_check()`, `assignee_id` (user), `position` (order in the
  assignee's list), `note` (what to look at, 500), `state` (`open`, `done`, `dropped`), `done_on`.
  Audit columns say who gave it.
- `field_inspections`: `id` **given by the client** (UUID, the primary key), `SubjectMixin`, `visit_id`
  (null when nobody gave the visit), `inspector_id`, `note` (1000), `recorded_at` (the phone's, with
  time zone), `received_at` (the server's, from `Now`), `location` (a GeoJSON point or null) and
  `accuracy_m`, `corrects_id` (an earlier inspection of the same subject, or null). Never updated or
  deleted by any route.
- `field_photos`: `id` given by the client, `inspection_id`, `position`, `body` (bytes, the JPEG that
  `platform/photos.clean` makes), at most 6 per inspection.
- The tables are exported with a municipality like `ComplaintPhoto` is (`tables.municipality_tables`):
  follow what that one does with its bytes.

### Rules

- **Who gives a visit:** a member with EDITOR on the subject's dashboard (`subjects.resolve` plus that
  check; a new `subjects.can_edit`). **To whom:** any active member who may know what the record is
  (`LinkableRecord.min_level`); otherwise 422. The list is each member's own: nobody reads another's.
  A member removed from the municipality has their open visits dropped (as `commitments.left` tells).
- **Who inspects:** whoever received the visit, or any member who may know what the record is, with no
  visit. Recording against a visit marks it `done`.
- **Who sees inspections and photos of a record:** whoever may know what the record is
  (`subjects.present` unredacted); anyone else gets 404 for the inspection and the photo, as for a
  missing one. Another municipality's id is a 404 by RLS.
- **Sending twice:** `PUT /api/field/inspections/{id}` with the same inspector answers what is stored
  (200, and nothing else changes, whatever the body says); the first one answers 201. The same id from
  another user or municipality is 404 (never reveal it exists). The same goes for
  `PUT .../photos/{photo_id}`.
- **Position:** `platform/geo/geojson.location_geometry(geometry, ("Point",))`, the code of every typed
  location. Zones are not assigned (it is not a located record: no `LocatedMixin`).
- **Time:** the phone's `recorded_at` is stored beside `received_at`; the history shows both when they
  differ by more than 10 minutes, and flags a `recorded_at` more than 5 minutes ahead of the server.
- **Never public:** nothing of these tables is read by `publication`, reports or open data; a test
  searches every public answer and the monthly report for an inspection's note.
- **Photos** are read before the visit begins (`photos.read(request.stream())`) and cleaned before the
  record's lock, as `complaints/intake.add_photo` does.

### Linkable complaints

`dashboards/complaints/subjects.py` declares kind `complaint`, `min_level="editor"`. Its label is
"Reclamo N.º {number}" with its category: never the resident's name, address or text, because labels
reach the search of other modules. Its path is the complaint's detail.

### API (`/api/field`, `platform/field_router.py`, routes need only `Context`)

- `GET /visits`: the caller's own, open first, in `position` order; each with its subject through
  `subjects.present` and `place` (see below) for the way there.
- `POST /visits` (subject, assignee, note), `PUT /visits/order` (the caller's own ids, in order),
  `DELETE /visits/{id}` (drops it: who gave it, or its assignee).
- `PUT /inspections/{id}`, `PUT /inspections/{id}/photos/{photo_id}` (body is the image),
  `GET /inspections?dashboard_key&kind&ref` (the history of a record, newest first, with the photo ids),
  `GET /inspections/{id}/photos/{photo_id}`.
- `LinkableRecord` gets an optional `place: Callable[...]` returning a point for the way there;
  projects and complaints return their location when they have one, and the list shows the link
  `https://www.google.com/maps/dir/?api=1&destination=<lat>,<lng>` only then. (A builder call: if a
  kind has no place the link is simply absent.)

### Frontend (`platform/field/`, texts under `field.*` in `es-AR.json`, help section in `guide.*`)

- A page *Visitas* (`/visits`), in the menu for every member and the bottom menu of the phone: the day's
  list in order (move up and down with buttons, no dragging), each with its record, the note, the way
  there and *Inspeccionar*.
- The inspection form: note, photos (`<input type="file" accept="image/*" capture>` through
  `shrinkPhoto.ts`), *Usar mi posición* (`navigator.geolocation`, with its accuracy), *Corregir* when it
  corrects another. The client makes the ids with `crypto.randomUUID()` and sends through one function,
  `sendInspection`, which delivery 2 puts a queue behind.
- A panel `<Inspections subject>` for the record screens (projects and complaints), as
  `<SubjectCommitments>`: the history with photos, and *Dar visita* for editors.
- Phone width is tested in every new screen.

## Delivery 2: installable and without signal

(Designed in outline; its plan is written when delivery 1 is merged.)

- A web manifest and icons (`public/` already has them), `display: standalone`.
- A service worker written by hand, no dependency: it keeps **the app's own files** only. The day's list
  is kept by the app in IndexedDB, not by the worker, because answers are of whoever asked and
  `no-store`. `deploy/web/Caddyfile` gets `worker-src 'self'`, and `tests/operations/test_deploy.py` says so.
- The queue in IndexedDB holds inspections and photos with their ids; it belongs to one user and one
  municipality and is never sent as another; signing out with something unsent asks first, and emptying it
  is what signing out does. Sending retries with backoff when there is signal, and the page shows what
  has not been sent.
- Judged with the e2e in the brief (browser offline, close, open, online, once in the record) and by
  hand on a real phone.

## Judged by (delivery 1)

- `pytest`: the contract of every route; an inspection and a photo sent twice are stored once; a photo and
  an inspection are not served to whoever may not know the record nor to another municipality; the
  position goes through `location_geometry` (a line, a point outside the world and a string are
  refused); isolation of the three tables (`tests/contract.py`, `test_isolation_audit`,
  `test_lifecycle`); nothing reaches the public side; a visit to somebody who cannot know the record is
  refused; removing a member drops their visits.
- `npm test` (coverage of each file at 95 %), `lint`, `build`, `e2e` (give a visit, inspect with a photo
  at phone width, see it in the record) and the common gate of `todo.md`. The seed gets a visit and an
  inspection.

## Left to the builder

Names of columns not given here; the exact texts; how `place` is read by each kind; what the record
screens do when the record was deleted (follow the commitments).
