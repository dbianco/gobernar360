# Parameters pages UX Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the parameters pages of the dashboards understandable to non-technical staff: explained sections (A), short lists as chips (B), collapsible trees with guarded deletion (C), targets that show where each indicator stands (D), and formatted amounts with on-demand forms (E).

**Architecture:** Change the shared components (`EditableList`, `IndicatorTargets`, plus two new ones) so every `ParametersPage` improves together, then adapt each page. The only backend change is a generic "how many records use this" count (`platform/usage.py`) attached to catalog list responses as `uses`; deleting stays guarded by the existing 409 `in_use`.

**Tech Stack:** FastAPI + SQLAlchemy (RLS), React 19 + Mantine + TanStack Query, vitest + msw, Playwright.

**Spec:** Mock-ups the user chose from, `~/Desktop/parametros-opciones.html` (options A to E, all approved: "vamos con todas las que podamos"). No separate spec document.

## Global Constraints

- Source, comments, tests and log messages in English; UI copy only in `frontend/src/locales/es-AR.json`.
- Never run `npx prettier`. Prefer the Edit tool over `sed -i`.
- Every named table column in a dashboard uses `<HelpTh help=...>` (`tableHeaders.test.ts`, `helpKeys.test.ts` enforce it).
- Confirmations use `useConfirm()`, never `window.confirm`. Dates through `DateField`. Sizes in `rem`. Colours from the theme tokens (`--g360-*`), checked in both themes.
- Backend: flush, never commit, in request code; ids received in a body go through `tenant_crud.resolve()`. A new tenant resource needs an isolation test.
- Every component test ends with a screen snapshot: after an intended change, review the diff and update with `npx vitest --run <files> -u`.
- When a feature changes how something is used, update its section in the help (`guide.*` in the locale, `platform/HelpPage.tsx`).
- Commits end with the two attribution lines from the session reminder. Do not push or merge without asking.
- Work on branch `parameters-ux` cut from `main`.

## Review Focus

- A catalog item used by records must never be removable from any new control (chip ×, tree menu, keyboard): the control is disabled and says why; the server's 409 `in_use` still wins if the count is stale.
- `uses` must count only the municipality's rows (RLS) and include children (subcategories under a category, objectives under an axis).
- Targets: a year other than the current one has no "today" value; do not show one. Clearing a box removes the target; an invalid number must not enable saving; saving several targets where one fails must report it and keep the others.
- Renaming or adding with only whitespace, duplicate names (server error shown, chip not added), and 200-character names.
- Keyboard and screen reader: chips are buttons with accessible names ("Quitar Agro", "Renombrar Agro"); the tree uses real `<details>`/buttons; every disabled delete exposes its reason as text, not only a tooltip.
- Phone width (390px): tabs wrap, trees and the targets table do not overflow horizontally.

---

## File Structure

- Create `backend/src/gobernar360/platform/usage.py`: reference counts derived from foreign keys.
- Modify each dashboard's `parameters_router.py` (economic, projects, complaints, procedures, traffic, social, environment) and its `schemas.py`: catalog outputs carry `uses`.
- Create `frontend/src/platform/params/ParameterSection.tsx` and `ParameterTabs.tsx`: a titled section with "what is this for" text and a count, and tabs whose labels carry counts.
- Create `frontend/src/platform/params/CatalogTree.tsx`: collapsible parent/children catalog.
- Modify `frontend/src/platform/EditableList.tsx` (chips), `frontend/src/platform/indicators/IndicatorTargets.tsx` (context and one save bar).
- Modify the seven `ParametersPage.tsx` that use `EditableList` and `projects/ParametersPage.tsx` (terms form and amounts).
- Modify `frontend/src/locales/es-AR.json`, the help topic, `CLAUDE.md` (a line under Frontend conventions).

---

### Task 1: Usage counts (backend, platform)

**Files:**
- Create: `backend/src/gobernar360/platform/usage.py`
- Test: `backend/tests/platform/test_usage.py`

**Interfaces:**
- Produces: `usage.annotate(db: Session, model: type, rows: Sequence[Any]) -> None`, which sets an int attribute `uses` on each row: the number of rows, in tables that have a foreign key to `model`'s primary key, that point at it. Foreign keys are found from `model.__table__.metadata`, so a new referencing table is counted without edits. Works inside the request's RLS session (counts only the tenant's rows).
- Produces: `class UsesMixin(BaseModel)` with `uses: int = 0`, for catalog output schemas (`from_attributes`).

- [ ] **Step 1: Write failing tests** in `test_usage.py`, using the economic dashboard's factories: a sector used by 2 actors counts 2; an unused one 0; tool category counts its tools and its subcategories; rows of another municipality are not counted (two municipalities, same-named sector).
- [ ] **Step 2: Run** `uv run pytest tests/platform/test_usage.py -q`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `usage.annotate` with one grouped `COUNT` query per referencing foreign key column (union of results per id), and `UsesMixin`.
- [ ] **Step 4: Run again.** Expected: PASS. `uv run ruff check . && uv run ruff format --check . && uv run lint-imports` clean.
- [ ] **Step 5: Commit** `feat: count how many records use a catalog item`.

### Task 2: Catalog lists return `uses` (backend, all dashboards)

**Files:**
- Modify: `dashboards/{economic,projects,complaints,procedures,traffic,social,environment}/parameters_router.py` and their `schemas.py` (catalog out schemas inherit `UsesMixin`).
- Test: one `test_parameters_uses.py` per dashboard, next to its existing tests.

**Interfaces:**
- Consumes: `usage.annotate`, `UsesMixin`.
- Produces: every `GET` of a catalog the frontend edits with `EditableList` (economic: actor-types, sectors, tool-categories, tool-subcategories; projects: terms children as listed in its `ParametersPage` — axes, objectives, departments, programs, owners; complaints, procedures, traffic, social, environment: each list their page edits) returns items with `uses: int`.

- [ ] **Step 1: Write failing tests**, one per catalog: create the item, create one record using it, `GET` the list, assert `uses == 1` for it and `0` for an unused sibling; and that `DELETE` of the used one answers 409 `in_use`.
- [ ] **Step 2: Run** `uv run pytest tests/<dashboard> -q -k uses`. Expected: FAIL (`uses` missing).
- [ ] **Step 3: Implement**: in each list route call `usage.annotate(ctx.db, Model, rows)` before returning. For `_add_name_catalog` (economic) do it once in the shared closure.
- [ ] **Step 4: Run** the whole backend: `uv run pytest --cov`, ruff, `lint-imports`. Coverage per file stays ≥ 95 %. Isolation test (`test_isolation_audit`, `test_lifecycle`) still passes since only a field was added.
- [ ] **Step 5: Commit** `feat: catalog lists say how many records use each item`.

### Task 3: Short lists as chips (B)

**Files:**
- Modify: `frontend/src/platform/EditableList.tsx`, its test, `locales/es-AR.json` (`app.list.*`)
- Modify: the `ListItem` type: `uses?: number`

**Interfaces:**
- Produces: `EditableList` prop `variant?: 'chips' | 'rows'` (default `'chips'` when there is no `renderDetail`, `'rows'` otherwise). Chip: name, `uses` badge when defined, `×` button named "Quitar {name}" (disabled with visible reason text "En uso por N" when `uses > 0`), click on the name opens inline rename (same `renameNamed` label). The add field is a single input plus the Enter key. Search box rules unchanged (more than the smallest page).

- [ ] **Step 1: Write failing tests**: renders chips with counts; delete disabled and reason shown when `uses > 0`; delete asks `useConfirm` and calls `onDelete`; rename via click, Escape cancels; whitespace-only add does nothing; server error keeps the typed text (add returns falsy).
- [ ] **Step 2: Run** `npm test -- --run src/platform/EditableList.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement** the chips variant keeping the existing rows variant for `renderDetail` callers until Task 4 replaces them.
- [ ] **Step 4: Run** the test file, then `-u` only after reading the snapshot diffs of dependants (`ParametersPage` tests). Expected: PASS.
- [ ] **Step 5: Commit** `feat: lists of names as chips`.

### Task 4: Collapsible tree (C)

**Files:**
- Create: `frontend/src/platform/params/CatalogTree.tsx` and test.

**Interfaces:**
- Produces: `<CatalogTree parents: TreeNode[] children: (parent) => ListItem[] labels: {...} onAddParent onAddChild onRename onDelete />` with `TreeNode = ListItem & { uses?: number }`. Each parent is a `<details>` row showing name, "N hijos · M en uso" summary and a `⋯` menu (Renombrar, + Agregar hijo, Eliminar). Children are rows with name, uses and the same menu. Exactly one add field per level, opened by the menu or the "+" button. Delete is disabled with text "En uso por N" when `uses > 0` or, for a parent, when it has children.

- [ ] **Step 1: Write failing tests** for expand/collapse, menu actions calling the handlers, delete disabled for used items and parents with children, and keyboard operation of the menu.
- [ ] **Step 2: Run** the new test file. Expected: FAIL.
- [ ] **Step 3: Implement** with Mantine `Menu`, `Collapse`/native `details`.
- [ ] **Step 4: Run.** Expected: PASS.
- [ ] **Step 5: Commit** `feat: collapsible catalog tree`.

### Task 5: Targets with context and one save bar (D)

**Files:**
- Modify: `frontend/src/platform/indicators/IndicatorTargets.tsx`, test, locale `indicators.targets.*`.

**Interfaces:**
- Consumes: `useEvolution(dashboardKey)` (value today) and `useTargets`, `useSetTarget`.
- Produces: table columns Indicator (with direction under the name), Today (only when the selected year is the current one, otherwise "—"), Target, Progress bar and short text ("falta 1", "cumplida", "sin meta"). Edited rows are highlighted; one bar "N metas modificadas: Descartar / Guardar metas" saves all changed ones with `change.set` in order and reports each failure by indicator name without losing the other edits. Unit handling stays as `toInput`/`fromInput`.

- [ ] **Step 1: Write failing tests**: current value shown for the current year and hidden for another; progress text for higher-is-better and lower-is-better; two edits then one save sends two PUTs; one failing PUT keeps its edit and shows its name; clearing removes the target; invalid input leaves Save disabled.
- [ ] **Step 2: Run** `npm test -- --run src/platform/indicators/IndicatorTargets.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement.** Keep the `key` trick so a saved row resets to the server value.
- [ ] **Step 4: Run** it and the dashboards' `ParametersPage` tests (each renders `IndicatorTargets`); review snapshot diffs, update with `-u`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: targets show where each indicator stands`.

### Task 6: Explained sections and tabs (A) and Economic page

**Files:**
- Create: `frontend/src/platform/params/ParameterSection.tsx`, `ParameterTabs.tsx`, tests.
- Modify: `dashboards/economic/ParametersPage.tsx`, its test, locale `economic.parameters.*` (adds `tabs.lists|tools|targets` and a "what it is for" text per list).

**Interfaces:**
- Produces: `<ParameterSection title description count? action? children />` (icon-less heading, description in dimmed text) and `<ParameterTabs tabs={{ value, label, count? }[]} defaultValue>` which mounts a tab when first opened and keeps it mounted (like Configuración).
- Economic: tabs *Listas* (actor types and sectors as chips, categories as `CatalogTree`), *Herramientas* (table), *Metas* (`IndicatorTargets`). Each list says where it is used.

- [ ] **Step 1: Write failing tests**: tabs show counts; content of a tab is kept after switching; Economic page shows the three tabs, a used sector cannot be removed, deleting an unused category works.
- [ ] **Step 2: Run** the new and the economic tests. Expected: FAIL.
- [ ] **Step 3: Implement** both components and rewrite `ParametersPage` of Economic using them.
- [ ] **Step 4: Run**, update snapshots after review. Expected: PASS.
- [ ] **Step 5: Commit** `feat: economic parameters in explained tabs`.

### Task 7: Projects page: terms, tree, amounts (A, C, E)

**Files:**
- Modify: `dashboards/projects/ParametersPage.tsx` (terms tab, axes tab), tests, locale `projects.parameters.*`.

**Interfaces:**
- Consumes: `ParameterSection`, `ParameterTabs`, `CatalogTree`, `EditableList` chips, `platform/money/MoneyInput`.
- Behaviour: tab labels carry counts; *Gestiones* lists each term as a card (name, years, projects count) with "+ Nueva gestión" opening the form in a modal instead of an always-open empty form; yearly budgets use `MoneyInput` (miles con puntos, `$` fixed) and the placeholder "Sin cargar" for empty years; *Ejes y objetivos* is a `CatalogTree`; departments, programs and owners are chip lists.

- [ ] **Step 1: Write failing tests**: new-term form hidden until the button; budgets display `950.000.000` and save the same value as before (`amounts.ts` round trip); empty year shows "Sin cargar"; axis with objectives cannot be deleted, its objective can.
- [ ] **Step 2: Run** `npm test -- --run src/dashboards/projects/ParametersPage.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run**, review and update snapshots. Expected: PASS.
- [ ] **Step 5: Commit** `feat: projects parameters with tree and formatted amounts`.

### Task 8: Roll out to the other pages

**Files:**
- Modify: `dashboards/{complaints,procedures,social,environment,traffic}/ParametersPage.tsx` and tests, locale blocks; `procurement`, `jobs` and `budget` get only a `ParameterSection` description per block (no catalog change).

- [ ] **Step 1: Per page, update its test first**: chips with counts, a used item's delete disabled with the reason, section descriptions present.
- [ ] **Step 2: Run** each page's test file. Expected: FAIL.
- [ ] **Step 3: Implement** with the shared pieces; hierarchical catalogs (environment subcategories per category) use `CatalogTree`.
- [ ] **Step 4: Run** all `ParametersPage` tests and `tableHeaders`/`helpKeys` tests; update reviewed snapshots. Expected: PASS.
- [ ] **Step 5: Commit** `feat: parameters of the remaining dashboards`.

### Task 9: Docs, e2e and the full gate

**Files:**
- Modify: locale `guide.*` (parameters section), `CLAUDE.md` (Frontend conventions: parameters use `ParameterSection`/`ParameterTabs`, lists are chips, hierarchies are `CatalogTree`, catalogs return `uses`), `frontend/e2e` spec for economic and projects parameters (add a sector, see it as a chip with 0, remove it; a used sector's remove is disabled; set two targets and save once).
- [ ] **Step 1: Write the e2e** (Playwright) and run it alone: `npx playwright test e2e/parameters.spec.ts`. Expected: PASS against the seeded demo data.
- [ ] **Step 2: Run the whole gate**: backend `uv run pytest --cov`, `ruff check .`, `ruff format --check .`, `lint-imports`; frontend `npm test -- --run`, `npm run test:coverage` (≥ 95 % per file for the new files), `npm run lint`, `npm run build`, `npm run e2e`. Known intermittent failures (`test_a_connection_that_cannot_be_read_stops_only_its_municipality`, the login in `commitments.spec.ts`) are rerun alone and reported, not hidden.
- [ ] **Step 3: Look at every changed page** in both themes at 1440px and 390px with the dev server and the Noetinger demo (screenshots into the scratchpad); fix overflow.
- [ ] **Step 4: Commit** `docs: parameters pages in the help and CLAUDE.md`. Ask before pushing and opening the PR.
