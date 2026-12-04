# Task 30: Assisted *transparencia activa* (the province's four datasets)

Priority: **high once task 12 exists**; small.
Read first: `docs/standards/cordoba.md` §3 (the province's open-data portal and the four datasets) and
§1 (the national metadata profile), the "Monthly reports and the public page" part of `CLAUDE.md`
(`publication.py`, `names_a_person`) and task 12 of `docs/tasks/todo.md`.

## Task description

The Province of Córdoba invites municipalities and communes, voluntarily, to publish four datasets on
its open-data portal (commitment 3 of its open-government plan): **staff list**, **salary scale**,
**budget ordinance** and **tariff ordinance**. Noetinger published them by hand in August 2025
(nothing has been added since). This task makes the platform produce and keep them up to date from data
it holds, in the province's template, so the municipality publishes in minutes instead of rebuilding
four files each time.

1. **Salary scale.** Generated from a table the municipality keeps in the platform (position, category,
   basic salary), with a **new dated version** whenever it changes (for example `jul-25`), as CSV and
   XLSX with the template's columns (`denominacion_cargo`, `categoria`, `salario_basico`), numbers as
   numbers.
2. **Staff list.** The template's columns are `apellido`, `nombre`, `nivel_jerarquico`, `cargo`,
   `funciones`, `dependencia_jerarquica`, `fecha_inicio`, `fecha_fin`. By default the platform
   publishes **position, category and basic salary only**; the names are published only with an
   explicit decision of the municipality, recorded with who decided and when.
3. **Ordinances.** The municipality attaches the approved budget and tariff ordinances (the PDF, one
   per year) or links to them; the platform lists them with their year and keeps previous years.
4. **Catalogue entry.** The four appear in the open-data catalogue (task 12) as datasets with the
   national profile's fields (title, description, publisher, `issued`, `modified`, `accrualPeriodicity`
   = `eventual`, theme `GOVE`, licence, distributions in CSV and XLSX), validated against
   `docs/standards/schemas/ar-metadata-profile/`.
5. **Hand-over to the province.** Download of the files and of the catalogue so the municipality (or
   the province, harvesting) can use them; the exact way is open (below).

## Design notes (decisions already taken)

- **Publishing is a decision, not a side effect:** nothing goes out until the administrator publishes
  each dataset; unpublishing removes it from the catalogue.
- **The staff list is personal data of officials.** The province publishes it by municipality, but this
  platform's default is the conservative one; a test searches the default output for names.
- **Reuse the publication rules** (`publication.names_a_person`, masked small counts where there are
  counts); the salary scale has no counts, so it only needs the free-text check on descriptions.
- **Where the data lives:** the salary scale and staff table are new tables of the platform (a small
  module or part of the open-data module of task 12); do not put them in an existing dashboard.
- **Numbers as numbers:** the template published by the province has `salario_basico` as text with a
  decimal comma; ours exports a number with a point and says so in the dataset's description.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`.

Automated, all must pass:

- `cd backend && uv run pytest` — includes tests for: the salary scale export has exactly the
  template's columns and numeric salaries; a change creates a new dated version and keeps the old;
  the staff list without the decision to publish names has no `apellido` or `nombre` values (a test
  searches the output); the catalogue entries validate against the national profile schemas; an
  unpublished dataset is absent from the catalogue and its downloads return 404; municipality B
  cannot read or publish A's data; downloads are rate-limited like the public page.
- `cd backend && uv run pytest --cov` ≥ 95 % per file, `uv run ruff check . && uv run lint-imports`.
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e`.

By hand, as `admin@noetinger.test`: load a salary scale, publish it, download the CSV and compare it
with the file Noetinger has on the provincial portal (same columns, same positions); open the
catalogue signed out and validate it.

Pass: every command is green and the CSV can replace the one on the portal.

## Other notes

- **Open:** how the province takes new versions (by hand on its CKAN, or by harvesting a catalogue).
  Ask its Secretaría de Gobierno Abierto, and ask for its *Protocolo y Manual de Apertura de Datos* and
  the *Perfil de Datos del Gobierno de Córdoba*, which are the provincial standard and were not found
  online.
- Noetinger's provincial record is at `datosgestionabierta.cba.gov.ar/dataset/noetinger` (saved copy in
  `docs/standards/cordoba-evidence/noetinger-package.json`).
- Out of scope: pushing to the provincial CKAN through its API (needs the province's credentials),
  any other of the 43 municipal datasets, payroll beyond the scale.
