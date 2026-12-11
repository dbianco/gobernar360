# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

gobernar360 is a multi-tenant workspace of management dashboards for Argentine local governments. A FastAPI + SQLAlchemy + PostgreSQL backend (`backend/`, managed with uv, Python 3.12) and a React 19 + Mantine + TanStack Query web app (`frontend/`, Vite, npm). Each dashboard (projects, environment, economic, social, procedures, complaints, cabinet, maps, budget, procurement, surveys, traffic, jobs) is an independent module, enabled per municipality by the platform operator and granted per user.

`README.md` documents demo accounts, roles, and per-dashboard domain rules. Each feature has a design and a plan under `docs/superpowers/specs/` and `docs/superpowers/plans/`; `tableros-de-gestion-portal-ril.md` is the functional reference (Spanish). `docs/tasks/NN-*.md` are briefs for larger pieces of work (a title ending in `- DONE` is built: 01 email and invitations, 02 indicator history and targets, 03 complaints, 04 cabinet commitments, 05 monthly report and public page, 07 geographic layer, 11 budget, 12 open-data catalogue, 30 transparencia activa, 06 bulk import, 08 municipality lifecycle, 13 resident surveys, 14 complaints from the public page, 15 government plan, 17 alerts and weekly digest, 20 digitalization of procedures, 21 official provincial geography, 25 road incidents and fines, 26 job board, 29 purchases and OCDS; 22 and 24, residents and staff signing in with CiDi, are built with a fake one; 19 notices to residents has only its phase A, the real CiDi connection waits for the Province; 09 production deployment is built and `deploy/test-stack.sh` passed with Docker (2026-12-08), but the GitHub workflow and a clean-machine installation are still unchecked; 16 field inspections has its first delivery (visits, inspections and photos, online); installable and without signal are still to build; 10, 18, 23, 27 and 28 have a brief and no code: built-up area, participatory budget, digital signature, health records (not recommended), IPPL self-assessment), each with a task description, how completion is judged, and notes; read the relevant one before starting such a task. `docs/tasks/todo.md` begins with what is left, and has the review fixes and the proposals; `docs/cidi/` and `docs/idecor/` hold everything known about those external services, so work on them needs no internet: **CiDi has no public technical specification**, never invent its endpoints (read `docs/cidi/README.md`).

## Commands

Everything needs the database container: `docker compose up -d db` (PostgreSQL/PostGIS on `localhost:5434`; `db/init/01-roles.sql` creates the `gobernar360_app` and `gobernar360_public` roles and the `gobernar360_test` and `gobernar360_e2e` databases on first start). `docker compose up -d` also starts Mailpit (inbox http://localhost:8025, SMTP 1025) and a dev OpenID Connect provider (`dev/oidc-provider`, http://localhost:5556); `backend/.env.example` has the settings that point the API at both: copy it to `backend/.env` on a fresh checkout (the tests ignore `.env`), and run `npm install` in `frontend/`. Demo accounts and their password are in `README.md`.

Backend, from `backend/`:

```bash
uv run alembic upgrade head                      # migrate the dev database
uv run gobernar360 seed-demo                     # demo data; --reset deletes ALL data first
uv run gobernar360 create-operator --email ... --full-name ...   # first operator of a real installation
uv run gobernar360 send-email [--watch]          # deliver the email outbox over SMTP
uv run gobernar360 send-notices [--watch]        # hand notices to residents over to CiDi
uv run gobernar360 cidi-fake-inbox               # what the fake CiDi was sent
uv run gobernar360 import-idecor <slug> --radius --layers health,schools [--from-dir ../docs/idecor/samples]
                                                 # official urban radius and facilities
uv run gobernar360 assign-zones                  # work out again the zones of every located record
uv run gobernar360 notify [--no-send]            # queue notification emails (run on a schedule)
uv run gobernar360 snapshot-indicators           # this month's indicators (run daily); --from 2026-01 rebuilds
uv run gobernar360 purge-map-layers              # delete map layers expired 30+ days ago (run daily)
uv run gobernar360 purge-import-drafts           # delete files nobody finished loading in 30 days (run daily)
uv run gobernar360 purge-resident-sessions       # forget residents whose CiDi session is over (run every few minutes)
uv run gobernar360 purge-contacts                # forget who complained from the web when its time is over (run daily)
uv run gobernar360 export-municipality <slug> -o file.zip          # docs/municipality-archive.md
uv run gobernar360 import-municipality file.zip [--slug x] [--name y]
uv run gobernar360 backup | list-backups | check-backups | restore latest   # needs GOBERNAR360_BACKUP_KEY and pg_dump 16
uv run gobernar360 check-settings | migrate | serve | work                  # what the production stack runs
uv run uvicorn gobernar360.main:create_app --factory --reload --port 8000
uv run pytest                                    # runs against gobernar360_test, migrates it itself;
                                                 # tests/test_architecture.py shells out to `uv run lint-imports`
uv run pytest tests/procedures/test_summary.py::test_name
uv run pytest --cov --cov-report=term-missing     # statement + branch coverage; fails below 95 % ([tool.coverage])
uv run python tests/make_test_databases.py 5     # once: gobernar360_test_0..4 for parallel runs
GOBERNAR360_TEST_DATABASES=5 uv run python -m tests.run_mutmut run --max-children 4   # mutation
                                                 # testing, hours (mutmut + decorated functions)
uv run python -m tests.run_mutmut results        # survivors; `show <name>`: the diff ([tool.mutmut])
uv run ruff check .
uv run ruff format .                             # --check to only verify
uv run lint-imports                              # module-boundary contracts (.importlinter)
uv run alembic revision --autogenerate -m "..."  # then hand-edit, see Migrations
```

Frontend, from `frontend/`:

```bash
npm run dev                                      # http://localhost:5173, proxies /api to :8000
npm test -- --run                                # vitest component tests (jsdom + msw)
npm test -- --run src/dashboards/procedures/SummaryPage.test.tsx
npm test -- --run -t "test name"
npm run test:coverage                            # v8 coverage report in coverage/ (text summary + html)
npm run test:mutation                            # Stryker (stryker.config.mjs), hours; reports/mutation/,
                                                 # incremental: later runs only retest what changed
npm run lint                                     # oxlint
npm run build                                    # tsc -b && vite build (the type check)
npm run e2e                                      # Playwright
npx playwright test e2e/procedures.spec.ts
```

`npm run e2e` starts its own API (port 8001) and web server (5174), and wipes and re-seeds the `gobernar360_e2e` database on every run. It runs with one worker because specs share and mutate that seeded data. Single sign-on is off per municipality by default, so specs that use it call `configureNoetinger(page, { sso_enabled: true })` first. It also needs Mailpit and the OIDC provider running: `e2e/helpers.ts` runs `gobernar360 send-email` and reads messages from Mailpit's API (`theEmailTo`, `passwordLink`); Mailpit keeps old messages, so filter by a start time and use unique addresses.

A piece of work is finished when all of this passes (`docs/tasks/todo.md`): in `backend/`, `pytest --cov`, `ruff check .`, `ruff format --check .` and `lint-imports`; in `frontend/`, `npm test -- --run`, `test:coverage`, `lint`, `build` and `e2e`. Then add ` - DONE` to its brief's title and update the list under *What this is*.

## Architecture

### Layers and module boundaries

- `backend/src/gobernar360/core`: settings, engines and sessions, security, the error type.
- `backend/src/gobernar360/platform`: municipalities, users, sessions, access levels, audit log, people registry, status lights, overview, the geographic layer (`platform/geo`), and helpers shared by dashboards (`tenant_crud`, `listing`, `api_types`, `csv_export`, `clock`).
- `backend/src/gobernar360/dashboards/<key>`: one package per dashboard.
- `frontend/src/platform` and `frontend/src/dashboards/<key>` mirror the split.

Dashboards may import `core`, `platform` and `dashboards/registry.py`, never each other; `core` and `platform` never import a dashboard. `backend/.importlinter` enforces both and `tests/test_architecture.py` runs it inside pytest. Code needed by two dashboards moves to `platform`.

### Dashboard module contract

Each backend dashboard package exposes `module = DashboardModule(key, router, get_summary, indicators)` (`dashboards/registry.py`). `main.register_dashboards()` registers the modules (the CLI calls it too) and `create_app` mounts each router at `/api/dashboards/<key>`. `platform` reaches dashboards only through the registry:

- `indicators` is the dashboard's catalogue of headline indicators (`IndicatorDefinition`: key, unit, `higher_is_better`, `reconstructible`, Spanish `name`, `aggregate`). Every key `get_summary` returns must be in it with the same unit; names must match `overview.indicators` in the web app (a test checks it). Only `aggregate=True` indicators can be published.
- `name` is the dashboard's Spanish name and `report_tables(ctx, first_day, last_day)` optionally adds tables to the monthly report (no personal data: reports are handed out and published).
- `get_summary(ctx, date)` returns the indicators **as of that date**: today for the overview and for this month's snapshot, the last day of a past month when snapshots are rebuilt. Mark an indicator `reconstructible=True` only if it is computed from records that carry their own date (e.g. deliveries of the year up to the date); anything that depends on how data stands today is not, and its past months are never filled in.
- The platform keeps the monthly history (`indicator_snapshots`, written by `gobernar360 snapshot-indicators`, `platform/snapshots.py`), the targets (`indicator_targets`) and the evolution shown on the summaries and the overview (`platform/indicators.py`, `indicators_router.py`). Indicators combining two dashboards are defined in `platform/indicators.py` (`COMBINED_INDICATORS`) from catalogue keys, and shown only to members who can see both dashboards.
- Optional `alert_kinds` and `get_alerts(db, today) -> list[Alert]` feed email notifications (projects raises `milestone_overdue` in `dashboards/projects/alerts.py`). Optional `get_digest(ctx, first, last) -> list[str]` adds lines to the weekly digest: counts and names of projects or services, never of a resident.
- Optional `linkable` declares records other modules may point at, and `get_commitment_origins` tells where the commitments it recorded were taken (see Commitments).
- Optional `public_content` (`PublicContent`) offers more than lights and indicators for the public page, and `importable` declares files that load its records (see *Loading from spreadsheets*).
- Optional `parties` (`PartyRegistry`) declares records others may buy from, and `needs` says whether a record of another dashboard is needed here (see *Purchases dashboard*).
- An indicator's unit may be `money` (whole pesos) and its `higher_is_better` `None` when neither side is better.
- Optional `datasets` declares what a municipality may publish of it as open data (see *Open-data catalogue*).
- Optional `public_router`: what anyone can do without signing in (see *Monthly reports and the public page*).
- Optional `located` declares records with a place: they get maps, zones and breakdowns by zone from the platform (see *Located records*).
- `monthly=False` (maps) says the dashboard has no monthly status light: `registry.monthly_keys` leaves it out of the missing-light emails, the status routes, the monthly report, the public page and the cabinet's count of lights not looked at. Anything new that iterates dashboards for their light goes through it.

Inside a dashboard package the convention is: `access.py` (the `KEY` plus `Viewer`/`Editor`/`Admin` annotated dependencies), `models.py`, `schemas.py`, one `*_router.py` per resource, `summary.py`, `export.py` (CSV).

On the frontend, `src/dashboards/registry.ts` lists each dashboard with its key, icon, base path `/d/<key>` and a lazy-loaded `routes.tsx` (default export, renders the tabs and nested routes). `App.tsx` wraps each in `RequireDashboard`.

### Monthly reports and the public page

- `platform/reports.py` closes a month into `monthly_reports` with its content frozen as JSON; reopening supersedes the version and creates the next as a draft. `report_pdf.py` renders it deterministically.
- `platform/publication.py` copies what is published into `public_sites`, `public_dashboards`, `public_indicators` and `public_reports`; `public_router.py` serves `/api/public/...` from those only, through `core.db.public_session()` (role `gobernar360_public`, read-only, no tenant). Those tables have RLS policies that let anyone read and let the API role write only its own municipality's rows (`enable_public_copy_rls`). Never give the public routes the normal `get_db`/`Context`.
- **What a visitor does** (complaining) goes in `DashboardModule.public_router`, mounted at `/api/public/<slug>/<key>`, with its context from `platform/public_door.py` (`Depends(visitor_of(KEY), scope="function")`): scoped by RLS, of no user, and 404 without a public page or the dashboard. Such a route never finds a record by id, number or name, answers only what the visitor brought or proves to know with a code, and limits how much is written with `platform/visitor_limit.count`, never with a table of its own. Read a large body before the visit, not inside its transaction.
- **A published report shows only what the page publishes.** Its public rendition (`publication.public_report` with `_selection`) keeps the published dashboards and their published indicators, masks small counts and leaves out the dashboards' tables (free text). Anything that changes the selection calls `publication.refresh_site`, which renders the published reports again; `refresh_indicators` is only for new snapshots. Comments are checked with `publication.names_a_person` before publishing. When the operator disables a dashboard its publication choices are dropped (`forget_dashboards`).
- **What else a dashboard publishes** (the budget): `published_items` keeps what the administrator chose of `PublicContent.choices`, and `public_contents` the copy of what `build` makes of it. Item keys hold ids, so something deleted and created again is not published by itself. `build` returns only what is among the chosen keys, and no total the rest could be worked out from. The dashboard calls `publication.refresh_content(ctx, KEY)` in every change to what it can show; the platform refuses a copy whose texts name a person (`published_personal_data`), except names equal to one of `PublicContent.organisations`. `PublicContent.datasets` are files of open data, copied to `public_datasets` and served by `/api/public/<slug>/datasets/<key>`: the beginning of task 12.
- Suspended municipalities are skipped by `gobernar360 notify`.

### Open-data catalogue (`platform/open_data`)

- **Who:** `require_open_data_manager`: the administrators and the members with `memberships.manages_open_data`. The public page itself stays with the administrators. On the frontend, `managesOpenData(me)` and `src/platform/openData`.
- **A dataset** is a `DatasetDefinition` (`contract.py`), in `DashboardModule.datasets` or in `catalogue.PLATFORM_DATASETS`, plus what the municipality keeps of it (`OpenDataset`: shown or not, its texts, the file last uploaded); or only the latter, when the municipality created it (`own`). `catalogue.offered` puts both together. `external=True` says its data is not the platform's: people may replace it with a file and say its date, and its old versions keep their files. What the platform works out from its dashboards is neither uploaded nor dated by hand.
- **A version is something the public could see.** `versions.record` makes one, from `catalogue.copy`, when what is about to be shown is not what the last version showed: never create one elsewhere. What is changed while a dataset is hidden waits, with its author (`pending_author`), until it is shown. The author is a name, frozen and public on purpose; None means the platform did it. A route that changes what is published calls `publication.refresh_datasets` **before** its change, so that what had already changed by itself is not told as that person's doing, and passes `by` to `refresh_site`.
- Every `publication.refresh_*` takes the municipality's turn first (`_locked_settings`): the copies are deleted and added, and two at once would add them twice. What is read before it may be old; `datasets_of` reads again.
- `catalogue.copy`, called only by `publication.refresh_*`, writes the copies (`public_catalogs`, `public_catalog_datasets`, `public_dataset_versions`, with the CSV and JSON already made); the routes in `public_router.py` read nothing else. `import-idecor` and the daily snapshot run refresh them.
- **`catalogue.prepare` is the only way out.** It empties small counts, what names somebody of the registry and any cell that is not what its column declares. No dataset on offer can have a free-text column: a text has `values` (the closed list it belongs to) or is `official` (copied from the `source`), and a number must say whether it is a `count`. The platform's own screens may keep texts to publish (`kept`, and `official_name` for the names of officials, with `kept_in` saying which screen): never a dashboard. Only files somebody uploaded have free texts (`uploaded`), and whoever uploads columns that look personal has to say that they may be published. Leave totals out of a dataset: they give away the part that is hidden.
- **Old files follow today's rules:** they are made again from the kept data when the threshold or the registry changes (`made_from`), so a name hidden now cannot be read in an old version. The hash that tells versions apart ignores names that are hidden or stop being so: a version on the day somebody comes into the registry would tell.
- **Files** (`files.py`): a column is read one single way. One number that can only be written with a decimal comma (`95,5`, `1.250.300`) decides for the others; when none does (`950`, `1.234`), whoever uploads it is asked.
- **The indicator history follows the public page**: the published indicators, closed months only. A series with fewer than two values waits, because the national time-series API refuses the file.
- **Dates:** `dataModified` is when the data changed: what its data says or, for a file, what whoever uploaded it says; for data the platform brings, the moment a different content was seen. `modified` is that of the last version, except in the first one.
- `profile.py` writes `data.json` in the **national** profile, not the regional one; `vocabulary.py` has its closed lists. `tests/platform/test_open_data_profile.py` validates it with the schemas in `docs/standards/schemas/ar-metadata-profile`. Dataset keys, `municipalities.slug` and indicator keys are identifiers other portals keep: never change them.
- **Other files of a dataset** (`DatasetContent.resources`): a table, a stored document or a link, each a distribution of its own in `data.json`. Their copies are in `public_dataset_files`, written only when their digest changes and gone when the dataset is hidden (`forget_files`). `label` says which one the main file is of, and the log tells which parts came, were corrected or are gone.
- `formats` are CSV, XLSX (`xlsx.py`; the same content always gives the same bytes) and JSON. `keeps_versions=True` keeps the old files of a dataset of the platform: never when what goes out depends on a decision that can be taken back.
- Its addresses answer `HEAD`, which `pydatajson` uses to check links, and are built from `APP_URL`.

### Transparencia activa (`platform/transparency`)

- The four datasets the Province invites municipalities to publish (`datasets.py`), made from tables of the platform, not of a dashboard: `salary_scales`, `officials`, `staff_names_decisions`, `ordinances`. Whoever manages the open data keeps them; showing each one is the same switch as for the others.
- **The names of the officials are personal data.** By default the staff list has post, category and basic salary, in the order of the scale. Only `StaffNamesDecision` (administrators, `decide_names`) opens the columns of the template, and its dataset keeps no old files, so taking it back removes the names everywhere. `test_by_default_no_name_goes_out_in_anything_anybody_can_read` searches every public answer: a new way out has to be added to it.
- Every other text is refused on saving if it names somebody of the list or of the registry (`platform/names.py`: `NameFinder`, `PersonFinder`, which `publication.names_a_person` uses too).
- Tables are saved whole, one public version each time, with the `base` they were opened at (409 `table_changed`).
- `package.py` reads the public copies only: the package for the Province cannot have more than what anybody can download.

### Tenant isolation (row-level security)

All municipalities share one database, separated by PostgreSQL RLS, not by query filters:

- Tenant tables use `TenantMixin` (`municipality_id`). Their policy compares it with the transaction-local setting `app.municipality_id`.
- The API connects as `gobernar360_app`, which owns no tables, so RLS applies. Migrations, seeding and test factories connect as the owner role (`admin_database_url`), which bypasses it.
- `get_db` gives one session and one transaction per request. `platform.access.get_context` checks the membership and calls `set_tenant`; a route receives a `RequestContext` (`ctx.db`, `ctx.municipality_id`, `ctx.user`, `ctx.membership`).
- **Flush, never commit**, inside request code: the setting is transaction-local, so after a commit the session sees no tenant rows.
- **Foreign keys are not subject to RLS.** Every id received in a request body must be loaded with `tenant_crud.resolve()` before being stored, or a row could point at another municipality's data.
- Writes go through `tenant_crud.create_entity` / `update_entity` / `delete_entity`, which set `municipality_id`, the audit columns, and append to the audit log.

### Production (`operations/`, `deploy/`, `docker-compose.prod.yml`)

- The guide for whoever installs it is `docs/instalacion.md`; keep it true. `./deploy/test-stack.sh` builds the images and tries an installation whole (refuses the example's passwords, screens under HTTPS in `frontend/e2e-stack`, backup, loss, restore, upgrade). It needs Docker.
- Only `migrate` and `backup` are given the owner of the database. The API refuses to start in production with a role that owns tables or bypasses row-level security (`operations/checks.py`), so a command that runs in `work` must go municipality by municipality with `tenant_session`.
- **A new migration** also changes `SCHEMA_REVISION` in `core/db.py`: `/api/health/ready` answers 503 with any other (a test checks that it is the last one).
- **The security policy** is in `deploy/web/Caddyfile`. Nothing may be loaded from another site nor run inline (`public/boot.js` is a file for that reason); a new map background has to be added to it, and `tests/operations/test_deploy.py` says so.
- A daily or constant job goes in `cli._work_jobs`; it has to be safe to repeat, because starting again runs today's.
- Logs never have data of people: the route with the names of its parameters, no addresses, no values of statements. Do not log a request's body, an email or a document.
- Failed sign-ins are limited in `platform/login_limit.py`, the same for emails without an account.

### Municipality lifecycle (`platform/lifecycle`)

- Export, restore and deletion of a whole municipality work out its tables from the models (`tables.municipality_tables`): a new dashboard needs nothing. A table that must not be in the archive says why with `not_exported(...)` in its `__table_args__` (copies made again, secrets of the installation). Format and rules: `docs/municipality-archive.md`.
- Rows travel as the JSON text PostgreSQL makes of them and identifiers are replaced wherever they are written, JSON and paths included. So **write an id of ours as a plain UUID with its dashes** in any text or JSON column: another spelling would not be found when restoring.
- `tests/platform/test_lifecycle.py` compares every `GET` without path parameters between a municipality and its copy, and `tests/platform/test_isolation_audit.py` looks in all of them for identifiers of another municipality: a new list route is covered by both without doing anything. A table with `municipality_id` and no policy has to be added by hand to `WITHOUT_POLICY`, with a reason.
- `platform_events` (no foreign key to the municipality) records who did each one. Suspending a municipality also takes its public page down (`publication.refresh_site`).

### Access

Sessions are an opaque token in the `g360_session` cookie (hashed in the `sessions` table), which also holds the active municipality. A municipality the operator suspended (`municipalities.suspended_at`) is refused by `get_context` on every request (`403 municipality_suspended`) and left out of `/auth/me` memberships (listed in `suspended_municipalities` instead); the session keeps its active municipality so resuming needs nothing else. Any new route that works inside a municipality must go through `get_context` to honour this. Levels are `VIEWER < EDITOR < ADMIN` per dashboard; a municipality admin is `ADMIN` on every enabled dashboard; the platform operator sees configuration only and never reaches dashboard routes. Routes declare the level by their context parameter type (`ctx: Editor`).

Unsafe methods under `/api` are rejected without the header `X-Requested-With: gobernar360` (CSRF protection). The frontend `api()` client and the pytest `client` fixture both send it.

### Linkable subjects

One module points at another's months or records only through `platform/subjects.py`. A subject is `(dashboard_key, kind, ref)`: kind `month` exists for every dashboard (`ref` is `2026-10`); other kinds are declared in `DashboardModule.linkable` (`LinkableRecord(kind, search, describe, min_level)`; projects and the objectives of the plan: `dashboards/projects/subjects.py`). A table that links uses `SubjectMixin` plus `subject_check()`.

- **On write** pass the request's `SubjectIn` through `subjects.resolve()`: there is no foreign key behind a link. Missing and not-visible get the same answer on purpose.
- `LinkableRecord(funds=True)` is money something can be charged to (budget lines); `resolve(..., funds=True)` accepts only those and `/subjects/kinds` says which they are. A project's `budget_line` works this way, so Projects does not know the budget.
- **On read** use `subjects.present()`; never store or return a linked record's name by other means. `describe()` ignores who is asking and is only for copies that are `redact()`ed later (meeting minutes). Agenda items about a light store no title for the same reason.
- **Reverse view:** `/api/subjects/...` lists the open commitments about a subject the member may see. `StatusStrip` and `<SubjectCommitments subject>` show it; a new record page only has to render the latter.
- `tests/platform/test_subjects.py` exercises the contract with a dashboard that exists only in the test.

### Commitments

Any member gives one to any other, with or without a meeting; `platform/commitments.py` is the only place that decides who sees each (`visible`, `load`), who changes it (`rights`) and who is told (`_tell`). `Commitment.source` is the dashboard that recorded it, None for informal ones.

- Routes need only `Context`, not a dashboard grant: never query `Commitment` there without `visible(ctx)` or a narrower `relation`. To whoever may not see one it is 404, administrators included.
- The cabinet owns only `cabinet_taken` (the agenda item of each) and `cabinet_carryovers`. Inside `dashboards/cabinet` start every query from `present.taken()`, or informal ones leak into its figures.
- A meeting's label is shown only to members with the source dashboard (`sees_source`).
- `agreed_due_date` is the date a commitment was given for; only a cabinet editor, while its meeting is open, changes it with the date (`reschedule(..., agreed=True)`). The cabinet's summary and indicators judge by it (`summary._judged`); lists and minutes by `due_date`.
- An owner who left (`commitments.left`, `left_behind`): removing a member answers what they still owed and whoever removes them may see, plus a count of the rest; the platform operator only gets the count. Whoever gave an informal one gets an `owner_left` notice.
- `times_postponed` reaches whoever owes a commitment even without access to its source: decided on purpose.
- Notices (`commitment_notices`) are in-app only; do not confuse them with `platform/notifications.py`, the emails. A notice that stops being true is deleted while unread (`_forget_unread`).

### API conventions

- Errors always have the shape `{"error": {"code", "message", "details"?}}`. Raise the constructors in `core/errors.py` (add a new one there for a new code); the frontend maps `code` to a localized text in `platform/errorMessage.ts`.
- Lists use `platform/listing.py`: `PagingParams`, `Page[T]`, `page_of`, and `contains()` for accent- and case-insensitive search.
- Anything depending on the current date takes the `Today` dependency (`platform/clock.py`, Argentine local time) so tests can pin it with `client.app.dependency_overrides[get_today]`. Recording when something happened takes `Now` (`get_now`); `tests/complaints/factories.py::pin_clock` pins both.

### Email, accounts and notifications

- **Never send email from request code.** Queue it in the request's transaction: `platform/email_templates.send(db, to, municipality_id, key, **params)` renders the municipality's text (or the default) to HTML plus plain text and calls `outbox.enqueue`; `send-email` delivers it (row lock with `SKIP LOCKED`, backoff, `failed` after 20 attempts).
- **Email texts** are templates: defaults under `email.templates.<key>` (subject + HTML) in the backend locale file `src/gobernar360/locales/es-AR.json`, overridable per municipality in `email_templates` (Configuración). `email_templates.Spec` lists each key's allowed and required `{{variables}}`; saves are sanitised with `nh3` and validated. Values are HTML-escaped when filled in, except `Html(...)` ones the code built. Other backend texts use `platform/texts.text()`, which raises on a missing key or placeholder.
- **Configuración** (`platform/settings_router.py`: `build_router(context)` serves `/api/admin/settings` and `/api/admin/email-templates` to municipality admins and the same routes under `/api/platform/municipalities/{id}` to the operator, as `members.build_router` does) stores `municipality_settings` and `email_templates`. Both are platform tables (no RLS) because sign-in and recovery read them before a municipality is chosen; routes filter by `ctx.municipality_id`.
- **Passwords are chosen only through links** sent to the account's own address (`platform/accounts.py`): `users.password_hash` is NULL until then. Tokens are single use (an `UPDATE ... WHERE used_at IS NULL` is the check), expire, and are stored as SHA-256. `accounts.set_password` closes sessions and revokes outstanding links; use it for every password change.
- **Adding a member must look the same whether the email had an account** (`platform/members.py`): a new or never-activated account gets an invitation, an existing one a notice, same response. Password recovery likewise answers 204 for any address and rate limits per address hash for known and unknown ones alike.
- **Members** (`platform/members.py`): `GET .../users` is paginated (`Page[MemberOut]`, `limit`/`offset`); the UI offers 10/20/50 per page through `Pager`'s `pageSizes`. Adding one person and importing a CSV (`platform/members_csv.py`, `POST .../users/import` with the decoded text, `GET .../users/import-template.csv`) share `_add_member`; an import validates every row before applying any, the last row per email wins, and it must leave at least one administrator.
- **Notifications** (`platform/notifications.py`): recipients are the municipality's `notification_emails` list, or, when empty, the members with ADMIN level on the alert's dashboard; an address whose account is in `notification_opt_outs` for the kind is skipped. `notifications_sent` (a tenant table, unique per address, kind and event key) is claimed with `INSERT ... ON CONFLICT DO NOTHING` in the same transaction as the email, which is what makes each event go out once. The kinds of the platform itself (`platform/watch.py`: a light that turns red, an indicator that drifts from its target, an overdue commitment) are sent once per streak or date, which is what their event key says; an informal commitment is told only to whoever owes it. `platform/digest.py` writes the weekly digest for `municipality_settings.digest_emails` (none: not sent). A new kind needs `email.templates.<kind>` and `email.items.<kind>` in the backend locale, and `account.notifications.kinds.<kind>` and `settings.templates.keys.<kind>` in the frontend one.
- **CiDi sign-in** (`platform/cidi_router.py`): members and residents go through one `IdentityPort` (`cidi/ports.py`; `cidi/fake_identity.py` is the only one there is, and production refuses it). The attempt, kept on the server, says why they left (`staff`, `link`, `resident`), for which account or municipality; nothing that comes back can change it. Never store a CUIL that came from CiDi, only `cidi.sign_in.of_member` / `of_resident`, fingerprints that take `GOBERNAR360_SECRETS_KEY`. A member links their account from *Mi cuenta* with their password (never type a CUIL into an account). `municipality_settings.cidi_enabled` is the switch over everything of CiDi, notices included (`resident_notices.policy`): read what a municipality chose through the functions that look at it, never the other columns alone. A `cidi` session reaches the municipalities with `cidi_staff_enabled`, needs level 2 where the member is an administrator (`access.needs_level`, on every request) and never operates the platform. Use `access.PASSWORD`/`SSO`/`CIDI`, and compare with `PASSWORD` when something takes the account's own password.
- **Residents** (`platform/residents.py`) are not members: their own table, cookie (sent only to `/api/resident/{slug}`) and dependency. Every route under `/api/resident/` takes `Resident` or `VerifiedResident` (`tests/platform/test_residents.py` checks it, and calls every staff route as one). A dashboard serves them with `DashboardModule.resident_router` (complaints: `intake.submit_verified`, where the name is `resident.full_name` and never one of the request). The name exists only with level 2 and goes with the session. `resident.person` is who they are in that municipality: put a unique index on it to take one answer from each. On the frontend, a 401 of `/resident/` does not end the member's session (`api/client.ts`).
- **Single sign-on** (`platform/sso.py`, `sso_router.py`): the provider comes from `GOBERNAR360_OIDC_*`; a municipality allows it with `municipality_settings.sso_enabled` (off by default). Sessions record `auth_method`; an `sso` session only reaches municipalities that allow it (`access.reachable`, checked in `get_context` on every request) and never passes `require_operator`. Only existing, active accounts with a provider-verified email are signed in; nothing is created. The HTTP client is the `get_http_client` dependency so tests can put `tests/fake_oidc.py` behind it.

### Field work (`platform/field*.py`, `frontend/src/platform/field`)

- **Visits and inspections** point at a record by `Subject`, like commitments: a visit (`field_visits`) is given to one member; an inspection (`field_inspections`, with `field_photos`) is what somebody saw, and **never changes**: another one corrects it (`corrects_id`). No route updates or deletes one.
- **Who:** giving needs EDITOR on the record's dashboard (`subjects.can_edit`); receiving or inspecting needs to know what the record is (`subjects.knows`, the kind's `min_level`: complaints are `editor`). Whoever may not know it gets 404 for its history and photos. The list of visits is each member's own. Removing a member drops their open visits (`field.drop_visits_of`).
- **Sending twice is harmless:** the inspection's and the photo's ids are made by the client (UUID, no server default). `PUT` with the same id by the same user answers what was stored (200, nothing changes); the id of another user or municipality is 404 and never revealed (a savepoint around the insert, since a primary key is not subject to RLS). Delivery 2 (installable, queue in IndexedDB) relies on this and changes no API.
- **Position** goes through `geo.geojson.location_geometry(..., ("Point",))` like any typed location, but an inspection is not a located record (no zones). The phone's clock (`recorded_at`) is kept beside the server's (`received_at`); `clock_off` says when they disagree.
- **Never public:** nothing of these tables is read by publication, reports or open data (`tests/platform/test_field_never_public.py`). Photos go through `platform/photos.py`, read before the request's turn and cleaned before any lock.
- A linkable kind may say where its records are with `LinkableRecord.place` (latitude, longitude): it feeds the way there of a visit (`subjects.place_of`). A complaint's label is its number and type, never the resident or the address.

### Notices to residents (`platform/resident_notices.py`)

- A dashboard tells a resident with `resident_notices.queue(ctx, person, kind, event_key, subject, message, **params)` in the transaction of the change, and declares its kinds in `DashboardModule.notice_kinds`; each kind needs `email.templates.notice.<kind>` in the backend locale and `settings.templates.keys.notice.<kind>` in the frontend one. The first use is Complaints (`lifecycle.NOTICE_KINDS`).
- **Only `message` and `params` reach the resident.** Never pass an internal note, a timeline text or anybody else's data; tests look for them in everything sent. The text is frozen in the row.
- Once per event: `_lock_event` plus the unique `(event_key, person_id, channel)`.
- **Never say that anybody was notified** (`notificado`, `fehaciente`...): the only wording is "Entregado a CiDi", `handed_over` in the code. `tests/platform/test_notice_settings.py` searches both locale files.
- `platform/cidi` is a port (`ports.py`) with a fake. There is no real adapter: phase B of task 19 sets `cidi.live_adapter`, built per municipality from `connection.load`, which only `notice_delivery` may call (a test checks it). Do not invent CiDi's interface.
- Whoever is not in the registry but left an email (a complaint from the web) is written to with `resident_notices.write_to`: the same templates, no `resident_notices` row.
- **Photos** people send go through `platform/photos.py` (`read`, `clean`), which keeps a new JPEG and nothing else the file said.
- Connection secrets go through `core/secrets.py` (Fernet, `GOBERNAR360_SECRETS_KEY`) and never into a response, the audit log, a log message or an error. The names in `connection.PLAIN_VALUES` are plain; any other is secret.
- Saved by `PUT .../settings/notices`, apart from the rest of Configuración.

### Geographic layer (`platform/geo`)

- **Located records.** To give a record a place: add `LocatedMixin` to its model (with `location_kinds` if it takes lines), call `enable_location("<table>")` in the migration, and declare a `LocatedRecord` (`geo/contract.py`) in the module's `located`: its filters (a Pydantic model with the list's filters), `conditions` and SQL `metrics`. Maps, breakdown by zone, review list, location routes and the zone profile then work without more code (`tests/platform/geo/test_contract.py` does it for a made-up dashboard). On the frontend, add its `LocatedKind` to `dashboards/registry.ts`, its texts under `geo.metrics`, `geo.map.labels`, `geo.breakdown.titles` and `geo.unzoned.titles`, a map tab with `RecordsMap`, `<ZoneBreakdown>` in the summary and `<LocationPanel>` in the record's screen.
- **`record_zones` is written only by triggers** (migration 0019): for every version of every zone, not just the current ones, so past periods keep their boundaries. `location` columns hold GeoJSON dicts (`geo/types.Geometry`) and are deferred, so lists do not load them. Read the current zones with `selectinload(Model.zones)`; after changing a location, `db.expire(entity, ["zones"])`.
- **Never move a boundary in place**: `zones.move` closes the version and adds another. Triggers take an advisory lock per municipality (shared for records, exclusive for boundaries), or concurrent changes would miss each other.
- **Sensitive records** set `individual_level`. Whoever is below it must never receive a record, a location, the zone of one record, or counts narrowed by a filter; everything else goes through `aggregates.by_zone`, which hides small counts (`suppression.py`). A new response with a household's zone or place must check `social.access.sees_households_on_map`.
- **Map settings** (background, provider key, small-count threshold) are columns of `municipality_settings`, saved by `PUT .../settings/map` and never touched by `PUT .../settings`. A new background goes in `geo/backgrounds.py` with its attribution, plus its name and description under `settings.map.backgrounds` in the frontend locale and `settings/testData.ts`. The provider key reaches every member's browser, so it is validated to be safe in an address and left out of the audit log.
- **Official geography.** `geo_reference_features` (public facilities) is written only by `import-idecor` (`reference_import.py`, reading through `idecor.py`) and read by any member; they are not located records. The official boundary is an ordinary zone whose version says where it comes from (`ZoneVersion.source`); one moved by hand has none. `idecor_key` and `conae_layer` are settings only the operator writes (`PUT /api/platform/.../settings/geography`); the satellite background exists only with a layer (`backgrounds.offered`).
- **Past days.** `aggregates.by_zone` with a past `as_of` leaves out records created later, and whoever gets only counts has `as_of` moved to the end of its month (`_whole_month`).
- **Zone edits** must send `base_version` (422 without it, 409 when stale). The GeoJSON import reads at most `MAX_IMPORT_BYTES` of the body, before parsing it.
- **Leaflet takes strings for HTML**: labels and marks are built from elements with `textContent` (`platform/geo/layers.tsx`), because names are typed by people. Map components are lazy-loaded.

### Maps dashboard (`dashboards/maps`)

- A context tool: background, zones and official IDECOR layers on one map, saved views and a PNG capture. No indicators (empty summary) and no located records of other dashboards; VIEWER is all it needs.
- **Catalogue** (`catalogue.py`, global for now): each layer lists the properties kept (`PropertyRule`, with its Spanish label); `keep` drops everything else on arrival (producers' names, contact data), so it never reaches the database or the browser. `tests/maps/test_catalogue.py` checks the rules against the saved answers in `backend/tests/maps/samples`, and a test keeps `maps.properties.*` in the frontend locale in step. `health` and `schools` stay the reference layers of `import-idecor` (no expiry).
- **Layers** (`layers.py`, tenant tables `map_layers`, `map_layer_features`) are fetched the first time a member turns one on (`POST .../layers/{key}/load`, the job runs after the request commits with `platform/jobs.AfterCommit` and never holds a connection while IDECOR answers), over the urban radius box or the zones' box, and expire after 30 days (`TTL`); an expired or failed one keeps its old copy (`stale`). `municipality_settings.map_cache_limit_mb` (null: no limit; 0: nothing stored) evicts the least recently used; a layer larger than the limit is refused (`map_layer_too_large`). It is saved by `PUT .../settings/map-layers`, apart from the rest of Configuración, and the *Capas* tab (`LayersCacheForm`) shows it to the municipality's own administrators. `gobernar360 purge-map-layers` deletes layers expired for more than 30 days.
- `GOBERNAR360_IDECOR_MODE=fake` reads the saved samples instead of IDECOR (the e2e suite uses it); production refuses it.
- **Views** (`map_views`, `views_router.py`): owned by `ctx.user`, private unless `shared`; one the caller may not see is 404 (`_seen`), and without the Maps grant the dashboard route refuses first. Zone ids go through `tenant_crud.resolve`, layer and background keys are checked against the catalogue and the usable backgrounds; on open, what no longer exists is skipped and counted. The link is `/d/maps/v/<id>`, looked up in the receiver's active municipality.

### Loading from spreadsheets (`platform/imports`)

- The pipeline of task 06: `reader` (CSV and XLSX to cells), `values` (amounts and months), `service` (stages), `writer` (apply and undo), `router` (`/api/imports/...`). A dashboard declares `ImportableEntity` (`contract.py`) in `DashboardModule.importable`; its `check` returns an `ImportPlan` and writes nothing. `tests/imports/test_pipeline.py` has the smallest one.
- `check` must use the API's own schemas (`validation.validate`) and reject a row with a `Problem` (text under `imports.problems.*` in the backend locale), never raise for one. It runs again when the file is applied; if the result changed since it was shown, nothing is written.
- Write only through the `Writer` it is given: it leaves the audit entries and what undoing needs. Records it creates are not in the session; give them `new_id()` so others in the file can point at them, and create those pointed at in an earlier call.
- Frontend: `<ImportsPage dashboardKey refresh>` is the whole screen; it knows no dashboard. Its tab is `load`, named `imports.tab` in every one.
- Each dashboard's files are in its `imports.py`: people (Economic and Social, both through `platform/people_import.py`), projects with milestones, environmental values, procedures with requirements, and the budget's two.
- Names of other records go through `catalogue.Catalogue`: it finds them without minding case or accents and adds the new ones only if whoever loads the file could add them by hand (`make=None` otherwise). Call `settle(accepted)` once per row.
- **Conflicts.** A row that says something else than what is loaded returns `RowResult.conflicts` and follows `SourceRow.decision` (that row's) or the file's option. A kind of file about people sets `personal=True`: once loaded, the import forgets whose each row was.
- **Large files** (more than `jobs.LARGE` rows) are applied and undone after the request (`jobs.py`, through `platform/jobs.AfterCommit`): one transaction for the work, others for its progress, which `GET /imports/{id}/progress` reads. Meanwhile every other route of that file answers 409 `import_running`. Write through the `Writer` in lists, never one by one: it is what tells how far it got.

### Budget dashboard (`dashboards/budget`)

- **Classifications are data**, never columns: `Classification.concept` and `level` are what code may rely on, not names. "The areas" are `figures.area_classification` everywhere.
- **Money** is `Decimal`/`NUMERIC(18,2)` with the budget's currency, and text in JSON (`schemas.Money`); use `model_dump(mode="json")` for audit traces. Only ratios are floats. Round when drawing.
- `budget_amounts` holds what moved in the month, not the year to date; phases are rows (`models.PHASES`).
- Percentages are never stored or received: correct the amounts (`PUT /lines/{id}/amounts`) and they follow.
- **Every way a line changes records it** in `budget_line_events` through `history.py` (`record` in a route, `record_import` for a file applied or undone), with its values as text before and after. A new route that changes a line must do it too. The panel is `HistoryPanel.tsx`.
- Typed amounts use `platform/money/MoneyInput` (any dashboard), whose `amounts.ts` reads as `platform/imports/values.py` does: change both, with the cases their tests share.
- Every change that can be published ends with `publication.refresh_content(ctx, KEY)`.
- Sample files and what each must give: `backend/tests/imports/files`.

### Purchases dashboard (`dashboards/procurement`)

- The model has the names and codes of **OCDS 1.1.5**: a new field goes by the standard's name, and the Spanish one lives in the locale file. `ocds.py` is pure and never looks at today's date.
- **A release is what anybody may read.** Every release, whoever downloads it, goes through `ocds.py`. A test that adds a field must pass `tests/procurement/ocds_schema.assert_release`, and one about something internal must look for it in the release, the page and what a viewer gets (`test_awards._told`).
- **Offers and proposed awards are reserved** until an award is in force (`processes.offers_are_known`, `access.sees_reserved`). Any new response with them, or with a count of them, must check it.
- **Parties** (`platform/parties.py`): suppliers are actors of Economic, linked by `Subject` but shown only through `parties.present`, or `parties.organisations` for anything that leaves the municipality. Never `subjects.present`, and never a name stored here. A registry calls `subjects.refuse_if_used` before deleting and `publication.refresh_dependents` after changing one.
- Every write begins with `processes.locked`, reads its part again with `reread`, leaves an entry with `history.record` and ends with `processes.changed`. The states of past days come from those entries (`history.states_on`).
- "Today" in the web app is `todayIso()`, Argentine time as the API's.

### Surveys dashboard (`dashboards/surveys`)

- **An answer is of nobody.** `surveys_responses` has the day and perhaps a zone: never add a person, an hour, an address or anything that ties it to `surveys_devices`, which only stops a browser from answering twice. No route returns one response, not even to administrators; everything goes through `results.py`, which gives nothing under the municipality's `small_zone_threshold` and hides small zones per question with `geo.suppression.hidden_cells`.
- What an open survey asks is fixed (`survey_not_draft`); closed is final; repeating one is `POST .../copies`. `Survey.state_on(today)` is the state to show: after `closes_on` an open one is closed though nobody closed it. `public._answerable` is the same in SQL.
- No free-text questions: people write who they are.
- **Topics** (`models.TOPICS`) are the indicators `surveys.satisfied_<topic>`, of the year up to a day in every survey that asked. A new one goes in the model and its CHECK, `schemas.Topic`, `summary.NAMES` and, on the frontend, `types.TOPICS`, `surveys.topics` and `overview.indicators`.
- Public addresses are shared with `platform/SharePanel.tsx` (link and QR).

### Traffic dashboard (`dashboards/traffic`)

- **No personal data, by design**: counts and kinds. Schemas refuse unknown fields, and a test fixes the columns of `traffic_incidents`. A column for a name, a document or a plate is a decision to write first in its brief.
- `access.sees_detail` (editors and above, the same level as `incidents.individual_level`) decides who gets the address, the zones and the reserved `circumstances`. Every response goes through `incidents_router.present`, the trail keeps `[reserved]`, and a viewer who searches by place gets 403.
- The metrics by zone are of the year in the filters, or of this one: whoever gets only counts cannot filter them.
- `traffic.fines_month` is of the last month somebody loaded, since the current one is known when it ends.

### Jobs dashboard (`dashboards/jobs`)

- **Applicants are for editors and above**: every route of `applicants_router.py` asks for `Editor`, and viewers get only `ApplicationCounts`. `jobs_people` is this dashboard's link table to the people registry.
- The employer is a party (`platform/parties.py`), like the suppliers of Purchases: shown with `parties.present`, published with `parties.organisations`, and kept by `public.needs`. `platform/parties/` on the frontend has the select and the name both use.
- `Offer.state_on(today)` is the state to show (`expired` is never stored) and `offers_router.still_open` the same in SQL. `Application.state_on` is the day it got its state, which for a hired one is when it counts.
- What residents read (`public.build`) never has anything of the applicants. Every write to an offer ends with `publishing.refresh`.

### Migrations

Alembic revisions are numbered sequentially (`0009_procedures.py`). After autogenerating: import the new models module in `migrations/env.py` if it is a new package, and call `enable_tenant_rls("<table>")` for every new tenant table (it enables and forces RLS, creates the policy and grants the API role). Platform tables without `municipality_id` need `grant_app_access()` instead. A table missing these is invisible to the API or, worse, not isolated.

### Frontend conventions

- **Look** (design 4, "Inicio por áreas", `docs/design/propuestas-2026-12`): `src/theme.ts` has the colors, the sizes and the defaults of each Mantine component, and `src/global.css` what the theme cannot say. Use `--g360-page`, `--g360-nav`, `--g360-series` (the one series of a chart), `--g360-better` and `--g360-worse` instead of a color of your own, and look at every screen in both themes. Sizes go in `rem`: people change the size of the letters in the header (`platform/display`), which changes the page's.
- **Menu:** a dashboard says its `group` in `dashboards/registry.ts` (`platform/navigation.ts` has the groups); the menu at the side, the one at the bottom of a phone and the overview follow from it. `headline` is the indicator that speaks for it on the overview, and `overview` an optional block of its own over the tiles (the government plan). A group with a single thing is shown as that thing.
- A month's light is `StatusLight`: each state has its own shape, never only its color.
- All user-facing text lives in `src/locales/es-AR.json` (Spanish, the only locale); components use keys through `useTranslation`. Code, identifiers and comments are English.
- Server state goes through TanStack Query with the thin `api()` wrapper in `src/api/client.ts`; each dashboard has its own `api.ts` and `types.ts`. A dashboard's `api.ts` is `dashboardApi(KEY, { refresh, placeholder, answerless })` (`platform/dashboardApi.ts`: `BASE`, `BASE_PATH`, `useGet`, `send`, `useAction`) plus its own hooks. A state or kind written out is a `LabelledBadge` (colors and locale prefix as parameters); chart ink is `platform/chartInk`, and months and selectable years are in `platform/years`. Mutations use `platform/useAction.ts`, which invalidates the given query keys and exposes a displayable error.
- The dev server proxies `/api` so the session cookie stays same-origin; do not call the API on another origin.
- Every named table column in a dashboard uses `<HelpTh help={t('<dashboard>.help...')}>`. `dashboards/tableHeaders.test.ts` fails on a plain `<Table.Th>` and `dashboards/helpKeys.test.ts` fails when a help key has no text.
- **Dates** are written and shown as DD/MM/YYYY: inputs use `<DateField>` (`platform/DateField.tsx`, ISO value in and out) and text `formatDate`. Never `type="date"`, which follows the browser's language; `platform/dateFields.test.ts` fails on it. Tests type dates as people do (`fill('15/01/2030')`).
- **Lists of people** use `<PersonSelect>` / `<PeopleSelect>` (`platform/PersonSelect.tsx`), which are searched by typing; `platform/personLists.test.ts` fails on a plain one. Tests choose with `choosePerson` (`src/test/person.ts`, `e2e/helpers.ts`). `useMembers` (`platform/directory.ts`) lists the municipality's members for any of them.
- **Lists:** every table has a `SearchInput` and a `Pager` with 10/20/50 per page. Lists the API paginates use `usePaging(key)` plus `fitPage(paging, query)` and send `q`, `limit`, `offset` (backend: `PagingParams`, `SearchText`, `listing.every_word`); lists the API returns whole use `useLocalTable(key, items, text)` (`platform/paging.ts`), which searches in the browser ignoring accents. `EditableList` catalogs get both once they exceed 10 items.
- **Confirmations** use `useConfirm()` (`platform/confirmContext.ts`, modal rendered by `ConfirmProvider` in `main.tsx` and the test `renderApp`), never `window.confirm`; tests answer it with `answerConfirm(user, accept, title)` from `src/test/confirm.ts`.
- Municipality administration is one screen, *Configuración* (`/admin/settings`, `platform/AdminRoutes.tsx` and `platform/settings/`), the only link of the administrators in the menu besides the group *Transparencia*: reports, the public page and the open data (which members with that permission see too). The old addresses `/admin/users` and `/admin/zones` redirect to its tabs. There is a *Ayuda* link for everybody (`/help`, `platform/HelpPage.tsx`, texts under `guide.*` in the locale): **when a feature changes how something is used, update its section there.** The operator reaches the same *Configuración* screen for any municipality at `/platform/municipalities/:id/settings` (`MunicipalitySettingsPage`); `settings/scope.ts` tells the screen which API base and query keys to use. What can be configured is ordered in tabs by kind (`ALL_TABS` in `SettingsPage.tsx`: `emails` at the screen's address, then `access`, `users` (`UsersAdminPage`), `maps`, which holds the kind of map and the zones page, and `layers` (`LayersCacheForm`: the space the stored map layers take, deleting them, and the limit); the municipality's own administrators get `users`, the zones and, when the Maps dashboard is enabled for them, `layers`; the operator, who sees the same screen for any municipality, gets none of those: the municipality page has the users and zones for them); a new setting goes in the tab of its kind, and one that fits none in a `general` tab, to be added before the rest. Tabs are mounted when first opened and then only hidden, so they keep what is half typed. Email texts are edited with `settings/RichTextEditor.tsx`, a Tiptap editor with a Mantine toolbar (links may point at placeholders such as `{{link}}`).
- A dashboard's summary page starts with `<StatusStrip dashboardKey year />` (the monthly status lights, with each month's indicators when asked for) followed by `<HeadlineIndicators dashboardKey />` (cards with evolution and targets); its parameters page includes `<IndicatorTargets dashboardKey />`. All three live in `platform` and need only the key.
- Indicator names are `overview.indicators.<key>` in `es-AR.json`.

### Tests

- Backend tests hit the real `gobernar360_test` database: `conftest.py` sets the database env vars before importing the app, migrates once per session and empties every table after each test (with `DELETE`, faster than `TRUNCATE` for a few rows). It also swaps in a cheap argon2 hasher and builds the app once per session (`app` fixture; `client` clears `dependency_overrides` after each test). With `GOBERNAR360_TEST_DATABASES=N` each test process takes its own `gobernar360_test_{k}` (advisory lock), re-chosen after a fork; mutmut needs it, ordinary runs do not. Data is built with `tests/factories.py` and `tests/<dashboard>/factories.py`, which write through the owner connection; assertions go through the HTTP `client`. New tenant resources get a cross-municipality isolation test.
- Emails are asserted from the outbox table (`emails_to`, `link_token`, `accept_invitation` in `tests/factories.py`; `body` is the plain text, `body_html` the HTML); `make_user(password=None)` is an invited account; `configure(municipality, notification_emails, sso)` sets Configuración. `tests/fake_smtp.py` is a real SMTP server for transport tests; settings are changed per test with `monkeypatch.setattr(get_settings(), ...)`.
- Frontend component tests render with `renderApp` (`src/test/render.tsx`) or the dashboard's `testRender.tsx`, and mock HTTP with `mockApi` / `mockApiError` (`src/test/server.ts`, msw). Unhandled requests are errors; default handlers answer every dashboard's `GET .../status` `GET /subjects/.../commitments` and `GET /members` with `[]`, `GET /notifications` with empty lists (so summary and record pages render their `StatusStrip` and commitments), `GET /auth/sso` and `GET /overview`. Use the `t()` helper exported by `src/test/render.tsx` instead of hard-coding Spanish copy.
- Every component test ends with a snapshot of the screen it leaves (`src/test/setup.ts`): once no request is in flight and no spinner shows, `screenText()` (`src/test/screen.ts`: the text, accessible names and placeholders, one per line; select options and the status strip left out) is compared with `__snapshots__/<file>.snap`. After an intended change of copy or layout, review the diff and run `npx vitest --run <files> -u` (last: right after it, a path is taken as its value and that file is skipped). Tests run on a fixed date (2026-11-23, only `Date` is faked) so screens that show the current year do not change with the calendar; a test that needs another date sets it with `vi.useFakeTimers({ toFake: ['Date'], now })`.
- Playwright specs sign in as the demo accounts from `seed.py` and select by the Spanish UI text. Open things from the menu with `goTo(page, name)` (`e2e/helpers.ts`), which opens the group first, and look for what must not be there with `includeHidden: true`. Do not run vitest and the dev server from the same folder at once: they wait for each other. Two dev servers need a cache each (`GOBERNAR360_VITE_CACHE`; the e2e run sets its own), or the browser gets two copies of React ("Invalid hook call").
- **Coverage and mutation testing** (both held at or above their targets: 95 % coverage of statements, branches, functions and lines **of every file**; 80 % of mutants killed). The commands only fail on the total, so read the per-file report. `mutmut run` alone skips every decorated function (all routes, commands, validators, properties): use `tests/run_mutmut.py`. `tests/contract.py` has the checks every resource gets in its dashboard's `test_contract.py` (audit trail, author and dates, references of another municipality). A test that should count for `create_app` builds its own app, because mutmut credits the session's `app` fixture to the first test only. Assert what a caller sees, exactly: the whole error envelope (`{"code", "message"}`), the email text, the order of a list, the log message an operator would read (`caplog`; `migrations/env.py` keeps the app's loggers on). Test boundaries (the last valid year, 300 vs 301 characters) and ties in orderings. On the frontend, cover the error alert, the empty state, the Escape/cancel path and the failed save of every form and list.
- What the two mutation tools do not see. **mutmut** runs only the tests that call a function in the statistics run, so a test of how the app is built must build its own (`tests/test_health.py`). **Stryker counts as survivors mutants of code that runs while a module loads** (regexes, label tables, the arrow functions of each `api.ts`) even when tests kill them: apply the mutant by hand before writing a test for one. What a change refreshes and which queries share a cache is tested in `dashboards/caching.test.tsx`.
- Mutation-testing exclusions are deliberate and few: `seed.py` and `seed_transparency.py` (demo data) are not mutated; helpers that only run while modules are imported (model column helpers, `core/db.py` mixins, schema type factories, CSV aliases) or only inside migrations carry `# pragma: no mutate block` with a comment naming the test that checks them instead (`tests/test_models_match_migrations.py`, `tests/platform/test_tenant_isolation.py`). Routes nested in a factory that runs on import (`members.build_router`, `settings_router.build_router`, the parameter catalogs) are not mutated by `run_mutmut.py`. Stryker skips presentational JSX props (`stryker-ignore-styling.mjs`); in modules a test file imports lazily (each dashboard's `api.ts`, `environment/numbers.ts`) it reports survivors that the tests do catch, so check one by hand before writing a test for it. Do not add pragmas to silence a mutant a test could kill; equivalent mutants (e.g. an explicit join condition SQLAlchemy would infer) are left as survivors.

### Adding a dashboard

1. Backend: create `dashboards/<key>/` exposing `module` with its `indicators` catalogue, register it in `register_dashboards()` in `main.py`, import its models in `migrations/env.py`, call `enable_tenant_rls()` per table in the migration, add the package to **both** contracts in `backend/.importlinter`, and add its name under `dashboards.<key>` in the backend locale file (status-light emails use it; `tests/platform/test_texts.py` checks it). Snapshots, targets and evolution then work without platform changes.
2. Frontend: create `src/dashboards/<key>/` with a default-exported routes component, add an entry with its icon, group and headline to `src/dashboards/registry.ts`, add its texts (and `overview.indicators.<key>.*`) to `es-AR.json`, and follow the `StatusStrip`, `HeadlineIndicators`, `IndicatorTargets` and `HelpTh` conventions above.
3. Add demo data to `seed.py` so the e2e suite has something to exercise.

### Domain rules worth knowing before touching the code

- **People registry**: one `people` table per municipality in `platform/people.py`, with no routes of its own. A dashboard keeps its own data in a link table (`economic_people`, `social_people`) and only lists people it incorporated; the rest of the registry is reachable only by exact document number or exact CUIL (`people.look_up`). Removing a person from the last dashboard that uses them deletes the registry row.
- **Economic actors have an optional start and end** (`started_on`, `ended_on`): an actor counts from its start, if it says when, up to the day before its end (`geography.is_active`; the day of its end it no longer is). The lists and the map take `status` (`active`, `ended`, `all`; none is all), and the summary, the reports and `economic.actors` (reconstructible for that reason) count only the active ones as of the day. An actor that says neither counts from always. Purchases and Jobs do not look at them yet.
- **Social reserved text**: an intervention's `description` is returned only to editors and above (`dashboards/social/access.py`, `reads_reserved_text`). Every response containing interventions must be built by `interventions_router.present`; the CSV export omits the column for viewers.
- **Cabinet:** one open meeting per municipality (partial unique index). Every write to a meeting goes through `meetings_router._open_meeting`, which locks it and refuses closed ones; minutes are a copy made on closing (`minutes.snapshot`). The postponed count is the number of `cabinet_carryovers` rows, never a counter. `overdue` is derived (`rules.effective_state`).
- **Directory:** `GET /api/members` gives any member, whatever their access, the id and name of the active members and nothing else (no email, phone or role): anyone may give anyone a commitment. Decided on 2026-11-25 (F7); `tests/platform/test_directory.py` checks it.
- **CUIL** (`platform/people.py`): 11 digits with a check digit, the document inside when the person has one, unique per municipality. It is personal data: only where the DNI already is.
- **Procedures** is an inventory, not case tracking; only procedures marked active count in summaries and reports, and a procedure's link accepts only `http(s)` URLs because the UI renders it as a link. Whether one is fully digital is worked out (`procedures/digital.py`), never stored; `cidi_level` only goes with an online channel.
- **The government plan** is part of Projects (`plan.py`, `plan_router.py`, `rules.advance`/`target_progress`/`average`): the progress of an objective, an axis or the plan is always worked out, never stored or typed, and what has no figure does not count. `ObjectiveMeasure` points at a catalogue indicator by its key; measuring an objective calls the `get_summary` of every dashboard it uses, and this one's has the plan's own progress (`headline.py`), so `plan._values` takes the projects' figures from `summary.of_projects`: never from `get_summary`, which would not end. Every route that changes what the plan is made of calls `publishing.refresh(ctx)`.
- **Complaints** is the case tracker. State changes go only through `POST /complaints/{id}/transitions`, checked against `lifecycle.TRANSITIONS`, and every change appends a `complaints_events` row (`cases.add_event`). The service clock is computed on read from those events (`clock.read_clock`, pure and unit-tested) with the municipality's calendar; never store derived clock values. A complaint references `people.id` directly (it keeps no per-dashboard person data), so a person with complaints is never released from the registry, and a complaint's detail returns only the resident's name, document and phone (`schemas.ResidentOut`), not the registry record. Period analysis is by date received, so the cases CSV reproduces the summary. Those a resident sent (`origin = web`, `intake.py`) have no author, may have no `zone_id`, keep an optional contact that is not in the people registry and that `purge.purge_contacts` deletes `Intake.contact_days` after it ends, and are followed with a code of which only the hash is kept. `ComplaintEvent.note` is internal and `message` is public: `intake.follow` returns only the created and transition events, with their `message`. Never add anything else to it. The demo seeds Noetinger's complaints without enabling the dashboard there (`seed_complaints.py`).

## Configuration

Settings come from `GOBERNAR360_*` environment variables or a `.env` in the working directory, normally `backend/.env` (`core/config.py`, example in `backend/.env.example`): `DATABASE_URL`, `ADMIN_DATABASE_URL`, `PUBLIC_DATABASE_URL` (the read-only role of the public page), `PUBLIC_RATE_LIMIT_PER_MINUTE`, `SESSION_TTL_HOURS`, `COOKIE_SECURE` (set to `true` behind HTTPS), `CORS_ORIGINS`, `APP_URL` (base of links in emails, of the SSO callback and of the addresses in `data.json`), `SMTP_HOST/PORT/USERNAME/PASSWORD/SECURITY`, `EMAIL_FROM`, token lifetimes and the recovery rate limit, `OIDC_ISSUER/CLIENT_ID/CLIENT_SECRET/SCOPES`, `CIDI_MODE`, `CIDI_FAKE_INBOX`, `IDECOR_MODE` (`live` or `fake`), `OCDS_PREFIX` (the beginning of every ocid), `SECRETS_KEY`, `COMPLAINTS_PER_ADDRESS` and `COMPLAINTS_PER_MUNICIPALITY` (from the public page, an hour and a day), `SURVEY_ANSWERS_PER_ADDRESS` and `SURVEY_ANSWERS_PER_MUNICIPALITY` (a day), `LOGIN_FAILURES_*`, `LOG_FORMAT` (`text` or `json`), `BACKUP_*` (key, directory, how many are kept, S3), and `ENVIRONMENT` (`production`, or secure cookies, makes the API refuse to start with the development passwords or with CiDi or IDECOR in `fake` mode).
