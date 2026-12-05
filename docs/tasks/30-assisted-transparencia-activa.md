# Task 30: Assisted transparencia activa - DONE

## Task description

The Province of Córdoba invites municipalities, voluntarily (commitment 3 of its open-government
plan), to publish four datasets on its portal. Noetinger did it by hand in August of 2025. The
platform makes them from data it holds, in the template of the Province, and keeps them up to date:

- **Salary scale.** From a table kept in the platform (post, category, basic salary), with a new
  dated version whenever it changes (`jul-25`). CSV and XLSX with the columns of the template
  (`denominacion_cargo`, `categoria`, `salario_basico`), numbers as numbers.
- **Staff list.** The columns of the template (`apellido`, `nombre`, `nivel_jerarquico`, `cargo`,
  `funciones`, `dependencia_jerarquica`, `fecha_inicio`, `fecha_fin`). By default only post, category
  and basic salary go out; the names, only with an explicit decision of the municipality, recorded
  with who decided it and when.
- **Ordinances.** The approved budget and tariff ordinances, a PDF per year or a link; previous years
  are kept.
- **Catalogue entry.** The four are in the catalogue of task 12 with the fields of the national
  profile, validated against `docs/standards/schemas/ar-metadata-profile`.
- **Hand-over to the Province.** A download of the files and the catalogue.

What was decided is in `docs/superpowers/specs/2026-12-04-transparencia-activa-design.md`; what is
known of the Province's template, in `docs/standards/cordoba.md`.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`, API and
web app running. The demo has three scales, seven officials and three ordinances, none shown.

Automated, all must pass:

- `cd backend && uv run pytest` — `tests/platform/test_transparency.py` includes: nothing goes out
  until each dataset is shown, and hiding it takes it out; **by default no name of an official is in
  anything anybody can read** (pages, every file, every version, `data.json`, the package); the names
  go out with the decision of an administrator and are gone, old files included, when it is taken
  back; the basic salary is a number in CSV, XLSX and JSON; the four validate against the profile;
  every route needs the permission; each municipality has its own; the public role reads no table.
- `cd backend && uv run ruff check . && uv run lint-imports`
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e`
  (`e2e/transparency.spec.ts`)

By hand, as `carga@noetinger.test`, in Datos abiertos, *Transparencia activa*:

1. *Resumen* says that the tariff ordinance of this year is missing. Show the four datasets.
2. In *Escala salarial*, make a new scale, raise it all by 10 % and save it. In a private window,
   `http://localhost:5173/p/noetinger/datos` has the new month and the earlier ones; open the XLSX
   and add up the salaries.
3. In *Ordenanzas*, attach a PDF to the year that is missing. Open it from the private window.
4. Download the staff list there: it has posts and no names. Download the package for the Province
   and read its `LEEME.txt`.
5. As `admin@noetinger.test`, in *Nómina de funcionarios*, publish the names and look at the file
   again. Stop publishing them: they are gone, from the history too.

## Other notes

- Requires task 12. The tables are the platform's, not a dashboard's.
- The content of a PDF is not checked for names: it is published as it is, and the screen says so.
- To ask the Province: whether it takes the staff list without names, and how it wants to get the
  files. The package serves for uploading them by hand meanwhile.
- Out of scope: uploading to the Province's CKAN, reading Excel files directly, the whole payroll.
