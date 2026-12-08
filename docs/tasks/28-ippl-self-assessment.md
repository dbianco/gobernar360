# Task 28: Annual self-assessment against the IPPL

Priority: **medium**, blocked by the rights question.
Read first: `docs/ippl/analysis.md` (method, classes, per-index table, rights note) and
`docs/ippl/questions.tsv` (2,251 questions with their class, dashboard and evidence), the
"Linkable subjects" and "Dashboard module contract" parts of `CLAUDE.md`, and task 13 of
`docs/tasks/todo.md` (resident surveys), whose engine this should share.

**State on 2026-12-08: not started.** Surveys are built (task 13) for another purpose: anonymous, up to 10 questions and no
text. Its tables are not the engine this needs; what can be shared is little (questions in order, frozen once opened).
Since the analysis was written, 13, 14, 15, 17, 25 and 26 were built: some questions classed as *gap* are now *derived*. Class
them again before starting.

## Task description

The IPPL are yes/no self-diagnostics on local public policy (39 distinct indices, 2,251 questions,
grouped in dimensions). The analysis classed each question: **derived** (5 %: the platform can answer it
from its own data), **declared** (87 %: only staff can affirm it, with a document), **gap** (8 %: the
platform lacks the capability, mostly covered by other proposals). A municipality that answers them
once a year, with evidence, sees where it stands and whether it improves. This task adds a
**self-assessment** module.

1. **Questionnaires as data.** A questionnaire is a versioned set of dimensions and yes/no questions
   stored in the database (not code), with a title, a source and a year. The platform ships a few; a
   platform operator can add more.
2. **Answers with evidence.** Each answer records who gave it, when, yes/no/not applicable, and an
   attachment link or a note naming the document (ordinance, protocol, plan). A *yes* without
   evidence is shown as incomplete.
3. **Derived answers fill themselves.** For questions classed *derived*, the module reads the
   dashboard's data (through the registry, not by importing a dashboard) and proposes the answer with
   its evidence ("12 of 15 procedures are fully digital"); a person confirms or overrides it, and the
   override is recorded.
4. **Score and history.** A score per dimension is the count of *yes* over applicable questions; the
   page shows the dimensions, the change against last year and what is missing. Each year's answers
   are kept and never edited after the year closes.
5. **Gaps point at proposals.** A question classed *gap* shows what capability would answer it
   (budget execution, open data...) as a link to that proposal, not as a score penalty.

## Design notes (decisions already taken)

- **Start with five indices** where the platform answers most: Atención Ciudadana, Profesionalización,
  Transformación Digital, Desarrollo Económico and Alumbrado Público.
- **Share the questionnaire engine with task 13** (resident surveys): one set of tables for
  questionnaires, questions and responses, two uses. Build whichever of the two comes first with that
  in mind and write the other's needs in its brief.
- **Derived answers are a contract**: a dashboard module declares `assessment_answers` (question key →
  function returning an answer and its evidence), as it declares `linkable` or `located`. Nothing
  outside the registry reaches dashboards.
- **Nothing is published without the administrator's choice**; if published, only the score per
  dimension, never the evidence or the notes (they may name people).
- **Roles:** answering needs editor level on the module; closing the year and publishing, administrator.
- Standard dashboard contract and the tenant rules (RLS tables, `tenant_crud`, audit log).

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`.

Automated, all must pass:

- `cd backend && uv run pytest` — includes tests for: a questionnaire loaded from a TSV like
  `docs/ippl/questions.tsv` creates the right dimensions and questions; a *derived* answer reflects the
  dashboard's data and changes when it changes; an override is kept and shows who made it; a *yes*
  without evidence is reported as incomplete; the score per dimension equals the count of *yes* over
  applicable questions (computed in a test from a fixed set); closing a year freezes it and a later
  edit is refused; the next year starts empty with last year's answers as a reference; the public
  copy has only the scores; a dashboard registered only in the test can declare derived answers;
  municipality B cannot read A's answers.
- `cd backend && uv run pytest --cov` ≥ 95 % per file, `uv run ruff check . && uv run lint-imports`.
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e`, including a spec
  that answers a dimension and closes the year.

By hand, as `admin@noetinger.test`: answer *Atención Ciudadana* with the demo data, confirm that the
derived answers match the Complaints and Procedures summaries, close the year, and read the history.

Pass: every command is green and the derived answers agree with the dashboards.

## Other notes

- **Blocked by the rights to use the IPPL questions.** The PDFs come from the RIL portal
  (`portalril.org`) and their terms are unknown: ask the publisher whether the questions may be
  reused inside a product. If not, write our own questionnaires on the same topics, with the same
  structure; the analysis (`questions.tsv`) tells which topics matter, not their wording.
- The classification in `questions.tsv` was done by models by judgment, and one batch by keyword
  rules; review the five starting indices question by question before shipping them.
- Out of scope: comparing municipalities with each other, a public ranking, certification.
