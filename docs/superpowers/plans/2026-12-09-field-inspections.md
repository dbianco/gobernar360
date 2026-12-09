# Field inspections, delivery 1 (platform, visits, inspections, photos) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A member sees the visits they were given, records an inspection (note, photos, position) on a work or a complaint, and the record shows its history; all online, with ids made by the client so that sending twice is harmless.

**Architecture:** Three tenant tables of the platform (`field_visits`, `field_inspections`, `field_photos`) pointing at records through `Subject`, one router `platform/field_router.py`, complaints made linkable, and a `platform/field/` frontend folder. Delivery 2 (installable, without signal) is out of this plan.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, PostgreSQL RLS; React 19, Mantine, TanStack Query, vitest + msw, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-09-field-inspections-design.md`; brief `docs/tasks/16-field-inspections.md`.

## Global Constraints

- Source, comments, tests and log/exception messages in English; UI copy only in `frontend/src/locales/es-AR.json`. Never run `npx prettier`; edit with the Edit tool, not `sed -i`.
- Tenant tables: `TenantMixin`, `AuditMixin`, `enable_tenant_rls("<table>")` in the migration; **flush, never commit**; ids received in a body go through `subjects.resolve`/`tenant_crud.resolve`.
- A new migration also changes `SCHEMA_REVISION` in `core/db.py` (`"0045"`).
- Photos only through `platform/photos.py` (`read` before the visit, `clean` before any lock).
- Nothing of these tables reaches `publication`, reports, open data or the public routes.
- Errors are raised with constructors of `core/errors.py` (add new ones there; the frontend maps `code` in `platform/errorMessage.ts`).
- Frontend: a new screen has `HelpTh` on every table column, `SearchInput`/`Pager` on lists, `DateField`, `useConfirm`; tests use `t()` and `mockApi`; each file at least 95 % coverage; a snapshot is written for every component test (review it, then `-u`).
- Commit messages end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` and `Claude-Session: https://claude.ai/code/session_01FBfrA9r1zFXSjMEXbE6B9Q`. Do not push without the user's OK.
- Never run two pytest runs at once against `gobernar360_test`. Gate: backend `pytest --cov` (excluding `tests/operations/test_backups.py` locally), `ruff check .`, `ruff format --check .`, `lint-imports`; frontend `npm test -- --run`, `test:coverage`, `lint`, `build`, `e2e`.

## Review Focus

1. The same inspection id sent by another user, or from another municipality: 404, nothing revealed, nothing overwritten.
2. A second `PUT` of an inspection with a different body: the stored one wins and is answered.
3. A photo `PUT` twice, or sent for an inspection that is not the caller's: stored once / 404.
4. A member who loses access to a dashboard after being given a visit: their list shows the visit without the record's name (`subjects.present` redacts) and they cannot record against it.
5. A position that is a line, out of range or a string: refused by `location_geometry`, the inspection not stored.
6. A visit's assignee removed from the municipality: the visit is dropped, not left open forever.

---

### Task 1: Tables and migration

**Files:**
- Create: `backend/src/gobernar360/platform/field_models.py`, `backend/migrations/versions/0045_field_inspections.py`
- Modify: `backend/src/gobernar360/core/db.py` (`SCHEMA_REVISION = "0045"`), `backend/migrations/env.py` (import the module)
- Test: `backend/tests/platform/test_field_models.py`

**Interfaces:**
- Produces: `FieldVisit`, `FieldInspection`, `FieldPhoto` (SQLAlchemy models); constants `VISIT_STATES = ("open", "done", "dropped")`, `MAX_PHOTOS = 6`, `NOTE_MAX = 1000`, `VISIT_NOTE_MAX = 500`.
- Columns: `FieldVisit(SubjectMixin, TenantMixin, AuditMixin, Base)`: `id` uuid pk, `assignee_id` FK users (RESTRICT, indexed), `position` int, `note` str(500) default "", `state` str(20) default "open" with CHECK `state IN VISIT_STATES`, `done_on` date null; `subject_check()` and an index on `(municipality_id, assignee_id, state)`. `FieldInspection(SubjectMixin, TenantMixin, AuditMixin, Base)`: `id` uuid pk **without default** (given by the client), `visit_id` FK field_visits null (SET NULL), `inspector_id` FK users, `note` str(1000) default "", `recorded_at` and `received_at` timestamptz not null, `location` JSONB null, `accuracy_m` float null, `corrects_id` FK field_inspections null; index on the subject columns. `FieldPhoto(TenantMixin, AuditMixin, Base)`: `id` uuid pk without default, `inspection_id` FK field_inspections (CASCADE), `position` int, `body` LargeBinary; unique `(inspection_id, position)`.

- [ ] **Step 1: Write the failing test** `test_field_models.py`: creating a visit with `state="bogus"` is refused by the CHECK; an inspection and a photo keep the id they are given; `tests/test_models_match_migrations.py` and `tests/platform/test_tenant_isolation.py` cover the schema (run them as part of the step).
- [ ] **Step 2: Run** `uv run pytest tests/platform/test_field_models.py tests/test_models_match_migrations.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** the models (copy the helper style of `platform/commitment_models.py`) and migration 0045 (create the three tables as `0018_commitments.py` does, then `enable_tenant_rls` for each); bump `SCHEMA_REVISION`; import the models in `migrations/env.py`.
- [ ] **Step 4: Run** the same command plus `uv run pytest tests/test_health.py tests/platform/test_tenant_isolation.py tests/platform/test_lifecycle.py -q`. Expected: PASS. If `test_lifecycle` or the isolation audit asks for the new tables, follow its message (photos travel like `ComplaintPhoto`).
- [ ] **Step 5: Commit** `git add backend && git commit -m "Tables of visits, inspections and photos"` (with the attribution lines).

### Task 2: Complaints and places become linkable

**Files:**
- Modify: `backend/src/gobernar360/dashboards/registry.py` (`LinkableRecord.place`), `backend/src/gobernar360/platform/subjects.py` (`can_edit`, `knows`, `place_of`), `backend/src/gobernar360/dashboards/projects/subjects.py`, `backend/src/gobernar360/dashboards/complaints/__init__.py` (add `linkable`)
- Create: `backend/src/gobernar360/dashboards/complaints/subjects.py`
- Test: `backend/tests/platform/test_subjects.py` (extend), `backend/tests/complaints/test_subjects.py`

**Interfaces:**
- Produces: `LinkableRecord.place: Callable[[RequestContext, Collection[uuid.UUID]], dict[uuid.UUID, tuple[float, float]]] | None = None` (latitude, longitude, of the records that have one); `subjects.can_edit(ctx, subject: Subject) -> bool` (EDITOR or above on the subject's dashboard); `subjects.knows(ctx, subject: Subject) -> bool` (the member reaches `min_level` of the kind; months need VIEWER); `subjects.place_of(ctx, subjects: Iterable[Subject]) -> dict[Subject, tuple[float, float]]`. Complaints: kind `"complaint"`, `min_level="editor"`, label `f"Reclamo N.º {number}"` plus the category name, path `/d/complaints/complaints/{id}`, place from the complaint's `location` Point (`[lng, lat]` in GeoJSON, so swapped).

- [ ] **Step 1: Write failing tests**: `knows` is False for a viewer of Complaints and True for an editor; `can_edit` for projects; searching complaints through `subjects.search` returns labels with the number and category and **never** the resident's name, address or text (assert with a complaint whose resident is "Zulema Quiroga"); `place_of` returns `(lat, lng)` for a located project and nothing for one without location.
- [ ] **Step 2: Run** `uv run pytest tests/platform/test_subjects.py tests/complaints/test_subjects.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `place` in the dataclass and the three functions; declare `linkable=(LinkableRecord(...),)` in complaints' `module` and give projects' `PROJECT` kind a `place`. Read `location` with an explicit `select(Model.id, Model.location)` because the column is deferred.
- [ ] **Step 4: Run** the tests, then `uv run pytest tests/complaints tests/projects tests/cabinet -q`. Expected: PASS (existing tests of `/subjects/kinds` may list the new kind: update their expectation).
- [ ] **Step 5: Commit** "Complaints are linkable; linkable records can say where they are".

### Task 3: Visits

**Files:**
- Create: `backend/src/gobernar360/platform/field.py` (rules), `backend/src/gobernar360/platform/field_schemas.py`, `backend/src/gobernar360/platform/field_router.py`
- Modify: `backend/src/gobernar360/main.py` (include the router), `backend/src/gobernar360/core/errors.py` (`visit_closed` 409, `cannot_inspect` 403 if needed)
- Test: `backend/tests/platform/test_field_visits.py`, `backend/tests/factories_field.py` (helpers `make_visit`, `make_inspection` writing through the owner connection)

**Interfaces:**
- Produces routes (prefix `/api/field`, `ctx: Context` only): `GET /visits -> list[VisitOut]` (own, open first, by `position`, then `id`); `POST /visits` (`VisitIn(subject: SubjectIn, assignee_id: uuid, note: str ≤ 500)`) -> 201 `VisitOut`; `PUT /visits/order` (`{ids: list[uuid]}` the caller's own open ones; others 422) -> 204; `DELETE /visits/{id}` -> 204 (drops: giver or assignee; already done: 409).
- `VisitOut(id, subject: SubjectOut, note, state, position, assignee_id, given_by: str, place: tuple[float, float] | None, done_on)`; the subject goes through `subjects.present`, the place only when the caller `knows` the subject.
- Rules: giving needs `subjects.can_edit`; the assignee must be an active member for whom `subjects.knows` holds, else 422 `invalid_reference` with field `assignee_id`; `resolve` the subject first (same error for missing and invisible). New visits go to the end of the assignee's list.

- [ ] **Step 1: Write failing tests** (`test_field_visits.py`): an editor of Projects gives a visit to a viewer of Projects, who sees it in `GET /visits` and nobody else does (not even the giver, not the administrator); a viewer cannot give one (403); giving to someone with no access is 422; a record of another municipality is 422; `PUT /visits/order` reorders and refuses ids that are not the caller's; `DELETE` by the giver and by the assignee drops it, by a third member 404; every write leaves an audit entry (use `tests/contract.py::check_trace`).
- [ ] **Step 2: Run** `uv run pytest tests/platform/test_field_visits.py -q`. Expected: FAIL (404 on routes).
- [ ] **Step 3: Implement** schemas, rules and router; register in `main.py`. Look up members with `membership` joins like `platform/directory.py`.
- [ ] **Step 4: Run** the file, then `uv run pytest tests/platform/test_isolation_audit.py tests/platform/test_lifecycle.py -q` (they call every `GET` automatically). Expected: PASS.
- [ ] **Step 5: Commit** "Visits: giving, listing and ordering".

### Task 4: Inspections and photos

**Files:**
- Modify: `backend/src/gobernar360/platform/field.py`, `field_schemas.py`, `field_router.py`
- Test: `backend/tests/platform/test_field_inspections.py`

**Interfaces:**
- `PUT /inspections/{id}` body `InspectionIn(subject: SubjectIn, visit_id: uuid | None, note: str ≤ 1000, recorded_at: datetime (timezone required), location: dict | None, accuracy_m: float | None, corrects_id: uuid | None)`; 201 the first time, 200 with the stored `InspectionOut` afterwards (same inspector), 404 for another user's id. `InspectionOut(id, subject, visit_id, inspector: str, note, recorded_at, received_at, clock_off: bool, location, accuracy_m, corrects_id, photo_ids: list[uuid])`.
- `PUT /inspections/{id}/photos/{photo_id}` (body is the image; reads with `photos.read(request.stream())` and cleans before the lock; 201 / 200 on repeat; 404 unless the caller's inspection; 409-like `photos_closed` when it already has `MAX_PHOTOS`).
- `GET /inspections?dashboard_key=&kind=&ref=` newest first, only if `subjects.knows`, else 404; `GET /inspections/{id}/photos/{photo_id}` serves `photos.MEDIA_TYPE` to whoever `knows` the subject, else 404.
- Rules: the inspector must `knows` the subject; `visit_id` must be the caller's own open visit of the same subject (else 422) and becomes `done` with `done_on` the local date of `now`; `corrects_id` must be an inspection of the same subject (else 422); `location` goes through `geojson.location_geometry(location, ("Point",))`; `clock_off` is `abs(recorded_at - received_at) > 10 min` or `recorded_at > received_at + 5 min`. No route updates or deletes an inspection or its photos.

- [ ] **Step 1: Write failing tests**: first `PUT` answers 201, the second with a different note answers 200 with the first note and the table has one row; another member's `PUT` of the same id is 404 and the row is untouched; a line or `{"type":"Point","coordinates":["a",1]}` or latitude 95 is refused (422) and nothing is stored; recording against a visit marks it done and a second inspection against it is 422; `corrects_id` of another subject is 422; photo `PUT` twice stores one and a seventh photo is refused; a corrupt photo is `photo_invalid`; the photo and the history are 404 for a member who may not know the record and for another municipality; `clock_off` true for a phone one hour behind and one 10 minutes ahead; the audit trail has the creations; there is no `PATCH`/`DELETE` (405).
- [ ] **Step 2: Run** `uv run pytest tests/platform/test_field_inspections.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement.** Idempotency: `ctx.db.get(FieldInspection, id)` inside the request; when absent create it with `create_entity` passing the id; two concurrent first sends are settled by the primary key (`IntegrityError` -> re-read and answer 200).
- [ ] **Step 4: Run** the file and `uv run pytest tests/platform -q -k "field or isolation or lifecycle"`. Expected: PASS.
- [ ] **Step 5: Commit** "Inspections and their photos, safe to send twice".

### Task 5: Leaving members, publication and the full backend gate

**Files:**
- Modify: `backend/src/gobernar360/platform/members.py` (where `commitments.left` is told), `backend/src/gobernar360/platform/field.py` (`drop_visits_of(ctx, user_ids)`)
- Test: `backend/tests/platform/test_field_leaving.py`, `backend/tests/platform/test_field_never_public.py`

- [ ] **Step 1: Write failing tests**: removing a member drops their open visits and keeps their inspections; a published public page, a closed monthly report, the open-data files and `/api/public/...` answers contain neither an inspection's note nor a photo (create an inspection with a unique note, publish everything, search every public answer, as `test_by_default_no_name_goes_out_in_anything_anybody_can_read` does).
- [ ] **Step 2: Run** them. Expected: FAIL on the first.
- [ ] **Step 3: Implement** `drop_visits_of` and call it where a member is removed.
- [ ] **Step 4: Run** the backend gate: `uv run ruff check . && uv run ruff format --check . && uv run lint-imports && uv run pytest --cov --deselect tests/operations/test_backups.py -q`. Expected: all green, coverage ≥ 95 % per file (add tests for any file below).
- [ ] **Step 5: Commit** "Leaving members drop their visits; nothing of this is public".

### Task 6: Frontend api and the list of visits

**Files:**
- Create: `frontend/src/platform/field/api.ts`, `types.ts`, `VisitsPage.tsx`, `VisitCard.tsx`, `VisitsPage.test.tsx`, `api.test.tsx`
- Modify: `frontend/src/App.tsx` (route `visits`), `frontend/src/platform/navigation.ts` and `BottomMenu.tsx` (the link for every member), `frontend/src/locales/es-AR.json` (`field.*`, `nav.visits`)

**Interfaces:**
- `api.ts`: `useVisits()`, `useGiveVisit()`, `useOrderVisits()`, `useDropVisit()`, `useInspections(subject)` and the plain `sendInspection(input: InspectionInput): Promise<Inspection>` / `sendPhoto(inspectionId, photoId, blob)` (both `PUT`, built on `api()` from `api/client.ts`). `InspectionInput` carries the client-made `id` (`crypto.randomUUID()`), the same shape as the API. Types mirror `VisitOut`/`InspectionOut`.
- `VisitsPage`: the caller's open visits in order, each a `VisitCard` (record label as link to its path, note, *Cómo llegar* only when `place` is present, `Subir`/`Bajar` buttons, *Inspeccionar*, *Descartar* with `useConfirm`), done ones below in a collapsed list; empty state; error alert.

- [ ] **Step 1: Write failing tests** with `renderApp` and `mockApi`: the list in order; the maps link `https://www.google.com/maps/dir/?api=1&destination=-31.5,-62.3` only with a place; *Subir* sends `PUT /field/visits/order` with the new order; *Descartar* asks first; empty state; error alert; a test at phone width.
- [ ] **Step 2: Run** `npm test -- --run src/platform/field` from `frontend/`. Expected: FAIL.
- [ ] **Step 3: Implement** the files and texts; add `field` strings to `es-AR.json`.
- [ ] **Step 4: Run** the tests, `npm run lint`, `npm run build`. Expected: PASS; snapshots reviewed then written.
- [ ] **Step 5: Commit** "The day's list of visits".

### Task 7: The inspection form and the panel of a record

**Files:**
- Create: `frontend/src/platform/field/InspectionForm.tsx`, `InspectionPanel.tsx`, `GiveVisitForm.tsx`, their tests, `usePosition.ts` (+ test)
- Modify: the project's record screen and the complaint's detail screen (render `<InspectionPanel subject>` as `<SubjectCommitments>` is), `es-AR.json`, `HelpPage` texts under `guide.*`

**Interfaces:**
- `InspectionForm({ subject, visitId?, corrects?, onDone })`: note (textarea), up to 6 photos through `shrinkPhoto` (file input `accept="image/*" capture="environment"`), *Usar mi posición* via `usePosition()` (`navigator.geolocation.getCurrentPosition`, returns `{ lat, lng, accuracy } | error`), *Guardar*. On save: makes the ids, `sendInspection` then `sendPhoto` for each in order, invalidates `['field', ...]` queries; a failed photo shows an error and a *Reintentar* that resends **the same ids**.
- `InspectionPanel({ subject })`: history (newest first, photos as thumbnails to the photo route, both times when `clock_off`, "corrige a ..." links), *Inspeccionar* for anyone who may, *Dar visita* (`GiveVisitForm`: `PersonSelect` + note) for editors, *Corregir* on each.

- [ ] **Step 1: Write failing tests**: saving sends the inspection then each photo with ids that are UUIDs; a retry after a failed photo reuses the ids (assert the same `PUT` path); denied geolocation shows the message and still allows saving; the history shows the clock warning; *Dar visita* posts `{subject, assignee_id, note}`; viewers do not see it; phone width.
- [ ] **Step 2: Run** `npm test -- --run src/platform/field`. Expected: FAIL.
- [ ] **Step 3: Implement**; add the help section "Visitas e inspecciones" to the guide.
- [ ] **Step 4: Run** tests, `npm run test:coverage` (every new file ≥ 95 %), `npm run lint`, `npm run build`. Expected: PASS.
- [ ] **Step 5: Commit** "Inspection form and the panel of a record".

### Task 8: Demo data, end-to-end and documents

**Files:**
- Modify: `backend/src/gobernar360/seed.py` (one visit and one inspection with a generated JPEG for Noetinger's works), `docs/tasks/16-field-inspections.md` (what was built, delivery 2 pending), `CLAUDE.md` (a "Field inspections" section and the 16 sentence in *What this is*), `docs/tasks/todo.md`
- Create: `frontend/e2e/field.spec.ts`

- [ ] **Step 1: Write the e2e** (`goTo(page, ...)`, phone-sized viewport): an editor gives a visit; the assignee opens *Visitas*, inspects with a photo (`setInputFiles`), and the history of the project shows it once, with the photo.
- [ ] **Step 2: Run** `npx playwright test e2e/field.spec.ts` (needs Mailpit and the OIDC provider up). Expected: FAIL until the seed and screens are wired.
- [ ] **Step 3: Implement** the seed and fix what the e2e finds; update the three documents (the 16 brief gets "delivery 1 built; installable and without signal pending").
- [ ] **Step 4: Run the whole gate** of Global Constraints, including `npm run e2e` and `seed-demo --reset` on a scratch database if possible. Expected: all green; report any intermittent failure by name.
- [ ] **Step 5: Commit** "Field inspections, delivery 1: demo data, e2e and documents". Then stop and ask the user before pushing.
