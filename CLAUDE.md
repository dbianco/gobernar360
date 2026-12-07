# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

gobernar360 is a multi-tenant workspace of management dashboards for Argentine local governments. A FastAPI + SQLAlchemy + PostgreSQL backend (`backend/`, managed with uv, Python 3.12) and a React 19 + Mantine + TanStack Query web app (`frontend/`, Vite, npm). Each dashboard (projects, environment, economic, social, procedures, complaints, cabinet, maps, budget, procurement) is an independent module, enabled per municipality by the platform operator and granted per user.

`README.md` documents demo accounts, roles, and per-dashboard domain rules. Each feature has a design and a plan under `docs/superpowers/specs/` and `docs/superpowers/plans/`; `tableros-de-gestion-portal-ril.md` is the functional reference (Spanish). `docs/tasks/NN-*.md` are briefs for larger pieces of work (a title ending in `- DONE` is built: 01 email and invitations, 02 indicator history and targets, 03 complaints, 04 cabinet commitments, 05 monthly report and public page, 07 geographic layer, 11 budget, 12 open-data catalogue, 30 transparencia activa, 20 digitalization of procedures, 21 official provincial geography, 29 purchases and OCDS; 19 notices to residents has only its phase A, the real CiDi connection waits for the Province; 08 municipality lifecycle has only suspend/resume; 06 bulk import has its pipeline and the budget's files, not the rest; deployment is not; 22 to 28 are proposals with a brief and no code: CiDi resident identity, signing and staff sign-in, road incidents, job board, health records (not recommended), IPPL self-assessment), each with a task description, how completion is judged, and notes; read the relevant one before starting such a task. `docs/tasks/todo.md` lists what is pending, the review fixes and the proposals; `docs/cidi/` and `docs/idecor/` hold everything known about those external services, so work on them needs no internet: **CiDi has no public technical specification**, never invent its endpoints (read `docs/cidi/README.md`).

## Commands

Everything needs the database container: `docker compose up -d db` (PostgreSQL/PostGIS on `localhost:5434`; `db/init/01-roles.sql` creates the `gobernar360_app` role and the `gobernar360_test` and `gobernar360_e2e` databases on first start). `docker compose up -d` also starts Mailpit (inbox http://localhost:8025, SMTP 1025) and a dev OpenID Connect provider (`dev/oidc-provider`, http://localhost:5556); `backend/.env.example` has the settings that point the API at both.

Backend, from `backend/`:

```bash
uv run alembic upgrade head                      # migrate the dev database
uv run gobernar360 seed-demo                     # demo data; --reset deletes ALL data first
uv run gobernar360 send-email [--watch]          # deliver the email outbox over SMTP
uv run gobernar360 send-notices [--watch]        # hand notices to residents over to CiDi
uv run gobernar360 cidi-fake-inbox               # what the fake CiDi was sent
uv run gobernar360 import-idecor <slug> --radius --layers health,schools [--from-dir docs/idecor/samples]
                                                 # official urban radius and facilities
uv run gobernar360 assign-zones                  # work out again the zones of every located record
uv run gobernar360 notify [--no-send]            # queue notification emails (run on a schedule)
uv run gobernar360 snapshot-indicators           # this month's indicators (run daily); --from 2026-01 rebuilds
uv run gobernar360 purge-map-layers              # delete map layers expired 30+ days ago (run daily)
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
uv run ruff format .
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
- Optional `alert_kinds` and `get_alerts(db, today) -> list[Alert]` feed email notifications (projects raises `milestone_overdue` in `dashboards/projects/alerts.py`).
- Optional `linkable` declares records other modules may point at, and `get_commitment_origins` tells where the commitments it recorded were taken (see Commitments).
- Optional `public_content` (`PublicContent`) offers more than lights and indicators for the public page, and `importable` declares files that load its records (see *Loading from spreadsheets*).
- Optional `parties` (`PartyRegistry`) declares records others may buy from, and `needs` says whether a record of another dashboard is needed here (see *Purchases dashboard*).
- An indicator's unit may be `money` (whole pesos) and its `higher_is_better` `None` when neither side is better.
- Optional `datasets` declares what a municipality may publish of it as open data (see *Open-data catalogue*).
- Optional `located` declares records with a place: they get maps, zones and breakdowns by zone from the platform (see *Located records*).
- `monthly=False` (maps) says the dashboard has no monthly status light: `registry.monthly_keys` leaves it out of the missing-light emails, the status routes, the monthly report, the public page and the cabinet's count of lights not looked at. Anything new that iterates dashboards for their light goes through it.

Inside a dashboard package the convention is: `access.py` (the `KEY` plus `Viewer`/`Editor`/`Admin` annotated dependencies), `models.py`, `schemas.py`, one `*_router.py` per resource, `summary.py`, `export.py` (CSV).

On the frontend, `src/dashboards/registry.ts` lists each dashboard with its key, icon, base path `/d/<key>` and a lazy-loaded `routes.tsx` (default export, renders the tabs and nested routes). `App.tsx` wraps each in `RequireDashboard`.

### Monthly reports and the public page

- `platform/reports.py` closes a month into `monthly_reports` with its content frozen as JSON; reopening supersedes the version and creates the next as a draft. `report_pdf.py` renders it deterministically.
- `platform/publication.py` copies what is published into `public_sites`, `public_dashboards`, `public_indicators` and `public_reports`; `public_router.py` serves `/api/public/...` from those only, through `core.db.public_session()` (role `gobernar360_public`, read-only, no tenant). Those tables have RLS policies that let anyone read and let the API role write only its own municipality's rows (`enable_public_copy_rls`). Never give the public routes the normal `get_db`/`Context`.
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

### Access

Sessions are an opaque token in the `g360_session` cookie (hashed in the `sessions` table), which also holds the active municipality. A municipality the operator suspended (`municipalities.suspended_at`) is refused by `get_context` on every request (`403 municipality_suspended`) and left out of `/auth/me` memberships (listed in `suspended_municipalities` instead); the session keeps its active municipality so resuming needs nothing else. Any new route that works inside a municipality must go through `get_context` to honour this. Levels are `VIEWER < EDITOR < ADMIN` per dashboard; a municipality admin is `ADMIN` on every enabled dashboard; the platform operator sees configuration only and never reaches dashboard routes. Routes declare the level by their context parameter type (`ctx: Editor`).

Unsafe methods under `/api` are rejected without the header `X-Requested-With: gobernar360` (CSRF protection). The frontend `api()` client and the pytest `client` fixture both send it.

### Linkable subjects

One module points at another's months or records only through `platform/subjects.py`. A subject is `(dashboard_key, kind, ref)`: kind `month` exists for every dashboard (`ref` is `2026-10`); other kinds are declared in `DashboardModule.linkable` (`LinkableRecord(kind, search, describe, min_level)`; projects: `dashboards/projects/subjects.py`). A table that links uses `SubjectMixin` plus `subject_check()`.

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
- **Notifications** (`platform/notifications.py`): recipients are the municipality's `notification_emails` list, or, when empty, the members with ADMIN level on the alert's dashboard; an address whose account is in `notification_opt_outs` for the kind is skipped. `notifications_sent` (a tenant table, unique per address, kind and event key) is claimed with `INSERT ... ON CONFLICT DO NOTHING` in the same transaction as the email, which is what makes each event go out once. A new kind needs `email.templates.<kind>` and `email.items.<kind>` in the backend locale, and `account.notifications.kinds.<kind>` and `settings.templates.keys.<kind>` in the frontend one.
- **Single sign-on** (`platform/sso.py`, `sso_router.py`): the provider comes from `GOBERNAR360_OIDC_*`; a municipality allows it with `municipality_settings.sso_enabled` (off by default). Sessions record `auth_method`; an `sso` session only reaches municipalities that allow it (`access.reachable`, checked in `get_context` on every request) and never passes `require_operator`. Only existing, active accounts with a provider-verified email are signed in; nothing is created. The HTTP client is the `get_http_client` dependency so tests can put `tests/fake_oidc.py` behind it.

### Notices to residents (`platform/resident_notices.py`)

- A dashboard tells a resident with `resident_notices.queue(ctx, person, kind, event_key, subject, message, **params)` in the transaction of the change, and declares its kinds in `DashboardModule.notice_kinds`; each kind needs `email.templates.notice.<kind>` in the backend locale and `settings.templates.keys.notice.<kind>` in the frontend one. The first use is Complaints (`lifecycle.NOTICE_KINDS`).
- **Only `message` and `params` reach the resident.** Never pass an internal note, a timeline text or anybody else's data; tests look for them in everything sent. The text is frozen in the row.
- Once per event: `_lock_event` plus the unique `(event_key, person_id, channel)`.
- **Never say that anybody was notified** (`notificado`, `fehaciente`...): the only wording is "Entregado a CiDi", `handed_over` in the code. `tests/platform/test_notice_settings.py` searches both locale files.
- `platform/cidi` is a port (`ports.py`) with a fake. There is no real adapter: phase B of task 19 sets `cidi.live_adapter`, built per municipality from `connection.load`, which only `notice_delivery` may call (a test checks it). Do not invent CiDi's interface.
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
- **Layers** (`layers.py`, tenant tables `map_layers`, `map_layer_features`) are fetched the first time a member turns one on (`POST .../layers/{key}/load`, the job runs after the request commits and never holds a connection while IDECOR answers), over the urban radius box or the zones' box, and expire after 30 days (`TTL`); an expired or failed one keeps its old copy (`stale`). `municipality_settings.map_cache_limit_mb` (null: no limit; 0: nothing stored) evicts the least recently used; a layer larger than the limit is refused (`map_layer_too_large`). It is saved by `PUT .../settings/map-layers`, apart from the rest of Configuración, and the *Capas* tab (`LayersCacheForm`) shows it to the municipality's own administrators. `gobernar360 purge-map-layers` deletes layers expired for more than 30 days.
- `GOBERNAR360_IDECOR_MODE=fake` reads the saved samples instead of IDECOR (the e2e suite uses it); production refuses it.
- **Views** (`map_views`, `views_router.py`): owned by `ctx.user`, private unless `shared`; one the caller may not see is 404 (`_seen`), and without the Maps grant the dashboard route refuses first. Zone ids go through `tenant_crud.resolve`, layer and background keys are checked against the catalogue and the usable backgrounds; on open, what no longer exists is skipped and counted. The link is `/d/maps/v/<id>`, looked up in the receiver's active municipality.

### Loading from spreadsheets (`platform/imports`)

- The pipeline of task 06: `reader` (CSV and XLSX to cells), `values` (amounts and months), `service` (stages), `writer` (apply and undo), `router` (`/api/imports/...`). A dashboard declares `ImportableEntity` (`contract.py`) in `DashboardModule.importable`; its `check` returns an `ImportPlan` and writes nothing. `tests/imports/test_pipeline.py` has the smallest one.
- `check` must use the API's own schemas (`validation.validate`) and reject a row with a `Problem` (text under `imports.problems.*` in the backend locale), never raise for one. It runs again when the file is applied; if the result changed since it was shown, nothing is written.
- Write only through the `Writer` it is given: it leaves the audit entries and what undoing needs. Records it creates are not in the session; give them `new_id()` so others in the file can point at them, and create those pointed at in an earlier call.
- Frontend: `<ImportsPage dashboardKey refresh>` is the whole screen; it knows no dashboard.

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

### Migrations

Alembic revisions are numbered sequentially (`0009_procedures.py`). After autogenerating: import the new models module in `migrations/env.py` if it is a new package, and call `enable_tenant_rls("<table>")` for every new tenant table (it enables and forces RLS, creates the policy and grants the API role). Platform tables without `municipality_id` need `grant_app_access()` instead. A table missing these is invisible to the API or, worse, not isolated.

### Frontend conventions

- All user-facing text lives in `src/locales/es-AR.json` (Spanish, the only locale); components use keys through `useTranslation`. Code, identifiers and comments are English.
- Server state goes through TanStack Query with the thin `api()` wrapper in `src/api/client.ts`; each dashboard has its own `api.ts` and `types.ts`. Mutations use `platform/useAction.ts`, which invalidates the given query keys and exposes a displayable error.
- The dev server proxies `/api` so the session cookie stays same-origin; do not call the API on another origin.
- Every named table column in a dashboard uses `<HelpTh help={t('<dashboard>.help...')}>`. `dashboards/tableHeaders.test.ts` fails on a plain `<Table.Th>` and `dashboards/helpKeys.test.ts` fails when a help key has no text.
- **Dates** are written and shown as DD/MM/YYYY: inputs use `<DateField>` (`platform/DateField.tsx`, ISO value in and out) and text `formatDate`. Never `type="date"`, which follows the browser's language; `platform/dateFields.test.ts` fails on it. Tests type dates as people do (`fill('15/01/2030')`).
- **Lists of people** use `<PersonSelect>` / `<PeopleSelect>` (`platform/PersonSelect.tsx`), which are searched by typing; `platform/personLists.test.ts` fails on a plain one. Tests choose with `choosePerson` (`src/test/person.ts`, `e2e/helpers.ts`). `useMembers` (`platform/directory.ts`) lists the municipality's members for any of them.
- **Lists:** every table has a `SearchInput` and a `Pager` with 10/20/50 per page. Lists the API paginates use `usePaging(key)` plus `fitPage(paging, query)` and send `q`, `limit`, `offset` (backend: `PagingParams`, `SearchText`, `listing.every_word`); lists the API returns whole use `useLocalTable(key, items, text)` (`platform/paging.ts`), which searches in the browser ignoring accents. `EditableList` catalogs get both once they exceed 10 items.
- **Confirmations** use `useConfirm()` (`platform/confirmContext.ts`, modal rendered by `ConfirmProvider` in `main.tsx` and the test `renderApp`), never `window.confirm`; tests answer it with `answerConfirm(user, accept, title)` from `src/test/confirm.ts`.
- Municipality administration is one screen, *Configuración* (`/admin/settings`, `platform/AdminRoutes.tsx` and `platform/settings/`), the only sidebar link of the administrators besides reports, the public page and the open data (which members with that permission see too). The old addresses `/admin/users` and `/admin/zones` redirect to its tabs. There is a *Ayuda* link for everybody (`/help`, `platform/HelpPage.tsx`, texts under `guide.*` in the locale): **when a feature changes how something is used, update its section there.** The operator reaches the same *Configuración* screen for any municipality at `/platform/municipalities/:id/settings` (`MunicipalitySettingsPage`); `settings/scope.ts` tells the screen which API base and query keys to use. What can be configured is ordered in tabs by kind (`ALL_TABS` in `SettingsPage.tsx`: `emails` at the screen's address, then `access`, `users` (`UsersAdminPage`), `maps`, which holds the kind of map and the zones page, and `layers` (`LayersCacheForm`: the space the stored map layers take, deleting them, and the limit); the municipality's own administrators get `users`, the zones and, when the Maps dashboard is enabled for them, `layers`; the operator, who sees the same screen for any municipality, gets none of those: the municipality page has the users and zones for them); a new setting goes in the tab of its kind, and one that fits none in a `general` tab, to be added before the rest. Tabs are mounted when first opened and then only hidden, so they keep what is half typed. Email texts are edited with `settings/RichTextEditor.tsx`, a Tiptap editor with a Mantine toolbar (links may point at placeholders such as `{{link}}`).
- A dashboard's summary page starts with `<StatusStrip dashboardKey year />` (the monthly status light with the month's indicators under it) followed by `<HeadlineIndicators dashboardKey />` (cards with evolution and targets); its parameters page includes `<IndicatorTargets dashboardKey />`. All three live in `platform` and need only the key.
- Indicator names are `overview.indicators.<key>` in `es-AR.json`.

### Tests

- Backend tests hit the real `gobernar360_test` database: `conftest.py` sets the database env vars before importing the app, migrates once per session and empties every table after each test (with `DELETE`, faster than `TRUNCATE` for a few rows). It also swaps in a cheap argon2 hasher and builds the app once per session (`app` fixture; `client` clears `dependency_overrides` after each test). With `GOBERNAR360_TEST_DATABASES=N` each test process takes its own `gobernar360_test_{k}` (advisory lock), re-chosen after a fork; mutmut needs it, ordinary runs do not. Data is built with `tests/factories.py` and `tests/<dashboard>/factories.py`, which write through the owner connection; assertions go through the HTTP `client`. New tenant resources get a cross-municipality isolation test.
- Emails are asserted from the outbox table (`emails_to`, `link_token`, `accept_invitation` in `tests/factories.py`; `body` is the plain text, `body_html` the HTML); `make_user(password=None)` is an invited account; `configure(municipality, notification_emails, sso)` sets Configuración. `tests/fake_smtp.py` is a real SMTP server for transport tests; settings are changed per test with `monkeypatch.setattr(get_settings(), ...)`.
- Frontend component tests render with `renderApp` (`src/test/render.tsx`) or the dashboard's `testRender.tsx`, and mock HTTP with `mockApi` / `mockApiError` (`src/test/server.ts`, msw). Unhandled requests are errors; default handlers answer every dashboard's `GET .../status` `GET /subjects/.../commitments` and `GET /members` with `[]`, `GET /notifications` with empty lists (so summary and record pages render their `StatusStrip` and commitments), `GET /auth/sso` and `GET /overview`. Use the `t()` helper exported by `src/test/render.tsx` instead of hard-coding Spanish copy.
- Every component test ends with a snapshot of the screen it leaves (`src/test/setup.ts`): once no request is in flight and no spinner shows, `screenText()` (`src/test/screen.ts`: the text, accessible names and placeholders, one per line; select options and the status strip left out) is compared with `__snapshots__/<file>.snap`. After an intended change of copy or layout, review the diff and run `npx vitest --run -u`. Tests run on a fixed date (2026-11-23, only `Date` is faked) so screens that show the current year do not change with the calendar; a test that needs another date sets it with `vi.useFakeTimers({ toFake: ['Date'], now })`.
- Playwright specs sign in as the demo accounts from `seed.py` and select by the Spanish UI text.
- **Coverage and mutation testing** (both held at or above their targets: 95 % coverage of statements, branches, functions and lines **of every file**; 80 % of mutants killed). `mutmut run` alone skips every decorated function (all routes, commands, validators, properties): use `tests/run_mutmut.py`. `tests/contract.py` has the checks every resource gets in its dashboard's `test_contract.py` (audit trail, author and dates, references of another municipality). A test that should count for `create_app` builds its own app, because mutmut credits the session's `app` fixture to the first test only. Assert what a caller sees, exactly: the whole error envelope (`{"code", "message"}`), the email text, the order of a list, the log message an operator would read (`caplog`; `migrations/env.py` keeps the app's loggers on). Test boundaries (the last valid year, 300 vs 301 characters) and ties in orderings. On the frontend, cover the error alert, the empty state, the Escape/cancel path and the failed save of every form and list.
- What the two mutation tools do not see. **mutmut skips decorated functions**, so it never mutates route handlers (`@router...`); to measure them, rewrite `@router.get(...)` over `f` as `router.get(...)(f)` after it in a throwaway copy. It also runs only the tests that call a function in the statistics run, so a test of how the app is built must build its own (`tests/test_health.py`). **Stryker counts as survivors mutants of code that runs while a module loads** (regexes, label tables, the arrow functions of each `api.ts`) even when tests kill them: apply the mutant by hand before writing a test for one. What a change refreshes and which queries share a cache is tested in `dashboards/caching.test.tsx`.
- Mutation-testing exclusions are deliberate and few: `seed.py` (demo data) is not mutated; helpers that only run while modules are imported (model column helpers, `core/db.py` mixins, schema type factories, CSV aliases) or only inside migrations carry `# pragma: no mutate block` with a comment naming the test that checks them instead (`tests/test_models_match_migrations.py`, `tests/platform/test_tenant_isolation.py`). Routes nested in a factory that runs on import (`members.build_router`, `settings_router.build_router`, the parameter catalogs) are not mutated by `run_mutmut.py`. Stryker skips presentational JSX props (`stryker-ignore-styling.mjs`); in modules a test file imports lazily (each dashboard's `api.ts`, `environment/numbers.ts`) it reports survivors that the tests do catch, so check one by hand before writing a test for it. Do not add pragmas to silence a mutant a test could kill; equivalent mutants (e.g. an explicit join condition SQLAlchemy would infer) are left as survivors.

### Adding a dashboard

1. Backend: create `dashboards/<key>/` exposing `module` with its `indicators` catalogue, register it in `register_dashboards()` in `main.py`, import its models in `migrations/env.py`, call `enable_tenant_rls()` per table in the migration, add the package to **both** contracts in `backend/.importlinter`, and add its name under `dashboards.<key>` in the backend locale file (status-light emails use it; `tests/platform/test_texts.py` checks it). Snapshots, targets and evolution then work without platform changes.
2. Frontend: create `src/dashboards/<key>/` with a default-exported routes component, add an entry with its icon to `src/dashboards/registry.ts`, add its texts (and `overview.indicators.<key>.*`) to `es-AR.json`, and follow the `StatusStrip`, `HeadlineIndicators`, `IndicatorTargets` and `HelpTh` conventions above.
3. Add demo data to `seed.py` so the e2e suite has something to exercise.

### Domain rules worth knowing before touching the code

- **People registry**: one `people` table per municipality in `platform/people.py`, with no routes of its own. A dashboard keeps its own data in a link table (`economic_people`, `social_people`) and only lists people it incorporated; the rest of the registry is reachable only by exact document number or exact CUIL (`people.look_up`). Removing a person from the last dashboard that uses them deletes the registry row.
- **Social reserved text**: an intervention's `description` is returned only to editors and above (`dashboards/social/access.py`, `reads_reserved_text`). Every response containing interventions must be built by `interventions_router.present`; the CSV export omits the column for viewers.
- **Cabinet:** one open meeting per municipality (partial unique index). Every write to a meeting goes through `meetings_router._open_meeting`, which locks it and refuses closed ones; minutes are a copy made on closing (`minutes.snapshot`). The postponed count is the number of `cabinet_carryovers` rows, never a counter. `overdue` is derived (`rules.effective_state`).
- **Directory:** `GET /api/members` gives any member, whatever their access, the id and name of the active members and nothing else (no email, phone or role): anyone may give anyone a commitment. Decided on 2026-11-25 (F7); `tests/platform/test_directory.py` checks it.
- **CUIL** (`platform/people.py`): 11 digits with a check digit, the document inside when the person has one, unique per municipality. It is personal data: only where the DNI already is.
- **Procedures** is an inventory, not case tracking; only procedures marked active count in summaries and reports, and a procedure's link accepts only `http(s)` URLs because the UI renders it as a link. Whether one is fully digital is worked out (`procedures/digital.py`), never stored; `cidi_level` only goes with an online channel.
- **Complaints** is the case tracker. State changes go only through `POST /complaints/{id}/transitions`, checked against `lifecycle.TRANSITIONS`, and every change appends a `complaints_events` row (`cases.add_event`). The service clock is computed on read from those events (`clock.read_clock`, pure and unit-tested) with the municipality's calendar; never store derived clock values. A complaint references `people.id` directly (it keeps no per-dashboard person data), so a person with complaints is never released from the registry, and a complaint's detail returns only the resident's name, document and phone (`schemas.ResidentOut`), not the registry record. Period analysis is by date received, so the cases CSV reproduces the summary. The demo seeds Noetinger's complaints without enabling the dashboard there (`seed_complaints.py`).

## Configuration

Settings come from `GOBERNAR360_*` environment variables or a `.env` in the working directory, normally `backend/.env` (`core/config.py`, example in `backend/.env.example`): `DATABASE_URL`, `ADMIN_DATABASE_URL`, `PUBLIC_DATABASE_URL` (the read-only role of the public page), `PUBLIC_RATE_LIMIT_PER_MINUTE`, `SESSION_TTL_HOURS`, `COOKIE_SECURE` (set to `true` behind HTTPS), `CORS_ORIGINS`, `APP_URL` (base of links in emails, of the SSO callback and of the addresses in `data.json` and of the addresses in `data.json`), `SMTP_HOST/PORT/USERNAME/PASSWORD/SECURITY`, `EMAIL_FROM`, token lifetimes and the recovery rate limit, `OIDC_ISSUER/CLIENT_ID/CLIENT_SECRET/SCOPES`, `CIDI_MODE`, `CIDI_FAKE_INBOX`, `OCDS_PREFIX` (the beginning of every ocid), `SECRETS_KEY`, and `ENVIRONMENT` (`production`, or secure cookies, makes the API refuse the development passwords).
