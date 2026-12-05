# Task 11: Budget execution and public budget - DONE

Built on 2026-12-04. Design: `docs/superpowers/specs/2026-12-04-budget-dashboard-design.md`.
Still open, and for a person: `docs/budget/questions-for-municipality.md` (which classifier the
municipality uses and what its files look like).

## Task description

A municipality's budget is the document residents and control bodies ask about most. Until now
the platform had only the budget of each project. This adds a **Presupuesto** dashboard (key
`budget`):

1. **Structure.** A budget per fiscal year, with lines for expenses and resources, each with a
   code and a name in the classifications the municipality uses.
2. **Amounts.** The approved amount of each line and its modifications over the year; per month,
   committed and paid, or estimated and collected.
3. **Execution.** Per area and in total, against the plan and by month, and what is left.
   Headline indicators with targets and history.
4. **Load.** From the municipality's own spreadsheets, with a report per row.
5. **Public page.** What an administrator chooses: the approved budget by area, the execution per
   quarter and the citizen's budget.
6. **Monthly report.** A table with the execution by area to the month.
7. **Link to projects.** A project's budget may point at a line through `platform/subjects.py`.

## How to judge completion

Automated: `cd backend && uv run pytest tests/budget tests/imports`, the common gate of `todo.md`
and `npx playwright test e2e/budget.spec.ts`.

By hand, after `uv run gobernar360 seed-demo --reset`:

1. As `admin@comuna-demo.test`, *Presupuesto* → *Parámetros* → *Empezar con las más usadas*. In
   *Cargar archivos* give *Partidas del presupuesto* the file
   `backend/tests/imports/files/budget_lines_with_errors.csv`: rows 5, 6, 7, 8, 9 and 12 are
   rejected with their reason. Discard it.
2. Load `budget_lines.csv` and then `budget_execution.csv` (same folder; before April of the
   year, choose last year when loading the first one). *Resumen* gives the
   percentages of `budget_execution.expected.json`.
3. Load `budget_lines.csv` again: there is nothing new. Undo it: refused, its lines are in use.
   Undo the execution and then the lines: the dashboard is empty again.
4. As `admin@noetinger.test`, *Página pública*: publish *Presupuesto*, this year, the three views
   and one area. In a private window, `/p/noetinger` shows that area with the figures of the
   summary, and nothing of the others. Unpublish it: it is gone.
5. *Informes*: close last month and download it. It has *Ejecución por área*.
6. Open the project *Pavimentación de la calle San Martín*: it names the line it is charged to.
7. As `carga@noetinger.test`, *Partidas* → *Corregir importes* on a line: type `1234.5` in a month
   and `1.234` in another and read what the form says under each; the percentages change with them.
   Write a reason and save. The line's page has the change under *Historial de cambios*, with your name and the
   values before and after, and the reason. As `lectura@noetinger.test` there is the history and no button.

## Other notes

- It includes the **pipeline of task 06** (`platform/imports`), which did not exist. What 06 still
  has to build is listed in its brief.
- Not built: accrued as a phase, loading modifications from a file, files with one column per
  month, the open-data catalogue (12) and the budget ordinance (30). The structured budget they
  need is here: `GET .../export/package.zip`.
