# Communication dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A new dashboard, *Comunicación*, that tracks the posts of the municipality's and the mayor's social accounts (loaded by hand or from a spreadsheet) and shows which achievements of the administration have not been told yet.

**Architecture:** A regular dashboard module (`dashboards/communication`) with four tenant tables. Achievements are not stored until somebody acts on them: candidates are computed on read from an optional new `DashboardModule.achievements` hook (Projects: finished projects) plus one rule of the platform (an indicator that reaches its yearly target), and a row is written when a candidate is linked to a post or dismissed. "Told" and "untold" are derived, never stored.

**Tech Stack:** FastAPI, SQLAlchemy, PostgreSQL RLS, Alembic; React 19, Mantine, TanStack Query, msw/vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-18-communication-design.md`. Mockups: `docs/design/comunicacion-2026-12/index.html` (proposals A and B).

## Global Constraints

- Source code, comments, tests and log messages in English; user-facing text only in `frontend/src/locales/es-AR.json` (frontend) and `backend/src/gobernar360/locales/es-AR.json` (backend). Spanish only for demo data and documents.
- Dashboard key `communication`; Spanish name `Comunicación`; menu group: the one of *Transparencia* in `frontend/src/platform/navigation.ts`.
- Tenant tables use `TenantMixin` + `AuditMixin`, `enable_tenant_rls("<table>")` in the migration; writes go through `tenant_crud` (`create_entity`/`update_entity`/`delete_entity`); every id from a request body goes through `tenant_crud.resolve()`. Flush, never commit, in request code.
- A new migration also changes `SCHEMA_REVISION` in `core/db.py` (to `"0049"`). Next revision is `0049` (after `0048_ai_assistant.py`).
- Module boundaries: the new package goes in **both** contracts of `backend/.importlinter`; dashboards never import each other (Projects' hook lives in `dashboards/projects`, communication reaches it only through the registry).
- Levels: VIEWER reads; EDITOR writes posts, links, dismissals and manual achievements; ADMIN writes accounts and targets (`Viewer`/`Editor`/`Admin` in `access.py`).
- **No personal data.** Only per-post aggregate figures are stored: never comments, usernames or who reacted. `summary` (≤ 200 characters) is rejected when it names somebody of the people registry or the staff list, using the same check as the other free texts (`platform/names.py`, see `platform/transparency` for the call). `url` accepts only `http`/`https`.
- Indicators are **not** `aggregate` (nothing of this dashboard is published); no table of it is read by publication, reports, open data or the public page.
- All listed screens follow the frontend conventions: `HelpTh` on every named column, `SearchInput` + `Pager` (10/20/50) on tables, `DateField` (DD/MM/YYYY), `useConfirm`, states with shape and text (never only colour), `StatusStrip` + `HeadlineIndicators` on the summary, `IndicatorTargets` on the parameters page.
- Finished means, in `backend/`: `pytest --cov`, `ruff check .`, `ruff format --check .`, `lint-imports`; in `frontend/`: `npm test -- --run`, `test:coverage` (95 % per file), `lint`, `build`, `e2e`.
- Commits end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Never run `npx prettier`. Do not run two pytest runs at once against `gobernar360_test`.

## Review Focus

1. A viewer of Communication but not of Projects sees only the **title and date** of a finished project, never anything else of it (Task 4, `test_a_candidate_carries_only_a_title_and_a_date`).
2. Two people linking the same untold candidate at once create **one** achievement row, not two (Task 5, `test_two_links_to_the_same_candidate_make_one_row`).
3. A post URL written twice with a trailing slash, other case in the host or a query string is the same post, so a spreadsheet cannot duplicate it (Task 2 `test_the_url_is_the_identity_of_a_post`, Task 6 `test_a_file_updates_the_figures_of_a_known_url`).
4. A municipality that has not enabled Projects gets no project candidates and no error (Task 4).
5. Another municipality's posts, accounts and achievements never appear, by any id in a body (every task; `tests/contract.py` checks).
6. Nothing of this dashboard appears in any public answer, the monthly report, open data or the AI context beyond the indicators (Task 10 `test_communication_never_public`, and the existing context test with a post whose `summary` has a marker text).

---

### Task 1: Tables and migration

**Files:**
- Create: `backend/src/gobernar360/dashboards/communication/__init__.py` (empty docstring only for now), `.../models.py`
- Create: `backend/migrations/versions/0049_communication.py`
- Modify: `backend/migrations/env.py` (import the models module), `backend/src/gobernar360/core/db.py` (`SCHEMA_REVISION = "0049"`), `backend/.importlinter` (both contracts)
- Test: `backend/tests/communication/__init__.py`, `factories.py`, `test_models.py`

**Interfaces:**
- Produces, in `models.py`:
  - `NETWORKS = ("instagram","facebook","x","tiktok","youtube","other")`, `ACCOUNT_KINDS = ("municipality","mayor")`, `FORMATS = ("text","photo","video","reel","story","other")`, `SOURCE_KINDS = ("project_finished","target_met","manual")`, `ACHIEVEMENT_STATES = ("open","dismissed")`.
  - `Account(TenantMixin, AuditMixin, Base)`: `id, network, kind, label (String 100), active (bool, default true)`; table `communication_accounts`; check constraints on `network`, `kind`.
  - `Post`: `id, account_id (FK accounts, ondelete RESTRICT), published_on (Date), url (String 500), format, summary (String 200, default ""), reach, impressions, likes, comments, shares, saves, link_clicks (Integer, nullable, CHECK >= 0), metrics_as_of (Date nullable)`; table `communication_posts`; unique `(municipality_id, url)`; check: `(reach IS NULL AND ...)` not needed; check `metrics_as_of` is NULL only when every figure is NULL.
  - `Achievement`: `id, source_kind, ref (String 200), title (String 300), occurred_on (Date), dashboard_key (String 50, nullable), state, dismissed_reason (String 300 nullable)`; table `communication_achievements`; unique `(municipality_id, source_kind, ref)`; check `state='dismissed'` or `dismissed_reason IS NULL`.
  - `PostAchievement(TenantMixin, Base)`: `post_id` (FK, CASCADE), `achievement_id` (FK, CASCADE), both primary key; table `communication_post_achievements`.
- Produces, in `tests/communication/factories.py`: `make_account(municipality, *, network="instagram", kind="municipality", label="Municipalidad", active=True)`, `make_post(municipality, account, *, published_on, url=None, **figures)`, `make_achievement(municipality, *, source_kind="manual", ref=None, title="Logro", occurred_on, state="open")`, each written through the owner connection like the other factories.

- [ ] **Step 1: Write the failing tests** in `test_models.py`: `test_the_four_tables_are_tenant_isolated` (rows of municipality A are invisible through an API-role session set to B, for each table), `test_a_url_is_unique_per_municipality_but_not_across_them`, `test_figures_cannot_be_negative`, `test_a_post_with_figures_needs_the_date_they_were_copied`, `test_an_achievement_is_unique_by_source_and_ref`, `test_linking_cascades_when_a_post_is_deleted`. Also extend nothing else: `tests/test_models_match_migrations.py` and `tests/platform/test_tenant_isolation.py` already compare models with migrations and must pass.
- [ ] **Step 2: Run** `uv run pytest tests/communication/test_models.py -v` from `backend/`. Expected: FAIL (import error).
- [ ] **Step 3: Implement** the models and migration `0049_communication` (revision `0049`, down `0048`), calling `enable_tenant_rls` for the four tables; hand-edit the autogenerated file to match the 0048 style. Add `SCHEMA_REVISION`, `env.py` import and the importlinter entries.
- [ ] **Step 4: Run** `uv run pytest tests/communication tests/test_models_match_migrations.py tests/platform/test_tenant_isolation.py tests/test_health.py tests/test_architecture.py -q`. Expected: PASS. `uv run alembic upgrade head` on the dev database also succeeds.
- [ ] **Step 5: Commit** `feat: tables of the communication dashboard`.

### Task 2: Accounts and posts API, module registered

**Files:**
- Create in `dashboards/communication/`: `access.py` (`KEY = "communication"`, `Viewer`, `Editor`, `Admin`), `schemas.py`, `accounts_router.py`, `posts_router.py`, `export.py` (posts CSV, same shape as `dashboards/jobs/export.py`), `summary.py` (minimal: `INDICATORS = ()` and `get_summary` returning `[]`, filled in Task 3)
- Modify: `dashboards/communication/__init__.py` (the `module = DashboardModule(...)`, name `"Comunicación"`), `main.py` (`register_dashboards()`), backend `locales/es-AR.json` (`dashboards.communication`)
- Test: `tests/communication/test_accounts.py`, `test_posts.py`, `test_contract.py`

**Interfaces:**
- Consumes: Task 1 models and factories.
- Produces routes under `/api/dashboards/communication`:
  - `GET/POST /accounts`, `PUT/DELETE /accounts/{id}`; `AccountIn(network, kind, label, active)`, `AccountOut` adds `id`, `uses` (via `usage.listed`, an account with posts cannot be deleted: 409 `in_use`). Reading: Viewer; writing: Admin.
  - `GET /posts` paginated (`Page[PostOut]`, `PagingParams`, `SearchText`; filters `account_id`, `format`, `from`, `to`, `year`), `GET /posts/{id}`, `POST /posts`, `PUT /posts/{id}`, `DELETE /posts/{id}`. Reading: Viewer; writing: Editor. `PostIn`: `account_id, published_on, url, format, summary, reach, impressions, likes, comments, shares, saves, link_clicks, metrics_as_of`. `PostOut` adds `id`, `account_label`, `interactions` (likes + comments + shares + saves, null when all four are null) and `achievement_ids: list[uuid]` (empty until Task 5).
  - `GET /export/posts.csv`.
  - `normalise_url(raw: str) -> str` in `posts_router.py` (strip, lower-case scheme and host, drop fragment, query and trailing slash; ValueError for anything not `http`/`https`).
- Errors: add `communication_url_taken` (409), reuse `validation` for the rest; map in `frontend/src/platform/errorMessage.ts` later (Task 7).

- [ ] **Step 1: Write failing tests**: `test_the_url_is_the_identity_of_a_post` (`https://Instagram.com/p/abc/` and `https://instagram.com/p/abc?utm=x` are the same: second POST → 409 `communication_url_taken`), `test_only_http_urls_are_accepted`, `test_a_summary_naming_a_person_of_the_registry_is_refused`, `test_figures_need_the_date_they_were_copied`, `test_a_viewer_reads_and_cannot_write`, `test_an_editor_cannot_touch_accounts`, `test_an_account_with_posts_cannot_be_deleted`, `test_the_list_searches_by_summary_ignoring_accents_and_pages`, `test_the_csv_has_one_row_per_post`, `test_a_post_cannot_use_an_account_of_another_municipality`. `test_contract.py` uses the shared checks of `tests/contract.py` (audit trail, author and dates, references of another municipality) for accounts and posts.
- [ ] **Step 2: Run** `uv run pytest tests/communication -q`. Expected: FAIL.
- [ ] **Step 3: Implement** routers with `tenant_crud`, the module wiring and the locale entry. The posts list joins the account label. Audit entries keep no `summary` text beyond what other free texts keep (read how `jobs` audits its offer).
- [ ] **Step 4: Run** `uv run pytest tests/communication tests/platform/test_texts.py tests/test_architecture.py tests/platform/test_lifecycle.py tests/platform/test_isolation_audit.py -q`. Expected: PASS (lifecycle and isolation audits cover the new `GET`s without more code).
- [ ] **Step 5: Commit** `feat: accounts and posts of the communication dashboard`.

### Task 3: Summary and the first three indicators

**Files:**
- Modify: `dashboards/communication/summary.py`, `schemas.py` (`SummaryOut`, `WeekRow`, `AccountPulse`)
- Modify: `frontend/src/locales/es-AR.json` (`overview.indicators.communication.*`, needed by the names test)
- Test: `tests/communication/test_summary.py`

**Interfaces:**
- Consumes: Task 1/2.
- Produces: `INDICATORS: tuple[IndicatorDefinition, ...]` with `communication.posts_month` (count, `reconstructible=True`), `communication.interactions_month` (count, not reconstructible), `communication.engagement_rate` (`unit="ratio"`, not reconstructible); all `higher_is_better=True`, `aggregate=False`, Spanish `name`. `get_summary(ctx: RequestContext, on: date) -> list[SummaryIndicator]` uses the month of `on`, counting only posts published up to `on`. Engagement rate = interactions / reach over the month's posts that have **both** `reach > 0` and an interaction figure; `None` when there are none.
- Route `GET /summary?year=` → `SummaryOut{year, weekly: list[WeekRow(week_start: date, account_id, posts: int)], accounts: list[AccountPulse(account_id, label, kind, network, last_post_on: date|None, days_since: int|None)]}`, using the `Today` dependency; weeks start on Monday.

- [ ] **Step 1: Write failing tests**: `test_posts_of_the_month_count_up_to_the_day` (a post dated after `on` is left out), `test_interactions_sum_four_figures_and_ignore_missing_ones`, `test_the_rate_uses_only_posts_with_reach_and_interactions`, `test_the_rate_is_none_without_data`, `test_every_indicator_key_is_in_the_catalogue_with_its_unit`, `test_weeks_start_on_monday_and_split_by_account`, `test_days_since_the_last_post_uses_the_pinned_today` (pin with `client.app.dependency_overrides[get_today]`).
- [ ] **Step 2: Run** `uv run pytest tests/communication/test_summary.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `summary.py` following `dashboards/jobs/summary.py` (counts per month with SQL grouping).
- [ ] **Step 4: Run** `uv run pytest tests/communication tests/platform/test_overview.py tests/platform/ai -q` and `cd ../frontend && npm test -- --run src/platform/overview` (the name-matching test). Expected: PASS.
- [ ] **Step 5: Commit** `feat: summary and indicators of communication`.

### Task 4: The achievements hook, the target rule and Projects' rule

**Files:**
- Modify: `dashboards/registry.py` (`AchievementCandidate`, `DashboardModule.achievements`)
- Create: `platform/achievements.py`, `dashboards/projects/achievements.py`
- Modify: `dashboards/projects/__init__.py` (set `achievements=`)
- Test: `tests/platform/test_achievements.py`, `tests/projects/test_achievements.py`

**Interfaces:**
- Produces in `registry.py`: `@dataclass(frozen=True) class AchievementCandidate: source_kind: str; ref: str; title: str; occurred_on: date; dashboard_key: str`; and the optional field `achievements: Callable[[RequestContext, date, date], list[AchievementCandidate]] | None = None` on `DashboardModule` (documented next to `get_digest`).
- Produces `platform/achievements.py`: `candidates(ctx: RequestContext, first: date, last: date) -> list[AchievementCandidate]`: the union of every **enabled** dashboard's hook (enabled for the municipality, not filtered by the member's grants: decision 1 of the spec) and `target_met(ctx, first, last)`.
- `target_met`: for each enabled dashboard's indicators that have a target for a year of the window, using `indicators.history` and `indicators.targets`: find the first closed month of that year whose snapshot value meets the target (`>=` when `higher_is_better`, `<=` when not; skip `higher_is_better is None`); if that month's last day is in `[first, last]`, emit `AchievementCandidate("target_met", f"{key}:{year}", title, last_day, dashboard_key)`. The title is built from the indicator's catalogue `name`, the value and the target: `"{name}: {value} frente a una meta de {target}"` in Spanish with the number formatting the AI context uses (`platform/ai/context.py` `_number`).
- `dashboards/projects/achievements.py::projects_finished(ctx, first, last)`: projects whose `completed_on` is in the window, `AchievementCandidate("project_finished", str(project.id), project.name, completed_on, "projects")`.

- [ ] **Step 1: Write failing tests**: `test_a_candidate_carries_only_a_title_and_a_date` (the dataclass has exactly its five fields; the Projects candidate title equals the project name and nothing of its description or owner appears), `test_a_finished_project_in_the_window_is_a_candidate_and_one_outside_is_not`, `test_a_target_met_in_a_closed_month_is_a_candidate_once_per_indicator_and_year` (the month before it was met has none; a later month does not repeat it), `test_a_lower_is_better_indicator_meets_its_target_from_above`, `test_an_indicator_without_a_target_or_direction_gives_nothing`, `test_a_dashboard_not_enabled_gives_nothing_and_no_error` (Projects disabled), `test_candidates_are_sorted_by_date_then_ref`.
- [ ] **Step 2: Run** the two test files. Expected: FAIL.
- [ ] **Step 3: Implement** the three pieces; read `platform/overview_router.overview_data` for how enabled dashboards are listed and `platform/snapshots.py` for the snapshot values.
- [ ] **Step 4: Run** `uv run pytest tests/platform/test_achievements.py tests/projects tests/test_architecture.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: candidates of achievements from the dashboards`.

### Task 5: Achievements API, links and the fourth indicator

**Files:**
- Create: `dashboards/communication/achievements.py` (logic), `achievements_router.py`
- Modify: `schemas.py`, `posts_router.py` (fill `achievement_ids`), `summary.py` (indicator `communication.achievements_told`), `__init__.py` (router), `frontend/src/locales/es-AR.json` (indicator name)
- Test: `tests/communication/test_achievements.py`

**Interfaces:**
- Consumes: Task 4 `platform.achievements.candidates`.
- Produces in `achievements.py`:
  - `stored(ctx) -> list[Achievement]`, `listing(ctx, first: date, last: date) -> list[AchievementOut]` merging stored rows in the window with candidates not stored yet (matching by `(source_kind, ref)`). `AchievementOut{id: UUID|None, source_kind, ref, title, occurred_on, dashboard_key|None, state: Literal["told","untold","dismissed"], dismissed_reason|None, posts: list[PostRef(id, url, account_label, published_on)]}`. State: dismissed if stored as dismissed; told if it has ≥ 1 link; else untold.
  - `materialise(ctx, source_kind, ref) -> Achievement`: takes the municipality's turn for this key (`pg_advisory_xact_lock` on the hash of municipality + kind + ref) and inserts or returns the row; a manual one only by creation; an unknown candidate raises `achievement_unknown` (404, new constructor in `core/errors.py`).
- Routes (Viewer reads, Editor writes), under `/api/dashboards/communication`:
  - `GET /achievements?year=` → `list[AchievementOut]` (the year's window; default current year via `Today`).
  - `POST /achievements` manual: `{title (≤ 300), occurred_on}` → `AchievementOut` (`source_kind="manual"`, `ref` = new UUID).
  - `PUT /posts/{post_id}/achievements` body `{achievements: [{source_kind, ref}]}` replaces the post's links, materialising candidates as needed; refuses a dismissed one (409 `achievement_dismissed`).
  - `POST /achievements/dismiss` body `{source_kind, ref, reason?}` → `AchievementOut`; refuses one that already has links (409 `achievement_told`). `POST /achievements/{id}/restore`.
  - `DELETE /achievements/{id}` only for `manual` ones.
- Indicator `communication.achievements_told` (ratio, not reconstructible, `higher_is_better=True`): among achievements (stored or candidates) occurring in the 90 days up to `on`, excluding dismissed ones, the share that are told; `None` when there are none.

- [ ] **Step 1: Write failing tests**: `test_a_candidate_appears_untold_until_a_post_is_linked`, `test_linking_materialises_the_candidate_and_marks_it_told`, `test_two_links_to_the_same_candidate_make_one_row` (two sessions in threads or the advisory-lock path, then one row), `test_unlinking_a_post_makes_it_untold_again`, `test_a_candidate_that_does_not_exist_is_404`, `test_dismissing_hides_it_from_untold_and_restoring_brings_it_back`, `test_a_told_achievement_cannot_be_dismissed`, `test_a_manual_achievement_can_be_created_and_deleted_but_a_derived_one_cannot`, `test_a_viewer_cannot_link`, `test_a_post_of_another_municipality_cannot_be_linked`, `test_the_told_indicator_counts_the_last_ninety_days_and_skips_dismissed`, `test_a_stored_title_does_not_change_when_the_source_is_renamed`.
- [ ] **Step 2: Run** `uv run pytest tests/communication/test_achievements.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement**; the list never reads the other dashboards' tables itself, only `platform.achievements.candidates`.
- [ ] **Step 4: Run** `uv run pytest tests/communication tests/platform/ai tests/platform/test_lifecycle.py -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: achievements, links and the told indicator`.

### Task 6: Spreadsheet import of posts

**Files:**
- Create: `dashboards/communication/imports.py`; modify `__init__.py` (`importable=`)
- Modify: backend `locales/es-AR.json` (`imports.problems.communication.*`, field labels)
- Test: `tests/communication/test_imports.py`, sample files in `backend/tests/imports/files/communication_posts.csv` (and `.xlsx`)

**Interfaces:**
- Consumes: `platform/imports/contract.ImportableEntity`, the `Catalogue` helper only if needed for accounts (accounts are matched by `label`, never created by a file).
- Produces `IMPORTABLE = (ImportableEntity(kind="posts", name="Publicaciones", ...),)` with fields: `date`, `account`, `url`, `format`, `summary`, `reach`, `impressions`, `likes`, `comments`, `shares`, `saves`, `link_clicks`, `metrics_as_of`. Rules: validate with the API's own schemas (`validation.validate`); an unknown account or format, a bad URL, a negative figure or a summary that names somebody is a `Problem`; the last row per normalised URL wins; a URL already loaded is a **conflict** handled by the existing `decision`/option (update the figures or skip), never silently overwritten; written through the `Writer` in lists; `personal=False`.

- [ ] **Step 1: Write failing tests**: `test_a_file_creates_posts_and_checks_writes_nothing`, `test_a_file_updates_the_figures_of_a_known_url`, `test_the_same_url_twice_in_a_file_keeps_the_last_row`, `test_an_unknown_account_is_a_problem_of_that_row`, `test_every_row_is_validated_before_any_is_applied`, `test_undoing_removes_created_posts_and_restores_updated_figures`, `test_the_template_has_examples`, `test_a_viewer_cannot_apply` (follow `tests/imports/test_pipeline.py` and `tests/budget/test_imports.py`).
- [ ] **Step 2: Run** `uv run pytest tests/communication/test_imports.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** following `dashboards/budget/imports.py`.
- [ ] **Step 4: Run** `uv run pytest tests/communication tests/imports -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: load posts from a spreadsheet`.

### Task 7: Frontend foundation, summary and parameters

**Files:**
- Create in `frontend/src/dashboards/communication/`: `api.ts` (`dashboardApi('communication', {...})` plus hooks), `types.ts`, `routes.tsx` (default export; tabs `summary`, `posts`, `achievements`, `load`, `parameters`), `SummaryPage.tsx`, `ParametersPage.tsx` (accounts as `EditableList`-style list with network/kind selects + `<IndicatorTargets dashboardKey="communication" />`), `testData.ts`, `communication.test.tsx`
- Modify: `frontend/src/dashboards/registry.ts` (entry: `key: 'communication'`, `labelKey: 'communication.title'`, icon from `@tabler/icons-react` already used, group of *Transparencia*, `headline: 'communication.achievements_told'`, lazy routes), `frontend/src/platform/errorMessage.ts` (+ its test) for `communication_url_taken`, `achievement_unknown`, `achievement_dismissed`, `achievement_told`, `frontend/src/locales/es-AR.json` (`communication.*`, `errors.*`, `overview.indicators.communication.*`, help texts), `frontend/src/test/server.ts` only if new default handlers are needed
- Modify: `frontend/src/platform/HelpPage.tsx` (section for Comunicación under `guide.sections`)

**Interfaces:**
- Consumes: Tasks 2, 3, 5 routes. Produces TypeScript types mirroring `PostOut`, `AccountOut`, `SummaryOut`, `AchievementOut` and the hooks `useSummary(year)`, `useAccounts()`, `usePosts(paging, filters)`, `useAchievements(year)`, mutations through `platform/useAction.ts`.
- `SummaryPage`: `<StatusStrip dashboardKey="communication" year/>`, `<HeadlineIndicators/>`, a weekly bar chart per account using `platform/chartInk` and `--g360-series`, and the per-account "days since last post" cards (shape + text for ≥ 7 days: `pill` "Sin publicar hace N días").

- [ ] **Step 1: Write failing tests** in `communication.test.tsx`: `renders the summary with indicators and the weekly posts by account`, `shows the empty state when there are no accounts yet and links to the parameters`, `shows the error alert when the summary fails`, `the parameters page adds an account and shows the server error on a duplicate`, `a viewer does not see the parameters tab`, `the dashboard appears in the menu for a member with the grant`. Use `renderApp`, `mockApi`, `t()`; every test ends with the snapshot convention.
- [ ] **Step 2: Run** `GOBERNAR360_VITE_CACHE=<scratchpad cache> npm test -- --run src/dashboards/communication`. Expected: FAIL.
- [ ] **Step 3: Implement** the files above; run `npx vitest --run <files> -u` only after reviewing every snapshot diff (additions only for existing snapshots such as `AppShell`, `HelpPage`, `registry`).
- [ ] **Step 4: Run** `npm test -- --run`, `npm run lint`, `npm run build`. Expected: PASS (`dashboards/tableHeaders.test.ts` and `helpKeys.test.ts` included).
- [ ] **Step 5: Commit** `feat: the communication dashboard in the web app`.

### Task 8: Posts screen

**Files:**
- Create in `frontend/src/dashboards/communication/`: `PostsPage.tsx`, `PostForm.tsx`, `PostPage.tsx` (detail with the linked achievements and an `AchievementPicker`)
- Modify: `routes.tsx`, `communication.test.tsx`, locale, `HelpPage` text

**Interfaces:**
- Consumes: Task 2 posts routes, Task 5 `PUT /posts/{id}/achievements`, `GET /achievements`.
- Produces: a paginated, searchable list (`usePaging`, `fitPage`, `SearchInput`, `Pager`) with filters by account, format and year; `PostForm` (account select, `DateField`, URL, format, summary, the seven figures as number inputs, `metrics_as_of` `DateField`); `PostPage` with edit, delete (`useConfirm`) and the picker listing the year's untold and told achievements.

- [ ] **Step 1: Write failing tests**: `lists posts with their account and interactions`, `searches and pages`, `creates a post and shows the server's duplicate-url error`, `editing keeps what was typed when the save fails`, `deleting asks for confirmation and cancel keeps it` (`answerConfirm`), `links a post to an achievement and shows it as told`, `an editor-less viewer sees no form buttons`.
- [ ] **Step 2: Run** `npm test -- --run src/dashboards/communication`. Expected: FAIL.
- [ ] **Step 3: Implement** the three components; every named column uses `HelpTh` with `communication.help.*` keys.
- [ ] **Step 4: Run** the full vitest, lint and build as in Task 7. Expected: PASS.
- [ ] **Step 5: Commit** `feat: posts screen of communication`.

### Task 9: Achievements screen and file loading

**Files:**
- Create: `AchievementsPage.tsx`, `Timeline.tsx`, `UntoldList.tsx`, `LoadPage.tsx` (`<ImportsPage dashboardKey="communication" refresh=[...]>`)
- Modify: `routes.tsx`, test file, locale (`communication.achievements.*`, `imports.tab` already generic), `HelpPage`

**Interfaces:**
- Consumes: Task 5 routes; the year selector from `platform/years`.
- Produces: `Timeline` draws the year in three lanes by month (achievements, posts, untold), each state with its own shape and a text label for assistive technology (`aria-label` "marzo: 2 logros, 1 publicación, 1 sin contar"); `UntoldList` rows show title, source dashboard (`LabelledBadge`), date and the actions *Vincular a una publicación* (opens a modal with a searchable post list and a *Crear publicación* shortcut to the form), *Descartar* (modal asking an optional reason) and *Restaurar*; a *Registrar un logro* button creates a manual one (`DateField`).

- [ ] **Step 1: Write failing tests**: `shows the three lanes with the counts of each month`, `lists untold achievements with their source`, `links an untold achievement to a post and it leaves the list`, `dismissing asks for a reason and cancel keeps it`, `restoring a dismissed one`, `creates a manual achievement`, `empty state when nothing is pending`, `error alert when the list fails`, `the load tab explains the file and offers the template`.
- [ ] **Step 2: Run** `npm test -- --run src/dashboards/communication`. Expected: FAIL.
- [ ] **Step 3: Implement**; colours only from `--g360-series`, `--g360-better`, `--g360-worse`; look at the screens in both themes.
- [ ] **Step 4: Run** full vitest, `npm run test:coverage` (95 % on every new file), lint, build. Expected: PASS.
- [ ] **Step 5: Commit** `feat: achievements screen and file loading of communication`.

### Task 10: Demo data, e2e, docs and final gates

**Files:**
- Create: `backend/src/gobernar360/seed_communication.py`, `frontend/e2e/communication.spec.ts`, `backend/tests/communication/test_never_public.py`
- Modify: `seed.py` (call it; enable `communication` for Noetinger; its administrator gets it through being administrator, and the demo viewer and editor accounts get the matching grants, as `seed.py` does for the other dashboards), `README.md` (dashboard list and demo notes), `CLAUDE.md` (a *Communication dashboard* subsection and the list under *What this is*), `docs/tasks/todo.md`, `docs/instalacion.md` only if a setting is added (none expected), `docs/tasks/31-communication.md` brief (title ends in ` - DONE`)
- Modify: `backend/tests/platform/ai/test_context.py` (one more case)

**Interfaces:**
- `seed_communication.seed(municipality) -> None`: two accounts (municipality, mayor), about 40 posts over the year with figures, one with a `summary` of fixed marker text, and links so that some demo achievements are told and some (a finished project, a reached target) are untold.

- [ ] **Step 1: Write failing tests**: backend `test_communication_never_public` (publish the site; fetch every `/api/public/...` route, the monthly report JSON/PDF, the open-data package and `data.json`; assert no post URL, summary marker or account label appears), `test_the_assistant_context_has_the_indicators_but_no_post_text` (in `test_context.py`, with a post whose `summary` has a marker); e2e: `an editor loads a post, links an untold achievement and the untold count drops`, `a file upload creates posts and shows them`, `a viewer sees the summary and no write buttons`, `the other municipality sees none of it`.
- [ ] **Step 2: Run** the backend tests and `npx playwright test e2e/communication.spec.ts`. Expected: FAIL.
- [ ] **Step 3: Implement** the seed, the spec's helpers (`goTo(page, 'Comunicación')`), the docs and the brief; update the *Ayuda* section.
- [ ] **Step 4: Run all gates** from Global Constraints (backend `pytest --cov`, `ruff check .`, `ruff format --check .`, `lint-imports`; frontend `npm test -- --run`, `test:coverage`, `lint`, `build`, `npm run e2e`). Expected: all PASS except the known environmental `tests/operations/test_backups.py` failure when `pg_dump` is newer than the server (report it by name if it appears).
- [ ] **Step 5: Commit** `docs: the communication dashboard, its seed, e2e and help`.
