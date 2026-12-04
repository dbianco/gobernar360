# Task 12: Open-data catalogue - DONE

## Task description

The national guide for provinces and localities and the *Estado Abierto* programme ask local
governments to publish open data with metadata a portal can read. The platform already has a
public page, reports and indicators (task 05); this adds a catalogue on top of them:

- **Choosing what to publish.** The administrator chooses which datasets to publish. Datasets are
  defined by the platform (what a dashboard declares it can offer), always aggregated or copied
  from an official source, never records of people, never free text.
- **Public catalogue.** `/p/<address>/datos` lists each dataset with description, update date,
  licence and downloads: CSV and JSON always, and an API description for some.
- **Catalogue file.** `GET /api/public/<address>/data.json` in the national metadata profile, so
  that the national portal can harvest it.
- **Real update dates.** `modified` and `dataModified` come from the data, not from the day the
  page was opened or the copy made.
- **Time series.** The monthly indicator history in the profile's extension (`time_index`).
- **Publication rules of task 05.** Nothing goes out that `publication.names_a_person` would flag;
  small counts are masked.

**Second part, managing the data** (asked for on 2026-12-04, built the same day):

- A member with permission uploads and manages the open data: creates datasets, uploads their files
  as new versions, and changes their public name, definition, source and the date of the data.
- The switch to show a dataset or not in the public portal stays.
- The public sees a log of changes of each dataset: version number, date of publication and the
  person who made the change. CSV and JSON are downloaded as before.

What was decided is in `docs/superpowers/specs/2026-12-04-open-data-catalogue-design.md`; what is
known of the profile, in `docs/standards/cordoba.md` and `docs/standards/schemas/ar-metadata-profile`.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`,
`uv run gobernar360 import-idecor noetinger --layers health,schools --from-dir ../docs/idecor/samples`,
API and web app running.

Automated, all must pass:

- `cd backend && uv run pytest` — includes tests for: a free-text column cannot be declared and no
  dataset on offer has one; the catalogue file validates against the profile's schemas; the
  vocabularies are the profile's; small counts and names of the registry are out of the files; the
  date of a dataset moves only with its data; withdrawing takes effect at once; downloads are rate
  limited with the page; the public role reads only the copies; each municipality has its own.
  Of the second part: every route needs the permission; a new file, or a corrected name, is a
  version with its author, and what the platform does by itself has none; a hidden dataset makes
  none; small counts and names of the registry are out of the old files too; a column of numbers is
  read one single way; columns that look personal need somebody to say they may be published.
- `cd backend && uv run ruff check . && uv run lint-imports`
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e`

By hand, as `admin@noetinger.test`:

1. Publish an indicator in Página pública. In Datos abiertos, save the catalogue with a contact
   email and show the indicator history and the schools.
2. In a private window open `http://localhost:5173/p/noetinger/datos` and download both.
3. Validate `http://localhost:5173/api/public/noetinger/data.json` with `pydatajson` (see README,
   *Open-data catalogue*) and the CSV of the history with `series-tiempo-ar`.
4. Hide one dataset and reload the private window: it is gone, and its file answers 404.
5. As `carga@noetinger.test`, in Datos abiertos, create a dataset and upload a spreadsheet saved as
   CSV. Upload it again with one row more, and then change its public name. In the private window,
   its history has three versions with their dates and Carla's name, and the first file is still
   there.

## Other notes

- Requires tasks 02 (indicator snapshots) and 05 (public page). Offers the facilities of task 21.
- The Province runs CKAN and has no `data.json`: this catalogue is for the national portal and for
  people. Whether the Province takes it is a question for its Secretaría de Gobierno Abierto.
- Confirmed by the product owner on 2026-12-04: IDECOR's facilities are republished under the
  municipality's licence, citing IDECOR; and a text that matches somebody of the people registry is
  left empty even when its source already publishes it.
- Out of scope: budget by area (11), the four transparencia activa datasets (30; they can be
  uploaded as files meanwhile), reading Excel files directly, giving the permission from the users'
  CSV import, time series made from an uploaded file, a filtered or paginated data API, the `spatial` field (the official codes of municipalities are not here yet).
