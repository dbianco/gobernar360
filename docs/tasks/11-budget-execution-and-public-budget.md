# Task 11: Budget execution and public budget

Priority: **high**. Depends on task 06 (bulk import): loading a budget by hand is not realistic.
Read first: `docs/standards/README.md` §4 (budget standards) and `docs/standards/cordoba.md` §3 (the
province's transparency portal as a model), `docs/tasks/05-monthly-report-and-public-page.md`,
`docs/tasks/06-bulk-import.md`, and the "Monthly reports and the public page", "Linkable subjects" and
"Dashboard module contract" parts of `CLAUDE.md`.

## Task description

A municipality's budget is the document residents and control bodies ask about most, and the two big
vendors of local-government software (OpenGov, ClearGov) are built around it. Today the platform has
only the budget of each project, per project. This task adds a **Presupuesto** dashboard (key to be
chosen, for example `budget`): the municipality loads its budget by area and period (planned,
committed, paid), sees the execution against the plan, and publishes where the money goes.

1. **Budget structure.** A budget is for a fiscal year and has lines with a code and a name in the
   classifications the municipality uses (by area or programme, by purpose and function, by object of
   expense, by source of funding; see design notes), for expenses and for resources.
2. **Amounts by period.** Each line has the approved amount (and its modifications over the year) and,
   per month, what was committed and what was paid; for resources, estimated and collected.
3. **Execution.** The summary shows, per area and in total, the execution percentage (committed and
   paid against approved), the evolution by month, and what is left. Headline indicators in the
   dashboard's `indicators` catalogue with targets and history like every dashboard.
4. **Load.** A budget and its monthly execution load from the municipality's own spreadsheet through
   the import pipeline of task 06 (a template per kind of file), with the usual per-row report.
5. **Public page.** The municipality's public page (task 05) shows what the administrator marks as
   published: the approved budget by area, the execution per quarter and a plain-language *presupuesto
   ciudadano* view ("de cada $100, $X van a..."). Nothing else, and no personal data.
6. **Monthly report.** The report of task 05 gains a budget table (execution by area to the month).
7. **Link to projects.** A project's budget can point at a budget line through the linkable-subject
   contract (`platform/subjects.py`), never by importing between dashboards.

## Design notes (decisions already taken)

- **No single international schema exists** (`docs/standards/README.md` §4). Use as references: the
  **Fiscal Data Package** idea of mapping each column to a fiscal concept (amount, fiscal year,
  administrative/functional/economic classification, phase) so a budget can be exported as a tabular
  package; the **COFOG** functional classification for comparisons; and the national
  *Manual de Clasificaciones Presupuestarias* (purpose and function, object of expense, economic
  character) as the model of the classifications.
- **Which classifier the municipality uses is not known.** The Constitution of Córdoba (arts. 183-184)
  gives each municipality its own Tribunal de Cuentas, so it is not the provincial one. **Ask the
  municipality before fixing the columns of the load file**, and keep the classification as data
  (a catalogue per municipality), not as fixed columns.
- **Phases are `approved`, `committed` (comprometido), `accrued` (devengado) and `paid`** if the
  municipality distinguishes them; start with approved, committed and paid, and add the rest only if
  its accounts do.
- **Figures are money:** store amounts as decimals in the smallest unit the municipality uses, with the
  currency, never floats; round only for display.
- **What is published is chosen**, per dashboard and per area, through `publication.py`; unpublishing
  removes it (`forget_dashboards` rule). Comments pass `names_a_person`.
- **Open-data and budget ordinance:** the approved budget is also a dataset for task 12 and the
  *ordenanza presupuestaria* of task 30; keep the structured budget the source of both.
- Standard dashboard contract (access, models, schemas, routers, `summary.py`, `export.py`), RLS on
  every tenant table, entry in the registry and texts, demo data in `seed.py`.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`, API and web
app running. A sample budget file with made-up figures, including deliberately broken rows, is in
`backend/tests/budget/files/`.

Automated, all must pass:

- `cd backend && uv run pytest` — includes `test_contract.py` and tests for: the sample budget loads
  and the execution percentage by area equals the one computed from the file; a row with a code that
  does not exist in the catalogue, a negative amount or a month outside the year is rejected with its
  line number; a second load of the same period updates, it does not duplicate; execution above 100 %
  is shown, not capped, and flagged; the monthly report has the budget table and a month with no
  execution says so; the public page shows only the areas marked as published and no free text (a test
  searches it); a project's budget linked to a line goes through `subjects.resolve()` and a line of
  another municipality is refused; municipality B cannot read A's budget.
- `cd backend && uv run pytest --cov` ≥ 95 % per file, `uv run ruff check . && uv run lint-imports`.
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e`, including a spec
  that loads a budget and reads its execution.

By hand, as `admin@noetinger.test`: load a sample budget, publish one area, open the public page
signed out and check the numbers against the file.

Pass: every command is green and the public page agrees with the file.

## Other notes

- **Open:** the municipality's classifier and chart of accounts, and the format in which it renders
  accounts to its Tribunal de Cuentas. Without them the load template is a guess.
- The province publishes its own budget, quarterly execution and a citizen's budget on
  `transparencia.cba.gov.ar` (administration of the province only): a model of what to show and how
  often, not a format to load.
- Out of scope: accounting (journal entries, treasury), payroll, tax collection by taxpayer, tenders
  (task 29), participatory budgeting (task 18 of `todo.md`), forecasting.
