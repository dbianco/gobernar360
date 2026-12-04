# Task 26: Job board and applicants

Priority: **low**, by demand.
Read first: `docs/tasks/06-bulk-import.md` (people registry rules), the "People registry", "Notices to
residents" and "Dashboard module contract" parts of `CLAUDE.md`, and the Economic dashboard's
registry of actors.

## Task description

A municipality that runs a small *bolsa de trabajo* keeps offers and applicants in a sheet. Eight IPPL
questions (green employment, economic development) ask about it. This task adds a **job board**: the
municipality publishes offers from local employers, receives applicants and matches them.

1. **Offers.** An offer has an employer (an actor of the Economic registry), a title, a description,
   requirements, a closing date and a state (open, filled, closed).
2. **Applicants.** A person applies to an offer with contact data and a short profile. People live in
   the shared registry (`platform/people.py`), linked to this dashboard through its own link table
   (`jobs_people`), as `economic_people` and `social_people` do.
3. **Public page.** The municipality's public page lists open offers (title, employer, closing date)
   and **no applicant data**. An applicant applies with their DNI or from a verified session once
   task 22 exists.
4. **Matching and follow-up.** Staff see applicants by offer, mark them as called, hired or
   discarded, and the summary counts offers, applicants and placements per month.

## Design notes (decisions already taken)

- **Applicants are personal data.** Reached only by editors and above; the viewer level sees counts.
  Removing a person from the last dashboard that uses them deletes the registry row (existing rule).
- **An offer without its employer in the registry is refused** (`tenant_crud.resolve()`).
- **Public copy follows `publication.py`:** nothing that `names_a_person` flags, offers published
  by the administrator's choice, small counts masked.
- **Applications from outside** (a form on the public page) need identity and abuse controls: do not
  build them before task 22 and a rate limit like the public page's. Until then applicants are
  entered by staff.
- Standard dashboard contract (access, models, schemas, routers, summary, CSV export), the registry
  entry and texts, demo data in `seed.py`.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`.

Automated, all must pass:

- `cd backend && uv run pytest` — includes `test_contract.py`; the offer with a missing employer is
  rejected; an applicant already in the registry is reused, not duplicated; a viewer gets counts and no
  applicant; the public offers list has no applicant data and respects the published choice;
  municipality B cannot read A's offers or applicants; removing the last use of a person deletes the
  registry row.
- `cd backend && uv run pytest --cov` ≥ 95 % per file, `uv run ruff check . && uv run lint-imports`.
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e`.

By hand: create an offer, enter two applicants, mark one as hired, open the public page signed out and
check that no applicant appears.

Pass: every command is green and the five checks behave as described.

## Other notes

- Check first that the municipality runs such a service and that the provincial employment programmes
  do not already cover it.
- Out of scope: CV storage and attachments (no file storage exists yet, task 16 of `todo.md`),
  matching algorithms, applying from outside before task 22.
