# Task 12: Open data catalogue

Priority: **high**.
Read first: `docs/standards/cordoba.md` §1 (the national metadata profile, verified) and §3 (the
province's portal and the four *transparencia activa* datasets), `docs/standards/README.md` §3, the JSON
schemas in `docs/standards/schemas/ar-metadata-profile/`, `docs/tasks/05-monthly-report-and-public-page.md`
and the "Monthly reports and the public page" part of `CLAUDE.md` (`publication.py`,
`public_session()`, `names_a_person`).

## Task description

The national guide for provinces and localities and the *Estado Abierto* programme ask local
governments to publish open data with metadata a portal can read. A municipality that does gets
visibility and can be harvested by the national portal. The platform already publishes a page, reports
and indicators (task 05); this task adds an **open-data catalogue** on top of it.

1. **Choosing what to publish.** The administrator chooses which datasets to publish. Datasets are
   defined by the platform (what a dashboard declares it can offer), always **aggregated**, never
   records of people, never free text.
2. **Public catalogue.** A public page lists each dataset with description, update date, licence and the
   downloads, in CSV (always) and JSON; a dataset may also offer an API description.
3. **Catalogue file.** `GET /api/public/<municipality>/data.json` serves the catalogue in the
   **Perfil de Aplicación Nacional de Metadatos para Datos Abiertos** so the national portal can
   harvest it: catalogue, datasets (title, description, publisher, `issued`, `modified`,
   `accrualPeriodicity`, `superTheme`, `theme`, `keyword`, `temporal`, `license`) and distributions
   (`downloadURL`, `accessURL`, `format`, `type`, and `field` for tabular ones).
4. **Update dates are real.** Each dataset says when it last changed (`modified`, `dataModified`), taken
   from the data, not from the day the page was opened.
5. **Time series.** The monthly indicator history (`indicator_snapshots`, task 02) is offered as a time
   series in the profile's extension (first column a time index with `specialType: time_index`),
   readable by the national time-series API.
6. **Reuse of publication rules.** Nothing goes out that `publication.names_a_person` would flag;
   counts below the threshold are masked as in task 05.

## Design notes (decisions already taken)

- **Public routes use `core.db.public_session()`** (read-only role, no tenant) and read from public
  copy tables (`enable_public_copy_rls`), exactly like `public_dashboards` and `public_reports`;
  never the normal `get_db` or `Context`. Publishing copies the dataset at that moment; changing the
  data refreshes the copy through `publication.refresh_*` as the other publications do.
- **Perfil nacional, not the regional one.** Required fields: catalogue `title`, `description`,
  `publisher.name`, `publisher.mbox`, `dataset`, `superThemeTaxonomy`; dataset `identifier`, `title`,
  `description`, `publisher.name`, `distribution`, `superTheme`, `issued`, `accrualPeriodicity`;
  distribution `identifier`, `title`, `downloadURL`, `accessURL`, `issued`. Field names are lowercase
  letters, digits and `_`; distribution identifiers a-z, digits, `_`, `-`, `.`; a CSV is UTF-8 with
  `,` as separator and `.` as the decimal mark. Validate with the schemas saved in
  `docs/standards/schemas/ar-metadata-profile/` (a test) and, by hand, with `pydatajson`.
- **Licence:** Creative Commons Attribution 4.0 by default (what the national guide recommends); the
  municipality may choose another from opendefinition.org.
- **Themes** come from the national 13-theme taxonomy (`GOVE`, `ECON`, `REGI`, `TRAN`...) and
  periodicities use the profile's vocabulary (`R/P1M`, `R/P1Y`, `eventual`...).
- **Rate limit** downloads like the public page (`PUBLIC_RATE_LIMIT_PER_MINUTE`).
- **The catalogue module lives in `platform`** (like `publication.py`), reaching dashboards only through
  the registry: a dashboard may declare `datasets` (name, description, columns, query) so the platform
  stays free of dashboards' code.
- The province runs CKAN and has no `data.json`: the catalogue is for the national portal and for
  people; whether the province takes it is a question for its Secretaría de Gobierno Abierto.
- First datasets worth offering: the indicator history; budget by area once task 11 exists; the four
  *transparencia activa* datasets of task 30; reference layers (facilities) already imported.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`, API and web
app running.

Automated, all must pass:

- `cd backend && uv run pytest` — includes tests for: a dataset whose columns include a free-text field
  is refused (the test fails the build, as the rule says); a catalogue with two published datasets
  validates against the national profile schemas; counts below the threshold are masked in a download;
  an unpublished dataset is absent from the catalogue and its downloads return 404; each dataset's
  `modified` equals the date of its data; the indicator history downloads as a time series with the
  index first and ordered, no missing periods; downloads are rate-limited; the public routes use only
  `public_session()` (a test as for the public page); municipality B's data never appears in A's
  catalogue; unpublishing removes the copy.
- `cd backend && uv run pytest --cov` ≥ 95 % per file, `uv run ruff check . && uv run lint-imports`.
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e`.

By hand, as `admin@noetinger.test`: publish two datasets, open the catalogue signed out, download both
files, and open `data.json` in `pydatajson` or another validator of the national profile.

Pass: every command is green and `data.json` validates.

## Other notes

- The platform does not host files beyond what it generates: downloads are produced from the data on
  request (cached), not stored uploads. File storage does not exist yet (task 16 of `todo.md`).
- Out of scope: a CKAN installation, pushing to the national or provincial portal, API keys for
  heavy users, per-record datasets, geographic files (offer them in a later step through the located
  records' contract).
