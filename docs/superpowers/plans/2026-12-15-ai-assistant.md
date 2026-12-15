# AI Assistant Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A page "Asistente" where any member who sees the overview reads a once-a-day AI diagnosis of the dashboards they can see, regenerates it with a button, and asks questions in a collapsible chat.

**Architecture:** `platform/ai/` holds a provider port (Anthropic over the injectable `httpx2` client, plus a fake), a context builder that reuses what the overview already computes, a report service that generates in a job after the request commits (the repo never holds a connection open while an external service answers), and a chat service built the same way. The installation's token is an encrypted platform setting; each municipality has an `enabled` switch and a prompt. One report exists per `(municipality, dashboards visible, Argentine day)` and is shared by members with the same dashboards.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, PostgreSQL RLS, `core/secrets` (Fernet), `httpx2`; React 19, Mantine, TanStack Query, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-15-ai-assistant-design.md`

## Global Constraints

- Source code, comments, tests and log messages in English; UI copy only in `frontend/src/locales/es-AR.json`.
- The model sees **only aggregates**: what `overview` computes (indicators with evolution and targets, status lights, combined indicators) plus the current month's `report_tables`. Never `get_summary` whole, never a row of people, households, complaints, applicants or actors.
- The model answers **only from the context**, says "no tengo ese dato" otherwise, cites tablero, indicator and month, and answers in Argentine Spanish. These rules are fixed in code; the municipality's prompt is appended after them as "priorities and tone".
- The token is encrypted with `core/secrets` (owner string `ai`), write-only, and never appears in a response, a log, the audit log or an error. No log or audit entry carries a prompt, a question or an answer: only ids, sizes and token counts.
- Argentine day: take `Today` (`platform/clock.py`), never `date.today()`.
- Defaults: 3 regenerations per report and day, 30 user messages per person and day, 300 per municipality and day. The operator can change the defaults and override them per municipality.
- The feature is **off** in every municipality until its administrator turns it on; the operator can switch it off for one (`allowed`). Available = token loaded and `allowed` and `enabled`.
- A new migration changes `SCHEMA_REVISION` in `core/db.py` (currently `0047`, the new one is `0048`). A tenant table calls `enable_tenant_rls`; a platform table calls `grant_app_access`.
- `GOBERNAR360_AI_MODE` is `live` or `fake`; production refuses `fake` (`main.check_production`). No test touches the network.
- Never run `npx prettier`. Prefer Edit over `sed -i`. Frontend snapshots are regenerated with `npx vitest --run -u` after reviewing the diff.

**Deviation from the spec (ruling):** the spec says the answer streams. The repo rule is not to hold a connection while an external service answers, and a streamed response through `get_db` would. Both the diagnosis and each chat answer are therefore produced by a job after the request commits, and the page polls every 2 s while something is `generating`, showing "escribiendo…". Same user-visible effect, no open transaction. Cost if wrong: the answer appears whole instead of word by word; adding SSE later only changes the transport.

## Review Focus

1. A member with fewer dashboards must never receive content built from others: two members with the same dashboards share a report, one with fewer gets another (Task 5 test `test_a_member_with_fewer_dashboards_gets_another_report`).
2. A `generating` report whose job died must not block forever: after `GENERATION_TIMEOUT` (5 minutes) it counts as failed and can be requested again (Task 5 test `test_a_stuck_generation_can_be_requested_again`).
3. Two members pressing "Regenerar" together start one generation and spend one regeneration (Task 5 test `test_two_regenerations_at_once_run_once`).
4. The municipality's prompt or a title in the data containing the context delimiter cannot close the data block or override the rules (Task 5 test `test_the_data_block_cannot_be_closed_from_inside`).
5. A provider failure (quota, rejected key, unreachable) leaves the report `failed` with a short code, spends no regeneration, and never echoes the key or the provider's body (Task 1 `test_provider_errors_become_ai_errors_without_the_key_or_the_body`, Task 5 `test_a_provider_failure_leaves_the_report_failed_and_spends_nothing` and `test_the_error_of_a_report_is_only_a_reason_code`).
6. Turning the feature off, or the operator revoking it, stops the routes (403 `assistant_unavailable`) even for an open conversation (Task 6).

---

## File structure

Backend (`backend/src/gobernar360/`):

- `platform/ai/__init__.py` empty.
- `platform/ai/ports.py`: `Turn`, `Completion`, `AiError`, `AiPort`.
- `platform/ai/fake.py`: `FakePort`.
- `platform/ai/anthropic_port.py`: `AnthropicPort`.
- `platform/ai/provider.py`: `get_port` FastAPI dependency.
- `platform/ai/models.py`: the five tables.
- `platform/ai/settings.py`: installation and municipality settings, availability, caps, usage.
- `platform/ai/rules.py`: fixed rules and prompt assembly.
- `platform/ai/context.py`: `build`.
- `platform/ai/reports.py`: report service and generation job.
- `platform/ai/chat.py`: conversations and answer job.
- `platform/ai/router.py`: `/assistant/...`.
- `platform/ai/settings_router.py`: admin and operator routes.
- `platform/overview_router.py`: extract `overview_data`, `combined_data`.
- `core/config.py` (`ai_mode`), `core/errors.py` (new codes), `main.py` (routers, production check), `migrations/versions/0048_ai_assistant.py`, `core/db.py`.

Frontend (`frontend/src/`): `platform/assistant/{types.ts,api.ts,AssistantPage.tsx,ReportCard.tsx,ChatCard.tsx,AssistantText.tsx}` with tests, `platform/settings/AiForm.tsx`, `platform/operator/AiForm.tsx` (in `OperatorPage.tsx`'s area), `App.tsx`, `AppShell.tsx` (menu), `platform/errorMessage.ts`, `locales/es-AR.json`.

---

### Task 1: Provider port, fake, Anthropic adapter, mode

**Files:**
- Create: `backend/src/gobernar360/platform/ai/{__init__,ports,fake,anthropic_port,provider}.py`
- Modify: `backend/src/gobernar360/core/config.py` (add `ai_mode: Literal["live", "fake"] = "live"`), `backend/src/gobernar360/main.py` (`check_production`), `backend/.env.example`
- Test: `backend/tests/platform/ai/test_provider.py`, `backend/tests/operations/test_checks.py` (production refuses fake; extend the existing test of `check_production`)

**Interfaces:**
- Produces:
  - `ports.Turn(role: Literal["user", "assistant"], text: str)` (frozen dataclass)
  - `ports.Completion(text: str, input_tokens: int, output_tokens: int)`
  - `ports.AiError(Exception)` with `reason: Literal["unavailable", "rejected", "limit", "empty"]`
  - `ports.AiPort` Protocol: `def complete(self, *, system: str, data: str, turns: list[Turn], model: str, max_tokens: int) -> Completion`. `system` is the fixed rules plus the municipality prompt, `data` the context block; the adapter sends both as the cacheable prefix.
  - `fake.FakePort` records `calls: list[dict]`; `complete` returns `Completion("Respuesta de prueba.", 10, 5)`; raises `AiError("unavailable")` when the last turn's text contains `"FAIL"`.
  - `provider.get_port(db: Db) -> AiPort` (FastAPI dependency): `FakePort()` (one shared instance, `provider.FAKE`) in fake mode, else `AnthropicPort(client, token)` with the token read by `settings.installation_token(db)` (Task 3 defines it; until then import lazily). Tests override it with `client.app.dependency_overrides[get_port]`.

- [ ] **Step 1: Write the failing tests** in `test_provider.py`:
  - `test_the_adapter_sends_the_system_and_the_data_as_cacheable_blocks`: with a fake `httpx2` transport that records the request, `AnthropicPort(client, "sk-test").complete(system="S", data="D", turns=[Turn("user", "Q")], model="claude-sonnet-5-5", max_tokens=100)` posts to `https://api.anthropic.com/v1/messages` with headers `x-api-key: sk-test`, `anthropic-version: 2023-06-01`; the JSON body has `model`, `max_tokens`, `system` as two blocks (`S` then `D`, the last one with `cache_control: {"type": "ephemeral"}`), and `messages == [{"role": "user", "content": "Q"}]`. The response `{"content": [{"type": "text", "text": "A"}], "usage": {"input_tokens": 7, "output_tokens": 3}}` gives `Completion("A", 7, 3)`.
  - `test_provider_errors_become_ai_errors_without_the_key_or_the_body`: status 401 → `AiError` with `reason == "rejected"`; 429 and 529 → `"limit"`; 500 and a `httpx2.TransportError` → `"unavailable"`; empty `content` → `"empty"`. In each case `"sk-test"` is not in `str(error)` and not in `repr(error)`, and the provider's body text is not either.
  - `test_the_fake_records_calls_and_can_fail`.
  - `test_production_refuses_the_fake_mode` (message names `GOBERNAR360_AI_MODE`).
- [ ] **Step 2: Run** `uv run pytest tests/platform/ai/test_provider.py tests/operations -q` — Expected: FAIL (modules missing).
- [ ] **Step 3: Implement** the files above. `AnthropicPort.__init__(self, client: httpx2.Client, api_key: str)`; build the request exactly as the first test says; map errors by status; never put the key or `response.text` in a message. In `check_production` add the same shape of refusal the CiDi and IDECOR ones have. Add `GOBERNAR360_AI_MODE=fake` (commented) to `.env.example`.
- [ ] **Step 4: Run** the same command — Expected: PASS.
- [ ] **Step 5: Commit** `feat: AI provider port with a fake and the Anthropic adapter`.

---

### Task 2: Tables and migration

**Files:**
- Create: `backend/src/gobernar360/platform/ai/models.py`, `backend/migrations/versions/0048_ai_assistant.py`
- Modify: `backend/migrations/env.py` (import the models), `backend/src/gobernar360/core/db.py` (`SCHEMA_REVISION = "0048"`), `backend/tests/platform/test_isolation_audit.py` (`WITHOUT_POLICY`)
- Test: `backend/tests/test_models_match_migrations.py` and `backend/tests/platform/test_lifecycle.py` (existing, must pass), `backend/tests/platform/ai/test_models.py`

**Interfaces:**
- Produces (all `Base` models, `uuid_pk()` ids):
  - Platform, no RLS, `grant_app_access`: `AiInstallationSettings` (`__tablename__ = "ai_installation_settings"`: `id: int` primary key with `CheckConstraint("id = 1")`, `encrypted_token: bytes | None`, `model: str` default `"claude-sonnet-5-5"`, `regenerations_per_day: int` default 3, `messages_per_user_day: int` default 30, `messages_per_municipality_day: int` default 300, `not_exported("the installation's token")`); `AiMunicipalitySettings` (`"ai_municipality_settings"`: `municipality_id` pk FK, `allowed: bool` default true, `enabled: bool` default false, `prompt: str` default `""` max 5000, `prompt_version: int` default 1, and nullable `regenerations_per_day`, `messages_per_user_day`, `messages_per_municipality_day` overrides).
  - Tenant, `TenantMixin`, `enable_tenant_rls`: `AiReport` (`"ai_reports"`: `scope: str`, `day: date`, `state` in `generating|ready|failed`, `context: str`, `prompt_version: int`, `model: str`, `diagnosis: str`, `error: str` (a short code), `regenerations: int`, `input_tokens: int`, `output_tokens: int`, `requested_by: UUID` FK users, `requested_at: datetime`, `finished_at: datetime | None`; unique `(municipality_id, scope, day)`); `AiConversation` (`user_id`, `report_id`, `generation: int` = the report's `regenerations` when it began, `title: str` max 80, `created_at`); `AiMessage` (`conversation_id`, `role` in `user|assistant`, `text`, `state` in `pending|ready|failed`, `day: date`, `input_tokens`, `output_tokens`, `created_at`). `AiMessage` also has `user_id` (FK users), for the per-person count, with an index on `(municipality_id, user_id, day)`.
- [ ] **Step 1: Write the failing test** `test_models.py::test_a_municipality_cannot_see_the_reports_of_another` (insert with `make_municipality` twice through the owner connection, read through `tenant_session`), and `test_one_report_per_scope_and_day` (a second row with the same `(municipality, scope, day)` raises `IntegrityError`).
- [ ] **Step 2: Run** `uv run pytest tests/platform/ai/test_models.py tests/test_models_match_migrations.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** models and the migration (`op.create_table` for all five, `enable_tenant_rls` for the three tenant tables, `grant_app_access` for the two platform ones, and a default row `id = 1` in `ai_installation_settings`). Add the two platform tables to `WITHOUT_POLICY`. `lifecycle` works its tables out from the models, so run its test unchanged.
- [ ] **Step 4: Run** `uv run pytest tests/platform/ai tests/test_models_match_migrations.py tests/platform/test_isolation_audit.py tests/platform/test_lifecycle.py tests/test_health.py -q` — Expected: PASS.
- [ ] **Step 5: Commit** `feat: tables of the AI assistant`.

---

### Task 3: Settings, availability and the routes that change them

**Files:**
- Create: `backend/src/gobernar360/platform/ai/settings.py`, `backend/src/gobernar360/platform/ai/settings_router.py`
- Modify: `backend/src/gobernar360/core/errors.py`, `backend/src/gobernar360/main.py` (include the router)
- Test: `backend/tests/platform/ai/test_settings.py`

**Interfaces:**
- Consumes: Task 2 models; `core.secrets.encrypt(value, owner) -> bytes` / `decrypt`; `access.require_operator`, `access.require_municipality_admin`, `audit.record_change`.
- Produces (`settings.py`):
  - `installation(db: Session) -> AiInstallationSettings`
  - `installation_token(db: Session) -> str | None` (decrypts with owner `"ai"`; returns None without a token; a `SecretsUnavailable` propagates)
  - `municipality(db: Session, municipality_id: uuid.UUID) -> AiMunicipalitySettings` (creates the default row when missing)
  - `Caps(regenerations_per_day: int, messages_per_user_day: int, messages_per_municipality_day: int)` and `caps(db, municipality_id) -> Caps` (the municipality's override else the installation's default)
  - `is_available(db: Session, municipality_id: uuid.UUID) -> bool` and `require_available(ctx: RequestContext) -> None` raising `errors.assistant_unavailable()` (403, code `assistant_unavailable`)
  - `usage(db, municipality_id, month_start: date) -> Usage(reports: int, messages: int, input_tokens: int, output_tokens: int)`
- Routes (`settings_router.router`, no prefix of its own; paths absolute):
  - `GET /platform/ai` and `PUT /platform/ai` (operator): body `{token: SecretStr | None, model: str, regenerations_per_day: int, messages_per_user_day: int, messages_per_municipality_day: int}`, caps 0–1000, model 1–100 chars; the response is `{token_loaded: bool, model, ...caps}` and never the token. A missing `token` keeps the stored one.
  - `GET /platform/municipalities/{municipality_id}/ai` and `PUT` (operator): `{allowed: bool, regenerations_per_day: int | None, messages_per_user_day: int | None, messages_per_municipality_day: int | None}`; the GET adds `usage` of the current month.
  - `GET /admin/settings/ai` and `PUT` (municipality administrator): `{enabled: bool, prompt: str}` (max 5000), response `{available: bool, enabled, allowed, token_loaded, prompt, prompt_version}`. Saving a different prompt does `prompt_version += 1`.
- Audit (`record_change`): token change records `{"token": "changed"}`; the prompt records only `prompt_version`; never the text.

- [ ] **Step 1: Write the failing tests** in `test_settings.py`:
  - `test_the_token_is_stored_encrypted_and_never_returned`: operator `PUT /api/platform/ai` with `token="sk-secret-123"`; the response and a later `GET` have `token_loaded: true` and `"sk-secret-123"` is nowhere in either body; the stored `encrypted_token` is not the plain text; `installation_token(db) == "sk-secret-123"`; a `PUT` without `token` keeps it.
  - `test_the_audit_log_never_holds_the_token_or_the_prompt`: after saving both, no `audit_log` row text contains the token or the prompt.
  - `test_available_needs_token_allowed_and_enabled` (parametrised over the eight combinations; only token + allowed + enabled is True).
  - `test_the_operator_can_switch_a_municipality_off` and `test_a_municipality_overrides_the_default_caps` (`caps` returns the override, else the default).
  - `test_changing_the_prompt_bumps_its_version_and_saving_the_same_one_does_not`.
  - `test_only_the_administrator_of_the_municipality_sets_the_prompt` (a viewer 403; the operator 403 on `/api/admin/settings/ai`; cross-municipality isolation: admin of A never reads B's settings).
  - `test_the_prompt_is_limited_to_5000_characters` (5000 ok, 5001 → 422).
- [ ] **Step 2: Run** `uv run pytest tests/platform/ai/test_settings.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** `settings.py`, `settings_router.py`, the two error constructors (`assistant_unavailable` 403, `assistant_limit` 429, plus `report_not_ready` 409 and `conversation_outdated` 409 for the later tasks) and register the router in `create_app`.
- [ ] **Step 4: Run** `uv run pytest tests/platform/ai tests/platform/test_texts.py -q` — Expected: PASS.
- [ ] **Step 5: Commit** `feat: settings of the AI assistant`.

---

### Task 4: The context

**Files:**
- Create: `backend/src/gobernar360/platform/ai/context.py`
- Modify: `backend/src/gobernar360/platform/overview_router.py`
- Test: `backend/tests/platform/ai/test_context.py`

**Interfaces:**
- Consumes: `access.effective_levels`, `indicators.dashboard_evolution`, `indicators.visible_combined`, `indicators.combined_evolution`, `status.recent`, `DashboardModule.report_tables`.
- Produces:
  - In `overview_router.py`, move the bodies of the two routes into `overview_data(ctx: RequestContext, today: date) -> list[DashboardOverview]` and `combined_data(ctx, today) -> list[indicators.CombinedEvolution]`; the routes call them. Existing overview tests must pass unchanged.
  - `context.BuiltContext(scope: str, dashboards: list[str], text: str)` (frozen dataclass); `scope` is the visible dashboard keys sorted and joined with `","`.
  - `context.build(ctx: RequestContext, today: date) -> BuiltContext`. The text has one section per dashboard (its name from `module.name`, each indicator's label from the registry's catalogue `name`, today's value, the previous months, the target of the year and the deviation, and its latest status lights), then the combined indicators, then the tables of the month (`report_tables(ctx, first_day_of_month, today)`: title, columns, rows). Dashboards with no indicators (maps) and no tables are left out of `dashboards`.

- [ ] **Step 1: Write the failing tests**:
  - `test_the_context_has_only_the_dashboards_the_member_can_see` (two members of one municipality, one with Projects and Economic, one with Economic only: `scope` and `text` differ, and the second's text contains no Projects indicator name).
  - `test_the_scope_is_the_same_for_members_with_the_same_dashboards`.
  - `test_the_context_holds_no_personal_data`: seed every dashboard with identifiable strings (an actor named "Zulema Quiroga", a household's surname, a complaint resident's name and document, an applicant, a project named "Plaza de Zulema") using the factories each dashboard has, then assert none of those strings, and no 8-digit document, is in `text`. (If a report table legitimately holds a project or zone name from a catalogue, that name is public by design: list in the test which strings are allowed and why.)
- [ ] **Step 2: Run** `uv run pytest tests/platform/ai/test_context.py tests/platform/test_overview.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** the extraction and `build`. The line format is yours; keep one indicator per line and the same ordering as the overview so the text is deterministic.
- [ ] **Step 4: Run** the same command plus `uv run pytest tests/platform -k overview -q` — Expected: PASS.
- [ ] **Step 5: Commit** `feat: the context the assistant reads`.

---

### Task 5: The report: rules, generation, caps, routes

**Files:**
- Create: `backend/src/gobernar360/platform/ai/rules.py`, `backend/src/gobernar360/platform/ai/reports.py`, `backend/src/gobernar360/platform/ai/router.py`
- Modify: `backend/src/gobernar360/main.py` (include `ai.router.router`)
- Test: `backend/tests/platform/ai/test_reports.py`, `backend/tests/platform/ai/test_rules.py`

**Interfaces:**
- Consumes: Tasks 1–4.
- Produces:
  - `rules.system_prompt(municipal_prompt: str) -> str`: the fixed rules (English text asking for Argentine-Spanish answers; only the data block; "no tengo ese dato"; cite tablero, indicator, month; no invented causes; never repeat personal data given in a question; plain text, paragraphs and `- ` bullets) followed by `"Priorities and tone set by this municipality:\n" + municipal_prompt` when it is not empty.
  - `rules.data_block(context_text: str) -> str`: wraps the text in `<data>` … `</data>` and replaces any `<data>`/`</data>` (case-insensitive) inside the text with `[data]`/`[/data]`. The municipal prompt goes through `rules.clean_prompt(text) -> str` that does the same for the tags.
  - `reports.GENERATION_TIMEOUT = timedelta(minutes=5)`
  - `reports.ReportView` (pydantic): `state: Literal["none", "generating", "ready", "failed"]`, `day: date`, `diagnosis: str`, `generated_at: datetime | None`, `regenerations_left: int`, `outdated: bool` (the report's `prompt_version` differs from the municipality's), `dashboards: list[str]`, `error: str`.
  - `reports.current(ctx, today) -> ReportView`; `reports.request(ctx, today, work: list[Callable[[], None]], *, regenerate: bool) -> ReportView`; `reports.generate(municipality_id: uuid.UUID, report_id: uuid.UUID, port: AiPort) -> None` (the job: opens `tenant_session`, calls `port.complete`, saves; on `AiError` saves `state="failed"` and `error=<reason>`; on success stores the diagnosis, tokens and `finished_at`).
  - Routes (`router.py`, prefix `/assistant`, all `Context` + `require_available`): `GET /status` → `{available: bool}` (does **not** raise), `GET /report`, `POST /report`, `POST /report/regenerate`.
- Behaviour: `request` takes `pg_advisory_xact_lock` on a key hashed from `(municipality, scope, day)`, then: no row → insert `generating` with the freshly built `context` and `prompt_version`, queue `generate`; row `ready` and not `regenerate` → return it, no spend; row `generating` and younger than `GENERATION_TIMEOUT` → return it, no spend; row `generating` older than the timeout, or `failed` → regenerate without spending the cap when the last attempt failed; `regenerate` on `ready` → if `regenerations >= caps.regenerations_per_day` raise `errors.assistant_limit()`, else `regenerations += 1`, rebuild context, queue.

- [ ] **Step 1: Write the failing tests** (the port is overridden with a `FakePort` through `get_port`; days pinned with `client.app.dependency_overrides[get_today]`):
  - `test_the_first_request_generates_and_the_next_reads_the_same_report`: POST → state `generating`, the job runs, GET → `ready` with the fake's text; a second POST does not call the port again (`len(port.calls) == 1`).
  - `test_a_report_is_per_day`: the next day a new one is generated.
  - `test_two_members_with_the_same_dashboards_share_the_report` and `test_a_member_with_fewer_dashboards_gets_another_report` (the second's `FakePort` call data does not contain the other dashboard's name).
  - `test_regenerating_spends_one_and_stops_at_the_cap` (cap 3 by default: the 4th is 429 with code `assistant_limit`; `regenerations_left` goes 3, 2, 1, 0).
  - `test_two_regenerations_at_once_run_once`: pre-insert a `generating` row younger than the timeout, POST regenerate twice, assert the port was never called and `regenerations` did not change.
  - `test_a_stuck_generation_can_be_requested_again`: a `generating` row with `requested_at` 6 minutes old is generated again on POST.
  - `test_a_provider_failure_leaves_the_report_failed_and_spends_nothing` (fake raising `AiError("limit")`: GET shows `failed` with `error == "limit"`; `regenerations` unchanged; the next POST retries and succeeds) and `test_the_error_of_a_report_is_only_a_reason_code` (whatever message the port's `AiError` carries, the stored `error` and the response hold only the reason).
  - `test_a_new_prompt_marks_the_report_outdated`.
  - `test_the_data_block_cannot_be_closed_from_inside` (in `test_rules.py`): a context text and a municipal prompt both containing `</data>` and `<DATA>` come out with those tags neutralised and exactly one `<data>` and one `</data>` in `data_block`; the fixed rules come before the municipal prompt in `system_prompt`.
  - `test_the_routes_are_closed_when_it_is_off` (not enabled, `allowed` false, no token: 403 `assistant_unavailable`, while `GET /status` answers `{available: false}`).
  - `test_a_member_without_dashboards_gets_an_empty_report_state`: `none` state and no call to the provider.
  - Contract: `test_the_log_has_no_text_of_the_report` (`caplog`: no diagnosis, prompt or context text in any record).
- [ ] **Step 2: Run** `uv run pytest tests/platform/ai/test_reports.py tests/platform/ai/test_rules.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** the three files. The job closure captures only ids and the `AiPort`; it runs through `AfterCommit` (`work.append(lambda: generate(...))`). The route declares `work: AfterCommit` before `ctx: Context` as `platform/jobs.py` says.
- [ ] **Step 4: Run** `uv run pytest tests/platform/ai -q` — Expected: PASS.
- [ ] **Step 5: Commit** `feat: the daily AI report and its regeneration`.

---

### Task 6: The chat

**Files:**
- Create: `backend/src/gobernar360/platform/ai/chat.py`
- Modify: `backend/src/gobernar360/platform/ai/router.py`
- Test: `backend/tests/platform/ai/test_chat.py`

**Interfaces:**
- Consumes: Task 5 (`reports.current`, `rules`, the stored `context` and `diagnosis` of the report).
- Produces (routes under `/assistant`, `require_available`):
  - `GET /conversations` → the caller's conversations, newest first: `[{id, title, created_at, outdated: bool, messages: int}]`.
  - `POST /conversations` → 201 `{id}`; needs a `ready` report today, else 409 `report_not_ready`.
  - `GET /conversations/{id}` → `{id, title, outdated, messages: [{id, role, text, state, created_at}]}`; another user's or another municipality's id is 404.
  - `POST /conversations/{id}/messages` body `{text: str}` (1–2000 chars) → 202 with the conversation; creates the user message (`ready`) and an assistant message (`pending`) and queues `chat.answer(municipality_id, message_id, port)`; refuses with 409 `conversation_outdated` when the conversation's `generation` differs from the report's `regenerations` or its report is not today's, 429 `assistant_limit` over the person's or the municipality's daily messages, 409 while another answer is `pending`.
  - `chat.answer(municipality_id, assistant_message_id, port) -> None`: the job; sends `system_prompt`, `data_block(report.context)` plus the diagnosis as the first assistant turn, then the conversation's turns; on `AiError` the message becomes `failed`, otherwise `ready` with tokens. A `pending` assistant message older than `GENERATION_TIMEOUT` is treated as `failed` when listed.
- Behaviour: the title is the first question cut to 80 chars; a failed answer does not count toward the daily limit.

- [ ] **Step 1: Write the failing tests**:
  - `test_a_question_is_answered_from_the_days_report` (the `FakePort` call's `data` equals the report's data block and the first turn is the diagnosis).
  - `test_a_conversation_is_only_its_owners` (another member of the same municipality, an administrator and a member of another municipality all get 404 on GET and POST).
  - `test_the_message_limits_per_person_and_per_municipality` (set caps to 2 and 3: the third message of one person is 429; a second person's second message hits the municipality cap).
  - `test_a_failed_answer_does_not_count` and `test_a_pending_answer_blocks_the_next_question` and `test_a_pending_answer_that_never_came_is_shown_failed`.
  - `test_regenerating_makes_the_conversation_outdated` (writing to it → 409 `conversation_outdated`; reading it still works) and `test_a_conversation_of_yesterday_is_read_only`.
  - `test_turning_it_off_stops_an_open_conversation` (403 on GET and POST).
  - `test_a_question_longer_than_2000_characters_is_refused` (2000 ok, 2001 → 422).
  - `test_the_chat_never_logs_a_question_or_an_answer` (`caplog`).
- [ ] **Step 2: Run** `uv run pytest tests/platform/ai/test_chat.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement** `chat.py` and the routes. The per-person count is `AiMessage` rows with `role="user"`, `state="ready"`, `user_id`, `day`; a failed answer's question is excluded by also checking the answer next to it (mark the user message `failed` too when its answer fails).
- [ ] **Step 4: Run** `uv run pytest tests/platform/ai -q` then, from `backend/`, `uv run pytest --cov -q`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports` — Expected: all PASS, coverage ≥ 95 % per file for `platform/ai`.
- [ ] **Step 5: Commit** `feat: chat with the AI assistant`.

---

### Task 7: Frontend, the report

**Files:**
- Create: `frontend/src/platform/assistant/{types.ts,api.ts,AssistantText.tsx,ReportCard.tsx,AssistantPage.tsx}` and `AssistantPage.test.tsx`, `AssistantText.test.tsx`
- Modify: `frontend/src/App.tsx` (route `assistant` inside `SignedIn`), `frontend/src/platform/AppShell.tsx` (menu item "Asistente IA" after "Resumen general", shown only when `GET /assistant/status` says `available`), `frontend/src/platform/errorMessage.ts` (`assistant_unavailable`, `assistant_limit`, `report_not_ready`, `conversation_outdated`), `frontend/src/locales/es-AR.json` (`assistant.*`, `errors.*`), `frontend/src/test/server.ts` (default handler `GET /assistant/status` → `{available: false}`)

**Interfaces:**
- Produces: `api.ts` hooks `useAssistantStatus()`, `useAssistantReport()` (polls every 2000 ms while `state === 'generating'`, otherwise never), `useGenerateReport()`, `useRegenerateReport()` (built on `platform/useAction.ts`, invalidating the report key); `AssistantText({ text })` renders plain text as paragraphs and `- ` bullets as a list, never as HTML.
- Page (design option A): title "Asistente"; the report card: "Diagnóstico de hoy · DD/MM/YYYY" (`formatDate`), "Armado a las HH:mm · te quedan N de M regeneraciones", button "Regenerar informe IA" (disabled while generating or with 0 left, tooltip says why), an "informe desactualizado" alert when `outdated`, the provider notice "Armado solo con datos agregados de los tableros que podés ver. Se envía a un proveedor externo de IA.", and the states: `none` (button "Generar informe de hoy"), `generating` ("Armando el informe…" with a loader), `failed` (alert with the error text per `error` code and a retry button).

- [ ] **Step 1: Write the failing tests** (`mockApi` for the routes, `t()` for copy): shows a ready report with date, time, regenerations left and the notice; "Regenerar informe IA" posts to `/assistant/report/regenerate` and the page shows "Armando el informe…" until the polled GET says `ready` (use fake timers for the 2 s poll); the button is disabled with 0 left; the outdated alert; the failed state with its retry; the `none` state's generate button; `AssistantText` renders `- a\n- b` as a list and `<b>x</b>` as literal text.
- [ ] **Step 2: Run** `npx vitest --run src/platform/assistant` — Expected: FAIL.
- [ ] **Step 3: Implement.** Copy goes only in `es-AR.json`.
- [ ] **Step 4: Run** `npx vitest --run src/platform/assistant src/platform/AppShell.test.tsx src/platform/errorMessage.test.ts` then `npx vitest --run -u` only for snapshots whose diff is the new menu item or copy (review the diff first) — Expected: PASS.
- [ ] **Step 5: Commit** `feat: the AI report page`.

---

### Task 8: Frontend, the collapsible chat

**Files:**
- Create: `frontend/src/platform/assistant/ChatCard.tsx`, `ChatCard.test.tsx`
- Modify: `frontend/src/platform/assistant/{api.ts,types.ts,AssistantPage.tsx}`, `locales/es-AR.json`

**Interfaces:**
- Consumes: Task 7. Produces hooks `useConversations()`, `useConversation(id)` (polls every 2000 ms while its last assistant message is `pending`), `useCreateConversation()`, `useSendMessage(id)`.
- Card: header "Preguntale al asistente" with a chevron button (`aria-expanded`) and the number of messages; collapsed shows only the header. Default open from 48em upward and closed below (`useMediaQuery`); the person's choice is stored in `localStorage` under `g360.assistant.chat` inside try/catch and the page works without it. Body: the messages (user right, assistant left, "escribiendo…" for `pending`, an error line for `failed`), suggested questions when the conversation is empty ("¿Qué indicadores están lejos de la meta?", "¿Qué cambió este mes?", "Resumilo en tres líneas"), a textarea with Enter to send and Shift+Enter for a new line, "Enviar" disabled while empty or while an answer is pending, a "Nueva conversación" button, and the outdated notice ("Esta conversación usa datos anteriores. Empezá una nueva.") that replaces the box. The chat is hidden until the report is `ready`.

- [ ] **Step 1: Write the failing tests**: collapses and expands (`aria-expanded` flips and the messages leave the document); starts closed on a narrow viewport and open on a wide one; remembers the choice and still works when `localStorage` throws; sending posts the text, shows the question at once and "escribiendo…" until the poll returns the answer; a suggestion sends its text; the limit error (429) shows its message and keeps the text; an outdated conversation shows the notice and no box; no chat before the report is ready.
- [ ] **Step 2: Run** `npx vitest --run src/platform/assistant/ChatCard.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npx vitest --run src/platform/assistant`, `npm run lint`, `npm run build` — Expected: PASS.
- [ ] **Step 5: Commit** `feat: the collapsible chat of the assistant`.

---

### Task 9: Frontend, settings for the administrator and the operator

**Files:**
- Create: `frontend/src/platform/settings/AiForm.tsx` (+ test), `frontend/src/platform/OperatorAiPanel.tsx` (+ test)
- Modify: `frontend/src/platform/settings/SettingsPage.tsx` (`ALL_TABS` gains `'ai'`, shown to the municipality's own administrators), `frontend/src/platform/OperatorPage.tsx` (the installation panel: token, model, caps), `frontend/src/platform/MunicipalityPage.tsx` (allowed switch, caps override, usage of the month), `frontend/src/platform/operatorApi.ts`, `locales/es-AR.json`

**Interfaces:**
- Consumes: Task 3 routes. The administrator's tab: a switch "Activar el asistente de IA" (disabled with an explanation when `available` is false because there is no token or the operator closed it), a textarea "Prompt del municipio" (max 5000 with a counter), a Save button, and the notice about the external provider. The operator panel: a password field "Token del proveedor" (placeholder "Cargado" when `token_loaded`; empty keeps it), the model, the three default caps. Per municipality: "Permitir el asistente", optional caps, and the month's reports, messages and tokens.

- [ ] **Step 1: Write the failing tests**: the token field never shows a stored token and an empty field sends no `token`; saving the prompt sends `{enabled, prompt}`; the switch is disabled with the reason when unavailable; over 5000 characters is refused in the form; the operator's caps accept 0–1000; the tab does not exist for the operator's view of a municipality (they have their own panel).
- [ ] **Step 2: Run** `npx vitest --run src/platform/settings src/platform/OperatorPage.test.tsx src/platform/MunicipalityPage.test.tsx` — Expected: FAIL.
- [ ] **Step 3: Implement.** Use the existing save-bar and `useAction` patterns of `NoticesForm.tsx`.
- [ ] **Step 4: Run** the same command and `-u` only for reviewed snapshot diffs — Expected: PASS.
- [ ] **Step 5: Commit** `feat: settings of the AI assistant in the web app`.

---

### Task 10: Help, docs, e2e, final gates

**Files:**
- Modify: `frontend/src/locales/es-AR.json` (`guide.*` section for the assistant), `CLAUDE.md` (an "AI assistant" subsection under Architecture and the command list: `GOBERNAR360_AI_MODE`), `docs/instalacion.md` (the token and mode), `frontend/playwright.config.ts` (`GOBERNAR360_AI_MODE=fake` for the e2e API), `docs/tasks/todo.md` (a line for the assistant)
- Create: `frontend/e2e/assistant.spec.ts`

- [ ] **Step 1: Write the failing e2e** `assistant.spec.ts` (serial): the operator loads a token and allows the assistant for Noetinger; the administrator turns it on and saves a prompt; `lectura@noetinger.test` opens "Asistente IA", sees "Armando el informe…" then the diagnosis, presses "Regenerar informe IA" (the left count drops by one), collapses and expands the chat and asks a question and sees the fake's answer; `sinacceso@noetinger.test` has no menu item.
- [ ] **Step 2: Run** `npx playwright test e2e/assistant.spec.ts` — Expected: FAIL.
- [ ] **Step 3: Write** the Help section, the `CLAUDE.md` text, the installation note and the config; make the e2e pass.
- [ ] **Step 4: Run all gates.** In `backend/`: `uv run pytest --cov`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports`. In `frontend/`: `npm test -- --run`, `npm run test:coverage`, `npm run lint`, `npm run build`, `npm run e2e`. Expected: all PASS (one known local failure: `tests/operations/test_backups.py`, `pg_dump` newer than the server).
- [ ] **Step 5: Commit** `docs: the AI assistant, its help and its e2e` and open the PR.
