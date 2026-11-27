# Maps dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `maps` dashboard where a municipality's staff turn backgrounds, zones and IDECOR layers on and off, save views with private links and capture a PNG.

**Architecture:** A new dashboard module (`dashboards/maps`) over the existing geo platform (`platform/geo`). IDECOR layers are fetched on first use through `idecor.Wfs`, stored per municipality in tenant tables with a 30-day expiry, and managed from a *Capas* tab of Configuración. Saved views are a tenant table with an owner and a shared flag. The screen reuses `GeoMap`, the background layer and the zones map.

**Tech Stack:** FastAPI, SQLAlchemy, PostGIS, Alembic; React 19, Mantine, TanStack Query, Leaflet; pytest, Vitest + MSW, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-27-maps-dashboard-design.md`

## Global Constraints

- Source code, comments, tests, log and exception messages in English; UI copy only in `frontend/src/locales/es-AR.json`. Never run `npx prettier`.
- Request code **flushes, never commits**; every id received in a body goes through `tenant_crud.resolve()`; writes go through `tenant_crud.create_entity/update_entity/delete_entity`.
- New tenant tables call `enable_tenant_rls("<table>")` in the migration (next revision is `0025`); the model must match the migration (`tests/test_models_match_migrations.py`).
- Dashboards import `core`, `platform` and `registry` only; add `gobernar360.dashboards.maps` to **both** contracts of `backend/.importlinter`.
- Errors use constructors in `core/errors.py`; new codes get a text in `frontend/src/platform/errorMessage.ts`.
- Anything depending on the date takes `Today`/`Now` (`platform/clock.py`).
- Only the layer allow-list reaches the database or the browser: producers' names, tax data and contacts are never stored.
- Frontend lists have `SearchInput` and `Pager`; dates are DD/MM/YYYY (`formatDate`); confirmations use `useConfirm()`; Leaflet HTML is built with `textContent`.
- A change in usage updates `guide.*` (*Ayuda*), `CLAUDE.md`, `README.md`, `docs/idecor/README.md`.
- Commits end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Work on branch `feature/maps-dashboard`; do not push or merge without being told.

## Review Focus

- A layer whose answer has features without a geometry, or with a type other than its declared kind: skipped and counted, never a 500.
- IDECOR down or answering an XML exception during a first fetch: `failed` with a reason, the screen says so, no empty `ready` copy.
- Two users choosing the same layer at the same moment: one fetch.
- A municipality with no official radius and no zones asking for a layer: a clear error, not a request for the whole province.
- A view that references a zone retired or a layer removed from the catalogue: opens with the rest and says what was skipped.
- A cache limit of 0 or smaller than one layer: the layer is refused with `map_layer_too_large`, nothing else is deleted for it.
- A view link opened by a member of another municipality, of the same one without the Maps grant, and of the same one when it is private to somebody else: three different answers, none leaks the view's name.
- The PNG when a background taints the canvas: the button says so and offers the capture without it.

---

### Task 1: Module skeleton, registration and catalogue

**Files:**
- Create: `backend/src/gobernar360/dashboards/maps/__init__.py`, `access.py`, `catalogue.py`, `summary.py`
- Modify: `backend/src/gobernar360/main.py` (`register_dashboards`), `backend/.importlinter` (both contracts), `backend/src/gobernar360/locales/es-AR.json` (`dashboards.maps`), `backend/src/gobernar360/seed.py` (enable `maps` for Noetinger)
- Test: `backend/tests/maps/test_catalogue.py`, `backend/tests/maps/test_module.py`

**Interfaces:**
- Produces: `access.KEY = "maps"`, `access.Viewer`; `catalogue.Layer(key, idecor_name, group, kind: Literal["point","line","polygon"], properties: dict[str, PropertyRule], source_note: str)` where `PropertyRule` has `label: str` and `sources: tuple[str, ...]` (first with a value wins, as `reference_import.Layer`); `catalogue.LAYERS: tuple[Layer, ...]` (the table of the spec, `health` and `schools` flagged `reference=True` and read from `geo_reference_features`); `catalogue.find(key) -> Layer | None`; `catalogue.keep(layer: Layer, raw: dict) -> dict[str, str]` (allow-list, values trimmed to 300 characters, empty dropped); `module = DashboardModule(key="maps", name="Mapas", router, get_summary=summary.get_summary, indicators=())` with `get_summary` returning `[]`.

- [ ] **Step 1: Write the failing tests.** `test_catalogue.py`: `test_every_layer_has_group_title_and_property_labels` (keys unique; each property has a Spanish label); `test_keep_drops_everything_not_listed` (feed `razon_social`, `correo_est`, `celular_es`, `nroreceta` into the `recetas_fitosanitarias_2025` and `expedientes` and `stock` samples: none survives; the listed ones do); `test_keep_trims_and_drops_empty`. `test_module.py`: `test_maps_is_registered_and_has_no_indicators`; the existing `test_texts` check for `dashboards.maps` and the architecture test must pass.
- [ ] **Step 2: Run** `cd backend && uv run pytest tests/maps -v` → Expected: FAIL (module missing).
- [ ] **Step 3: Implement** the files above with the signatures given. The catalogue lists, per layer, only the properties named in the spec's table (vacancy: `prom_baldiom_2022`, `parcelas_edificadas`, `parcelas_baldias`, `n_parcelas`; roads: `fna`, `rst`, `hct`; subdivisions: `nro_expediente`, `desarrollista`, `etapa_vigente`, `cant_lotes`, `ingreso`; prescriptions: `estado`, `tipo_aplicacion`, `cultivo`, `tratamiento`, `posible_aplicacion`, `sup_unidad_de_uso`; fire station: `nombre`, `telefono`; and likewise for the rest, from the samples in `docs/idecor`). Register the module; enable it for Noetinger in `seed.py`.
- [ ] **Step 4: Run** `uv run pytest tests/maps tests/test_architecture.py tests/platform/test_texts.py -v` → Expected: PASS.
- [ ] **Step 5: Commit** `feat(maps): module skeleton and layer catalogue`.

### Task 2: Storage and migration

**Files:**
- Create: `backend/src/gobernar360/dashboards/maps/models.py`, `backend/migrations/versions/0025_maps.py`
- Modify: `backend/migrations/env.py` (import the models), `backend/src/gobernar360/platform/models.py` (`MunicipalitySettings.map_cache_limit_mb: int | None`)
- Test: `backend/tests/maps/test_storage.py`; existing `tests/test_models_match_migrations.py`, `tests/platform/test_tenant_isolation.py`

**Interfaces:**
- Produces (all `TenantMixin`): `MapLayer(layer: str, status: Literal["loading","ready","failed"], fetched_at, expires_at, last_used_at, feature_count: int, bytes: int, error: str)` unique `(municipality_id, layer)`; `MapLayerFeature(layer, source_id, properties: JSONB, geometry: Geometry("Geometry"))` with an index on `(municipality_id, layer)` and a GiST on `geometry`; `MapView(owner_id: Uuid FK users, name: str, state: JSONB, shared: bool)` + `AuditMixin`; `municipality_settings.map_cache_limit_mb` nullable, check `>= 0`.

- [ ] **Step 1: Write the failing tests:** `test_tables_are_isolated_between_municipalities` for the three tables (rows of one municipality invisible to the other through the API role); `test_limit_cannot_be_negative`.
- [ ] **Step 2: Run** `uv run pytest tests/maps/test_storage.py -v` → Expected: FAIL.
- [ ] **Step 3: Implement** models and migration `0025` (`enable_tenant_rls` for the three tables, `ALTER TABLE municipality_settings`). Hand-check the autogenerated diff.
- [ ] **Step 4: Run** `uv run pytest tests/maps tests/test_models_match_migrations.py tests/platform/test_tenant_isolation.py -v` → Expected: PASS.
- [ ] **Step 5: Commit** `feat(maps): tables for stored layers and saved views`.

### Task 3: Fetching and storing layers

**Files:**
- Create: `backend/src/gobernar360/dashboards/maps/layers.py`
- Modify: `backend/src/gobernar360/platform/geo/idecor.py` (`Source.layer(name, box) -> Answer`, implemented by `Wfs` and `Directory`), `backend/src/gobernar360/core/errors.py` (`map_layer_too_large`, `map_area_unknown`)
- Test: `backend/tests/maps/test_layers.py`, `backend/tests/maps/fakes.py` (a `FakeSource`)

**Interfaces:**
- Consumes: `catalogue.Layer`, `catalogue.keep`, `MapLayer`, `MapLayerFeature`, `idecor.Source`.
- Produces: `TTL = timedelta(days=30)`; `area_box(ctx) -> idecor.Box` (official radius zone boundary, else the zones' envelope, widened by 10 %; raises `map_area_unknown`); `state(ctx, layer: Layer) -> MapLayer | None`; `request(ctx, layer: Layer, now: datetime) -> MapLayer` (touches `last_used_at` when fresh, otherwise takes an advisory lock per municipality and layer, marks `loading` and returns); `fetch(municipality_id: uuid.UUID, layer: Layer, source: idecor.Source, now: datetime) -> None` (opens its own session as the owner role and sets the tenant, transforms to 4326 with PostGIS, applies `keep`, skips features without a geometry of the declared kind, stores features and `bytes` (`pg_column_size` of properties and geometry), sets `expires_at = now + TTL`; on `IdecorError` keeps the previous features and marks `failed` with the message); `make_room(ctx, incoming_bytes: int)` (deletes least recently used layers until under `map_cache_limit_mb`; refuses a layer bigger than the limit with `map_layer_too_large` before storing).

- [ ] **Step 1: Write the failing tests:** `test_first_request_loads_and_stores_allowed_properties_only`; `test_fresh_layer_is_not_fetched_again_and_last_used_moves`; `test_expired_layer_is_fetched_again` (pin `Now`); `test_failed_fetch_keeps_the_old_copy_and_says_why`; `test_failed_first_fetch_is_failed_not_ready`; `test_features_without_geometry_or_of_another_kind_are_skipped`; `test_two_requests_start_one_fetch`; `test_area_is_the_radius_widened_or_the_zones_or_an_error`; `test_limit_evicts_least_recently_used`; `test_layer_above_the_limit_is_refused_and_nothing_is_deleted`; `test_limit_zero_refuses_everything`; `test_stored_properties_never_contain_personal_fields` (search every catalogue layer's sample for `razon_social`, emails and phones).
- [ ] **Step 2: Run** `uv run pytest tests/maps/test_layers.py -v` → Expected: FAIL.
- [ ] **Step 3: Implement** as above. The area asks `Wfs` with the box; `Wfs.layer` is `_get(name, BBOX=...)` with the existing retries. Samples for the fake come from `docs/idecor/samples` and new small fixtures under `backend/tests/maps/samples/`.
- [ ] **Step 4: Run** `uv run pytest tests/maps tests/platform/geo -v` → Expected: PASS.
- [ ] **Step 5: Commit** `feat(maps): fetch IDECOR layers on first use with a 30-day expiry`.

### Task 4: Layers routes

**Files:**
- Create: `backend/src/gobernar360/dashboards/maps/layers_router.py`
- Modify: `backend/src/gobernar360/dashboards/maps/__init__.py` (include router), `backend/src/gobernar360/core/config.py` (`IDECOR_MODE` = `live` or `fake`, like `CIDI_MODE`; `fake` reads `backend/tests/maps/samples` for e2e)
- Test: `backend/tests/maps/test_layers_router.py`

**Interfaces:**
- Consumes: `layers.request`, `layers.state`, catalogue, `ReferenceFeature`.
- Produces under `/api/dashboards/maps`: `GET /layers -> list[LayerStateOut]` (`key`, `title`, `group`, `kind`, `status: "not_loaded"|"loading"|"ready"|"failed"`, `stale: bool`, `fetched_at`, `error`, `feature_count`); `POST /layers/{key}/load -> LayerStateOut` (202 when loading, starts `layers.fetch` as a `BackgroundTasks` job); `GET /layers/{key}/features?bbox=west,south,east,north -> {features: [{id, properties, geometry}], truncated: bool}` (cap 1000; `health`/`schools` served from `geo_reference_features`); `GET /backgrounds -> list[BackgroundOut]` (the backgrounds the municipality can use: those without a provider, and those whose provider key it has set; the satellite only with its layer; from `geo/backgrounds.py` and `municipality_settings`); all `Viewer`.

- [ ] **Step 1: Write the failing tests:** `test_backgrounds_offered_are_those_usable_without_or_with_the_key`; `test_catalogue_is_listed_with_states`; `test_load_starts_and_then_features_are_served`; `test_unknown_layer_is_404`; `test_features_are_capped_and_flagged`; `test_stale_copy_is_served_with_stale_true`; `test_health_and_schools_are_listed_and_served`; `test_requires_grant_on_maps` (no grant 403, viewer 200); `test_layers_of_other_municipality_are_not_seen`.
- [ ] **Step 2: Run** `uv run pytest tests/maps/test_layers_router.py -v` → Expected: FAIL.
- [ ] **Step 3: Implement** the router; the `Source` comes from a `get_idecor_source` dependency so tests put `FakeSource` behind it.
- [ ] **Step 4: Run** `uv run pytest tests/maps -v` → Expected: PASS.
- [ ] **Step 5: Commit** `feat(maps): layers routes`.

### Task 5: Space management and purge

**Files:**
- Create: `backend/src/gobernar360/dashboards/maps/cache_router.py`, `backend/src/gobernar360/dashboards/maps/purge.py`
- Modify: `backend/src/gobernar360/dashboards/maps/__init__.py`, `backend/src/gobernar360/cli.py` (`purge-map-layers`), `backend/src/gobernar360/platform/settings_router.py` (`PUT /settings/map-layers` with `map_cache_limit_mb`; `SettingsOut.map_cache_limit_mb`)
- Test: `backend/tests/maps/test_cache_router.py`, `backend/tests/maps/test_purge.py`

**Interfaces:**
- Produces: `GET /api/dashboards/maps/cache -> {total_bytes, limit_mb, layers: [{key, title, feature_count, bytes, fetched_at, expires_at, last_used_at, status}]}` (`Admin`); `DELETE /api/dashboards/maps/cache/{key}` and `DELETE /api/dashboards/maps/cache` (`Admin`, 204, audit-logged); `purge.run(db, now) -> int` deleting layers expired for more than 30 days; `PUT /api/admin/settings/map-layers {map_cache_limit_mb: int | None}` (`SettingsContext`, `0 ≤ value ≤ 100000`).

- [ ] **Step 1: Write the failing tests:** `test_cache_reports_bytes_per_layer_and_total`; `test_admin_deletes_one_layer_and_all`; `test_viewer_cannot_read_or_delete_cache`; `test_limit_is_saved_and_cleared_with_null`; `test_purge_deletes_only_layers_expired_over_30_days`; `test_cache_never_lists_other_municipality`.
- [ ] **Step 2: Run** `uv run pytest tests/maps/test_cache_router.py tests/maps/test_purge.py -v` → Expected: FAIL.
- [ ] **Step 3: Implement.** The settings route is separate from `PUT .../settings` like the map settings.
- [ ] **Step 4: Run** `uv run pytest tests/maps tests/platform/test_settings.py -v` → Expected: PASS.
- [ ] **Step 5: Commit** `feat(maps): space used by stored layers, limit, deletion and purge`.

### Task 6: Saved views routes

**Files:**
- Create: `backend/src/gobernar360/dashboards/maps/views_router.py`, `backend/src/gobernar360/dashboards/maps/schemas.py`
- Modify: `backend/src/gobernar360/dashboards/maps/__init__.py`
- Test: `backend/tests/maps/test_views.py`

**Interfaces:**
- Produces: `ViewState(version: Literal[1], background: str | None, zone_ids: list[uuid.UUID], layers: list[str], center: tuple[float, float], zoom: int)`; under `/api/dashboards/maps/views` (`Viewer`): `GET ""` (own and shared, newest first), `POST ""`, `GET /{id}` (`ViewOut` with `skipped: {zones: int, layers: int}` for what no longer exists), `PATCH /{id}` (name, shared; owner only), `DELETE /{id}` (owner, or a municipality administrator for a shared one).
- Consumes: `tenant_crud.resolve` for zones, `catalogue.find` and `backgrounds.find` for keys.

- [ ] **Step 1: Write the failing tests:** `test_owner_creates_lists_and_opens`; `test_private_view_is_404_for_another_member`; `test_shared_view_is_visible_to_members_with_the_grant`; `test_member_without_maps_grant_gets_403`; `test_other_municipality_gets_404`; `test_zone_of_another_municipality_is_rejected_on_write`; `test_unknown_layer_or_background_is_rejected_on_write`; `test_retired_zone_or_removed_layer_is_skipped_with_counts_on_open`; `test_admin_deletes_shared_but_not_private`; `test_view_name_is_not_in_any_404_body`; the contract checks of `tests/contract.py` (audit, author, dates).
- [ ] **Step 2: Run** `uv run pytest tests/maps/test_views.py -v` → Expected: FAIL.
- [ ] **Step 3: Implement** with `ViewState` validated by Pydantic and stored as JSONB.
- [ ] **Step 4: Run** `uv run pytest tests/maps -v && uv run ruff check . && uv run lint-imports` → Expected: PASS.
- [ ] **Step 5: Commit** `feat(maps): saved views with owner and sharing`.

### Task 7: The screen

**Files:**
- Create: `frontend/src/dashboards/maps/{routes.tsx,api.ts,types.ts,MapsPage.tsx,MapPicker.tsx,LayerOverlay.tsx,MapsPage.test.tsx,MapPicker.test.tsx}`
- Modify: `frontend/src/dashboards/registry.ts` (entry `maps`, `IconMap`, `labelKey: 'maps.title'`, `basePath: '/d/maps'`), `frontend/src/locales/es-AR.json` (`maps.*`, `overview` untouched), `frontend/src/platform/errorMessage.ts`, `frontend/src/test/server.ts` (default handler for `GET */dashboards/maps/layers` → `[]`)
- Test: the two test files above

**Interfaces:**
- Produces: `api.ts` hooks `useLayerStates()`, `useLoadLayer()`, `useLayerFeatures(key, bbox)` (polls `useLayerStates` every 2 s while any chosen layer is `loading`); `MapPicker` — Mantine `Combobox` with search, three groups (*Mapas de fondo*, *Zonas*, *Capas*), props `{ backgrounds, zones, layers, value: MapSelection, onChange }`; `MapSelection = { background: string | null; zoneIds: string[]; layers: string[] }`; `LayerOverlay({ layer, bbox })` draws a layer's GeoJSON with colours from a fixed categorical order (validate with the dataviz script) and `textContent` popups.
- Consumes: `GeoMap`, `BackgroundLayer`/`useMapBackground`, `useZones`, `ZonesMap` from `platform/geo`.

- [ ] **Step 1: Write the failing tests:** `MapPicker.test.tsx`: `typing filters across groups ignoring accents`; `a background replaces the previous one while zones and layers add chips`; `removing a chip turns it off`. `MapsPage.test.tsx`: `shows the municipality background and zones`; `choosing a layer asks the server to load it and shows its loading, failed and empty states`; `the stale notice appears when the copy is old`. Each ends with the screen snapshot.
- [ ] **Step 2: Run** `cd frontend && npm test -- --run src/dashboards/maps` → Expected: FAIL.
- [ ] **Step 3: Implement.** Backgrounds offered come from `GET /api/dashboards/maps/backgrounds`, built in Task 4.
- [ ] **Step 4: Run** `npm test -- --run src/dashboards/maps && npm run lint && npm run build` → Expected: PASS.
- [ ] **Step 5: Commit** `feat(maps): the maps screen`.

### Task 8: Saved views in the screen

**Files:**
- Create: `frontend/src/dashboards/maps/{ViewsMenu.tsx,SaveViewForm.tsx,ViewPage.tsx,ViewsMenu.test.tsx,ViewPage.test.tsx}`
- Modify: `frontend/src/dashboards/maps/{routes.tsx,api.ts,MapsPage.tsx}`, `frontend/src/locales/es-AR.json`

**Interfaces:**
- Produces: route `v/:id` renders `MapsPage` with the view's state applied and a notice when `skipped` is non-zero; `useViews()`, `useSaveView()`, `useUpdateView()`, `useDeleteView()`; the save form takes a name and a *Compartir con el municipio* switch; "Copiar link" copies `${location.origin}/d/maps/v/<id>`.

- [ ] **Step 1: Write the failing tests:** `saving captures background, zones, layers, centre and zoom`; `opening a link applies the state and notes what was skipped`; `a view that is not found says so without a name`; `only the owner sees rename, share and delete`; `copy link copies the address`.
- [ ] **Step 2: Run** `npm test -- --run src/dashboards/maps` → Expected: FAIL.
- [ ] **Step 3: Implement.** Map centre and zoom are read from Leaflet through `useLeafletMap` on save, and applied with `setView` on open.
- [ ] **Step 4: Run** `npm test -- --run src/dashboards/maps && npm run lint && npm run build` → Expected: PASS.
- [ ] **Step 5: Commit** `feat(maps): saved views and their link`.

### Task 9: PNG capture

**Files:**
- Create: `frontend/src/dashboards/maps/{capture.ts,CaptureButton.tsx,capture.test.ts,CaptureButton.test.tsx}`
- Modify: `frontend/package.json` (the capture library, licence noted in the commit), tile layers of `platform/geo/GeoMap.tsx` get `crossOrigin: 'anonymous'`

**Interfaces:**
- Produces: `capture(map: L.Map, options: { title: string; municipality: string; date: Date; withBackground: boolean }): Promise<Blob>` (the visible map with the attributions, the municipality, the view's name and the date); `CaptureButton` downloads `mapa-<municipality>-<yyyy-mm-dd>.png`; when `capture` rejects with a tainted-canvas error the button shows `maps.capture.blocked` and offers the capture without background.

- [ ] **Step 1: Write the failing tests:** `capture draws title municipality date and attribution` (canvas mocked); `a tainted canvas offers the capture without background`; `the file name has municipality and date`.
- [ ] **Step 2: Run** `npm test -- --run src/dashboards/maps/capture` → Expected: FAIL.
- [ ] **Step 3: Implement** with the chosen library; check by hand in the browser that OSM and the CONAE satellite export.
- [ ] **Step 4: Run** `npm test -- --run && npm run lint && npm run build` → Expected: PASS.
- [ ] **Step 5: Commit** `feat(maps): PNG capture`.

### Task 10: Capas tab in Configuración

**Files:**
- Create: `frontend/src/platform/settings/LayersCacheForm.tsx`, `LayersCacheForm.test.tsx`
- Modify: `frontend/src/platform/settings/SettingsPage.tsx` (`ALL_TABS` gains `'layers'`, shown when `own` and the Maps dashboard is enabled for the member), `frontend/src/platform/settings/api.ts` (or the file the settings hooks live in), `frontend/src/locales/es-AR.json` (`settings.tabs.layers`, `settings.layers.*`), `SettingsPage.test.tsx`, `CLAUDE.md` (tabs paragraph)

**Interfaces:**
- Consumes: `GET/DELETE /dashboards/maps/cache`, `PUT /admin/settings/map-layers`.
- Produces: the tab shows total size (MB, one decimal), a table per layer with `SearchInput`/`Pager` once over 10, delete per layer and *Borrar todo* via `useConfirm`, and the limit field with its save button.

- [ ] **Step 1: Write the failing tests:** `shows total and per-layer size`; `deleting one layer asks to confirm and refreshes`; `delete all`; `saving and clearing the limit`; `the tab is absent for the operator and when Maps is not enabled`.
- [ ] **Step 2: Run** `npm test -- --run src/platform/settings` → Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test -- --run && npm run lint && npm run build` → Expected: PASS.
- [ ] **Step 5: Commit** `feat(maps): Capas tab with space, deletion and limit`.

### Task 11: Demo data, e2e, help and docs

**Files:**
- Create: `frontend/e2e/maps.spec.ts`
- Modify: `backend/src/gobernar360/seed.py`, `frontend/playwright.config.ts` (API with `GOBERNAR360_IDECOR_MODE=fake`), `frontend/src/locales/es-AR.json` (`guide.sections.maps`), `frontend/src/platform/HelpPage.tsx` and its test, `CLAUDE.md`, `README.md`, `docs/idecor/README.md`, `docs/tasks/todo.md`

- [ ] **Step 1: Write the failing e2e:** the operator enables Mapas for Noetinger; a member opens it, picks *Vacantes por manzana* from the dropdown, sees it drawn, saves a private view and shares it; a second member opens the link; a member without the Maps grant does not see the menu entry and gets the no-access screen at the link; the administrator sees the layer in Configuración > Capas, deletes it and the next open fetches it again; the capture button downloads a PNG.
- [ ] **Step 2: Run** `cd frontend && npm run e2e -- e2e/maps.spec.ts` → Expected: FAIL.
- [ ] **Step 3: Implement** the pieces the spec needs (seed with a second member and the grants, fake source samples, help section, docs).
- [ ] **Step 4: Run the whole suites:** `cd backend && uv run pytest && uv run ruff check . && uv run lint-imports`; `cd ../frontend && npm test -- --run && npm run lint && npm run build && npm run e2e` → Expected: all PASS.
- [ ] **Step 5: Commit** `feat(maps): demo data, e2e, help page and docs`.
