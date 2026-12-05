# Budget dashboard (Presupuesto), and loading from spreadsheets

## Intent

The municipality loads its budget by area and period, sees the execution against the plan and
publishes where the money goes. Brief: `docs/tasks/11-budget.md`. References:
`docs/standards/README.md` §4 and `docs/standards/cordoba.md`.

## What was not known, and what was done about it

| Unknown | Consequence in the design |
|---|---|
| Which classifier the municipality uses | Classifications are data, one catalogue per municipality. The load file's columns are worked out from it |
| Whether its accounts tell accrued from committed | Phases are rows (`budget_amounts.phase`), so one more needs a name in `PHASES` and in a check constraint |
| Whether its files have the month's amounts or the year to date | An option chosen for each file |
| What its columns are called | Chosen for each file, guessed from usual names, and remembered |

`docs/budget/questions-for-municipality.md` is ready to be sent.

## Structure

- `budget_classifications`: name, the **fiscal concept** it stands for (`administrative`,
  `programme`, `functional`, `object`, `economic`, `funding`, `revenue`, `other`), its level in the
  concept (purpose is `functional` 1, function is 2) and whether it is for expenses, resources or
  both. The concept is what makes a budget comparable and exportable whatever the names are.
- `budget_categories`: their entries. An area has a description in plain words, for the citizen's
  budget; a function may say its COFOG division.
- Entries are flat. A municipality with incisos and partidas has two classifications, as tabular
  fiscal data has two columns.
- **"The areas"** are the entries of the first administrative level, everywhere: summary, report
  and public page.
- `budget_budgets` (year, currency, ordinance), `budget_lines` (unique by kind and code within the
  year), `budget_line_categories` (at most one entry per classification; the database ties the
  entry to its classification), `budget_modifications` (date, signed amount, act) and
  `budget_amounts` (line, month, phase).
- The preset (`presets.py`) has the purposes and objects of the national manual written from
  general knowledge: check them against the current edition before calling them official.

**Money** is `NUMERIC(18,2)` with the budget's currency, `Decimal` in Python and a string in JSON
(also in frozen reports and published copies). Only percentages are floats, worked out last. It is
rounded only where it is drawn.

**A month holds what moved in it**, not the year to date, and may be negative (a released
commitment). Nothing can be executed in a month that has not started.

## Figures

`figures.py`. Current = approved + modifications dated up to the end of the month. Execution =
committed (or collected) to the month over current. A line is *exceeded* when it committed more
than it has. The four indicators are computed from dated records, so past months are rebuilt
(`reconstructible`). Amounts are not indicators: a target in pesos, or a comparison with last
year, would say more about prices than about management.

## Loading (`platform/imports`)

The task asked for the pipeline of task 06, which did not exist. It was built in `platform`, with
the budget as its first user, following that brief:

- A dashboard declares `ImportableEntity` in `DashboardModule.importable`: fields, options,
  `check` and examples. The platform reads the file, maps columns, keeps the result, applies and
  undoes. `tests/imports/test_pipeline.py` uses a kind of file that exists only there.
- **Nothing is written before applying.** The draft keeps the file; each choice checks it again.
- **Same rules as typed records**: `validation.validate` runs the API's own Pydantic shapes.
- **Applying checks again** under a lock and refuses when the result is not what was shown
  (`import_outdated`). It is one transaction.
- **Undo** compares each record with how the import left it and refuses if any changed or is used.
- Rows go in one statement (`audit.insert_many`), each with its audit entry. The largest file
  (10,000 rows) was measured at about 8 s to check and 12 s to apply on a 4-core machine, and one
  of 500 lines in under a second, so the request does it; the background job of task 06 is not built.
- Amounts are never guessed or rounded: `1.234` is a thousand, `1,234` is rejected.
- Matching is by the line's code. A file corrects and adds, and never deletes; an empty cell
  changes nothing. A file does not rename entries. New ones are added only by dashboard
  administrators, as when they are typed.
- Amounts to date become the month's by subtracting the months before. Correcting a month that has
  later ones loaded must bring those too, or they would silently move. When no earlier month is
  loaded, the preview says that the whole amount stays in the row's month.

## Correcting, and the history of a line

Asked for after the first version: a file may come with a comma or a dot in the wrong place.

- **One form for all the amounts** of a line (approved, and the twelve months), from *Partidas* and
  from the line's page, for editors. `PUT /lines/{id}/amounts` takes only what changed, under a lock
  and in one transaction. It replaced editing month by month.
- **Percentages are not editable.** They are a division of the amounts; one typed by hand would
  disagree with the totals, the report and the public page. The form shows them before saving.
- **Amounts are typed as people write them**, read by the rules of a file, with the reading shown
  under the field. `1.234` is a thousand there too, and that is where one sees it.
- **`budget_line_events`**: a row per line and change with who (also by name, which outlives the
  account), when, how (by hand, a file, undoing it) and the list of values before and after, as
  text. The audit log was not enough: it keeps only the new values, it is read by administrators
  alone, and one correction is several of its rows.
- **A reason** may be written when correcting amounts or a line's data. It is optional, so that
  nobody writes "x" to get past it. Modifications have their act instead, and files their name.
- The percentage's column is named after what it measures: *Comprometido (%)* for expenses,
  *Recaudado (%)* for resources, and both where they are listed together.
- Undoing a file adds to the history instead of erasing it. Files loaded before the table existed
  were added to it by its migration; what had been typed by then was not, since nobody kept what it
  replaced.
- The history is deleted with its line. The audit log keeps the deletion.

## Publishing

`DashboardModule.public_content` (`registry.PublicContent`): what a dashboard offers besides lights
and indicators, and what it builds from what was chosen. `published_items` keeps the choices and
`public_contents` the copy, written by `publication.py` like the rest.

- Three things are chosen: years, views (citizen, approved, execution) and areas. It takes one of
  each. Keys hold ids: a year deleted and loaded again, or another area with the same name, must be
  chosen again.
- **Only the chosen areas are added up.** The page says that some are missing and gives no total
  they could be worked out from; "of every $100" is then of what is published.
- Resources, lines and other classifications are not part of it.
- Every text of the copy goes through `names_anybody`; a change that would publish a person's name
  is refused (`published_personal_data`). If somebody joins the registry later with a published
  name, the next snapshot run withdraws it.
- The dashboard calls `publication.refresh_content` in the transaction of every change, so the page
  follows the budget and a correction is not left for the nightly run.
- The public rendition of a monthly report leaves out dashboards' tables, this one included, as it
  already did.

## Projects

`projects_projects` has the columns of `SubjectMixin`; the API calls it `budget_line`. A kind of
linkable record may say `funds=True` (money something can be charged to) and `subjects.resolve(...,
funds=True)` accepts only those, so Projects does not know the budget. Whoever cannot see the
budget reads "Una partida del presupuesto al que no tenés acceso" and keeps the link when editing
the rest. Only expense lines can be pointed at.

## Export

`export/package.zip` is a tabular data package: one long table (an amount per line, phase and
month) and a `datapackage.json` whose columns carry the types of the Fiscal Data Package listed in
`docs/standards/README.md`. Not validated with a tool: there was no internet, and that
specification is a draft. It is meant to be the source of the open-data dataset (12) and of the
budget ordinance (30).
