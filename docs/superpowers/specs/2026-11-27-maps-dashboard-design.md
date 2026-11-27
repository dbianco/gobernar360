# Maps dashboard (proof of concept with Noetinger)

## Intent

A municipality's staff open a **Mapas** screen to understand a project or a problem in its territory: they pick a background, zones and official layers (vacant land, roads, water, fire risk...) and look at them together. They save what they arranged as a **view** with a private link, and they can take a **PNG** of the map. It is a context tool: it does not edit anything and it does not show the records of other dashboards (those keep their own maps).

The operator turns it on per municipality like any dashboard. Only Noetinger is configured for now.

## Goals

- A new dashboard `maps`, enabled per municipality by the operator and granted per user (VIEWER level is all it needs).
- One screen: a map and one searchable dropdown to turn backgrounds, zones and layers on and off.
- Layers come from IDECOR, are fetched the first time somebody turns them on, stored in our database and expire after 30 days.
- A *Capas* tab in Configuración shows the space the stored layers take, lets the administrator delete them and set a size limit.
- Saved views: name, state, private link, optional sharing with the municipality's members.
- PNG capture of the map as shown.

## Non-goals

- Configuring other municipalities (the layer catalogue is the same for all until there is a reason to differ; the module can be turned on elsewhere and works with their own zones and background).
- Drawing or editing on this map, public maps, PDF, printing layouts, user-made styles, time sliders.
- IDECOR's WMS raster layers, and anything that needs a key or is marked private (`omi:*`).
- Showing located records of the other dashboards.
- Refreshing layers on a schedule (they are fetched when used).

## Anti-goals

- A layer that carries personal data reaching the browser or our database. Each layer in the catalogue lists the properties kept; the rest is dropped on arrival.
- A saved view that shows something to a person without access to the Maps dashboard, or from another municipality.

## Approaches (decided with the product owner on 2026-11-27)

| Question | Chosen | Not chosen |
|---|---|---|
| Where it lives | New dashboard `maps` (reuses per-municipality enabling and per-user grants) | Platform page with its own switch (duplicates permissions) |
| Layer filling | On first use, stored with an expiry of 30 days | Scheduled refresh of everything (downloads what nobody looks at) |
| Link | Saved view in the database, owned, private by default | State in the address (long links, anybody with it sees it) |

## Design

### Dashboard module

`dashboards/maps/` with the usual `access.py`, `models.py`, `schemas.py`, routers, and `module = DashboardModule(key="maps", ...)` with no indicators and an empty summary (the overview shows nothing from it). Registered in `main.register_dashboards()`, both import-linter contracts, backend locale `dashboards.maps`, and the frontend registry (`/d/maps`, map icon, lazy `routes.tsx`). Demo data: `seed.py` enables it for Noetinger and the e2e suite uses it.

### Layer catalogue

A list in code (`dashboards/maps/catalogue.py`), one entry per layer: `key`, IDECOR layer name, Spanish title and group, geometry kind, the **allow-list of properties kept** with their Spanish labels, and how the popup reads. First catalogue, all verified to answer for Noetinger's box on 2026-11-27 (`docs/idecor/README.md` has the sources):

| Group | Layers (IDECOR name) |
|---|---|
| Urbanismo | vacant land by block (`prom_baldiom_manzana_2022`), occupation factor (`perc_edif_2022`), subdivisions in process (`expedientes`) |
| Vialidad | provincial roads (`red_vial_provincial`), regional roads (`regionales`) |
| Agua | water courses (`cursos_agua`), canal consortium (`consorcios_canaleros`), water management units (`unidades_gestion_hidrica`) |
| Emergencias | fire brigade station (`cuarteles_bbvv`), its fire risk zones (`zonas_riesgo_cuarteles`) |
| Ambiente | burned areas 2025 and 2026 (`area_quemada_2025`, `_2026`; empty in Noetinger today, the layer says so), phytosanitary prescriptions (`recetas_fitosanitarias_2025`) |
| Salud y educación | the existing `health` and `schools` reference layers |

Dropped on arrival, by the allow-list: producers' names and tax data (`razon_social` in subdivisions and prescriptions), contact data of businesses. `health` and `schools` stay as they are (imported by `import-idecor`, no expiry) and are offered in the same list.

### Fetching and storage

- Tenant tables with RLS (`enable_tenant_rls`):
  - `map_layers`: `municipality_id`, `layer`, `status` (`loading`, `ready`, `failed`), `fetched_at`, `expires_at` (+30 days), `last_used_at`, `feature_count`, `bytes`, `error`.
  - `map_layer_features`: `municipality_id`, `layer`, `source_id`, `properties` (JSONB, allow-listed), `geometry` (PostGIS, EPSG:4326).
- `POST /api/dashboards/maps/layers/{key}/load` (VIEWER): if the layer is `ready` and not expired, touches `last_used_at` and answers; otherwise starts the fetch and answers `loading`. The area asked for is the municipality's official urban radius box widened by a margin (the radius zone from task 21), or, without one, the box of its zones; without either, the request fails with a clear error. One fetch per layer and municipality at a time (advisory lock).
- Fetching reuses `platform/geo/idecor.py` (`Wfs`, retries, metric CRS, box filtering) with a new method for any catalogue layer; coordinates are stored in 4326 with PostGIS. A failed fetch keeps the previous copy and marks the layer `failed` with a reason; the map still shows the older copy with a notice.
- `GET /api/dashboards/maps/layers` lists the catalogue with each layer's state for the municipality; `GET .../layers/{key}/features?bbox=` returns GeoJSON from the database (capped like `reference_router.MAX_FEATURES`, `truncated` flag).
- Expired layers are refetched on next use. `gobernar360 purge-map-layers` (run on a schedule) deletes layers expired for more than 30 days.
- The client polls the layer's state while it is `loading` and draws when `ready`.

### Space and limits (Configuración > Capas)

- New tab `layers` in `ALL_TABS`, shown to the municipality's own administrators when the Maps dashboard is enabled. It shows total bytes used, and per layer: title, features, size, fetched, expires, last used, a delete button, plus "delete all".
- `municipality_settings.map_cache_limit_mb` (null = no limit), saved by `PUT /api/admin/settings/map-layers`, apart from the rest of Configuración. When a fetch would exceed it, the layers least recently used are deleted until it fits; a layer bigger than the limit alone is refused (`map_layer_too_large`) and the user is told.
- `bytes` is computed when the layer is stored (`pg_column_size` of properties and geometry).

### The screen

- The map takes the municipality's background and fits its zones (existing components in `platform/geo`: background layer, zones map, layer drawing with `textContent`, lazy loaded).
- One dropdown, searchable (accent-insensitive like the rest of the app), listing three groups: *Mapas de fondo* (one at a time; only those the municipality can use, i.e. without a provider key or with its key set), *Zonas* (current ones; several) and *Capas* (the catalogue; several). Chosen zones and layers show as chips that remove them, and a layer shows loading, failed or "sin elementos en la zona".
- Clicking a feature opens a popup with its allowed properties; the layer's attribution and source are shown on the map.

### Saved views

- Tenant table `map_views`: `owner_id` (user), `name`, `state` (JSONB: version, background key, zone ids, layer keys, center, zoom), `shared` (bool), audit columns.
- Routes under `/api/dashboards/maps/views` (VIEWER): list the member's own and the shared ones, create, rename, change `shared`, delete (owner only; an administrator may delete shared ones). A view that the caller may not see is 404, as for commitments.
- On write, zone ids go through `tenant_crud.resolve()`; layer and background keys are validated against the catalogue. On open, a zone or layer that no longer exists is skipped and the screen says so.
- The link is `/d/maps/v/<id>`. Whoever has no grant on Maps gets the app's normal no-access screen; a member of another municipality, or without the view being theirs or shared, gets "no se encontró". The receiver's active municipality decides which municipality it is looked up in.

### PNG capture

A button on the screen makes a PNG of the visible map with the attribution, the municipality's name, the view's name if any, and the date, and downloads it. Tile layers are created with `crossOrigin: 'anonymous'`. If a background does not allow it (browser refuses to export), the button says so and offers the capture with the background left out. The library is the builder's choice (one that draws Leaflet tiles and vectors to a canvas), added with its licence checked.

### Help and docs

Update the *Ayuda* page (`guide.sections.maps` for the screen, saved views and capture; the Configuración tab text), `CLAUDE.md`, `README.md` and `docs/idecor/README.md` (the catalogue and the 30-day cache, replacing the note that CONAE tiles are not cached), per the rule that a change in usage updates the guide.

## Testing

Backend: catalogue allow-lists (a test searches stored properties for names and contact data), expiry and refetch with a fake `Source`, failure keeps the old copy, limit eviction and refusal, locking against double fetch, tenant isolation of layers and views, view visibility (owner, shared, other member, other municipality, no grant), RLS tables listed. Frontend: dropdown search and groups, layers states, views save/open/share, capture button with a failing export, the Capas tab (size, delete, limit), snapshots. e2e: operator enables Maps; Noetinger member opens it, turns on a layer (served from a fake `Source` in the e2e API), saves a view and opens its link as another member and as one without access.

## Left to the builder

Names of routes and columns not given here, the migration number (next is 0025), the capture library, whether the fetch runs in a background task or a worker thread (it must not hold the request longer than the proxy allows and must set the tenant itself), popup text, colours of layers (use the dataviz rules for categorical colours), and the margin around the radius.

## My calls (to check)

- The catalogue is global for the proof of concept; per-municipality catalogues come later.
- Layers are copied per municipality (isolation and per-municipality size), even though IDECOR's data is public.
- `health` and `schools` stay imported and without expiry.
- Expired copies are kept 30 more days as a fallback if IDECOR fails.
- Eviction order is least recently used; a layer above the limit is refused rather than stored.
- Only the municipality's own administrators see the *Capas* tab (not the operator).
- A shared link is found in the receiver's active municipality.
