# Task 25: Road incidents and traffic fines register - DONE

Built on 2026-12-08 as the dashboard **Tránsito** (`dashboards/traffic`, key `traffic`, migration 0041).

## What was built

- **Incidents:** day, hour if known, kind, people hurt and killed (counts), kinds of vehicle, address, reserved
  circumstances and a point on the map. The severity (with deaths, with injuries, only damage) is worked out.
- **Who sees what:** the address, the zone, the point and the circumstances are for editors and above
  (`access.sees_detail`). Viewers get the day, the hour, the kind and the counts. Searching by place is
  refused to them, and their CSV has no such columns.
- **Fines:** a count by kind of infraction and month, typed in a table or loaded from a spreadsheet
  (`imports.py`, a column per month or a row per month). Other columns of the file are not read.
- **Summary:** the year against the same days of the one before, by month, kind, vehicle and part of the day;
  breakdown by zone with a note that "Reservado" is not zero.
- **Indicators:** incidents, people hurt and people killed in the year, and the fines of the last month loaded.
  The last one has no better direction.
- **Also:** two tables in the monthly report, a line in the weekly digest, and two open datasets: incidents by year
  and kind (by month nearly every count would be hidden), and fines by month and kind.

The IPPL also ask how many vehicles were impounded and how many licences were issued. They are not here: the
brief did not ask for them. They would be two more monthly counts.

Still to do with a municipality: load a month from its own sheet and ask which fields it already keeps.

The rest of this document is the brief as it was written.

Read first: `docs/tasks/07-geographic-layer.md`, the "Geographic layer" and "Adding a dashboard" parts of
`CLAUDE.md`, `docs/ippl/analysis.md` (road-safety and urban-mobility questions) and
`docs/standards/README.md` §5.

## Task description

The IPPL on road safety and urban mobility ask 17 questions about a register of incidents and traffic
fines that the platform has no place for, and no other proposal covers it. A municipality that keeps
this in a sheet cannot see where incidents cluster or whether they fall. This task adds a dashboard
**Tránsito** (key to be chosen, for example `traffic`) with a located register and a monthly summary.

1. **Incidents.** A record has a date and time, a place (point on the map, checked by the same code as
   any located record), a kind (collision, run-over, fall, other), the number of people hurt and
   killed (counts, not names), the vehicle kinds involved (kinds, not plates) and free text for the
   circumstances (reserved: see design notes).
2. **Fines.** Counts of fines by month and by kind of infraction, loaded by hand or from the CSV of
   the fines office; no data about the offender.
3. **Map and zones.** It is a *located record* (`LocatedMixin`, `enable_location`, a `LocatedRecord`
   in the module): the map, the breakdown by zone and the zone profile come with the contract, as for
   projects and complaints.
4. **Summary and indicators.** Headline indicators (incidents of the year, people hurt, fines of the
   month) in the dashboard's `indicators` catalogue, plus `StatusStrip` and `HeadlineIndicators` as
   in the other dashboards, and a monthly report table without personal data.

## Design notes (decisions already taken)

- **No personal data by design.** Store counts and kinds, never names, plates, documents or injuries
  per person. If the municipality insists on more, that is a separate decision recorded here first
  (it would make this the first dashboard to hold data about people who are not residents).
- **Sensitive records** use `individual_level` of the geographic layer: whoever is below it never
  receives a single record's location, and counts by zone hide small figures (`suppression.py`).
  With a handful of incidents a year in a small town, suppression will hide most cells: the summary
  must say so, not show zero.
- **The free text is reserved** (as Social's `description`): returned only to editors and above, and
  left out of the CSV for viewers and of every public copy. A test looks for it in everything
  published.
- Follows the dashboard contract: `access.py`, `models.py`, `schemas.py`, `*_router.py`, `summary.py`,
  `export.py`; registered in `main.register_dashboards()`, both import-linter contracts, backend
  locale `dashboards.<key>`, frontend registry and `es-AR.json`; demo data in `seed.py`.
- Published as a dataset (task 12) only as aggregated counts.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`, API and web
app running.

Automated, all must pass:

- `cd backend && uv run pytest` — includes `test_contract.py` (audit trail, author and dates,
  references of another municipality), the geographic contract test for the new located record, and
  tests for: an incident outside the municipality's zones is accepted but unzoned and listed in the
  review list; a viewer below `individual_level` never gets a record's location or the zone of one
  record; small counts by zone are suppressed; the reserved text is absent from the viewer's
  response, the CSV for viewers and the monthly report; a test searches every public copy for the
  free text; municipality B cannot read A's incidents.
- `cd backend && uv run pytest --cov` ≥ 95 % per file, `uv run ruff check . && uv run lint-imports`.
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e`, including a spec
  that records an incident on the map and sees it in the summary.

By hand, as `admin@noetinger.test`: enable the dashboard as the operator, load a month of incidents
from a sheet of the municipality, read the map and the breakdown by zone with whoever keeps them, and
ask which fields they already record.

Pass: every command is green and the municipality recognises its own data on the map.

## Other notes

- Check first that a municipality actually keeps this register; the road-safety indices of the IPPL
  are the only source of the need so far.
- Out of scope: reading the fines office's system directly, speed cameras, traffic counts, plates or
  names of any kind.
