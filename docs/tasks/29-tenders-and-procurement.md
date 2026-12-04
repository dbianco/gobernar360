# Task 29: Tenders and public procurement (OCDS export)

Priority: **medium**, after task 11 (budget).
Read first: `docs/standards/README.md` §1 and §2 (OCDS and OC4IDS, code lists, fields),
`docs/standards/cordoba.md` §3 (the province's procurement portal) and the "Linkable subjects",
"Notices to residents" and monthly-report parts of `CLAUDE.md`.

## Task description

A municipality buys goods, works and services through tenders, price comparisons and direct purchases,
and today the platform knows nothing about them. The Open Contracting Data Standard (OCDS 1.1.5)
describes the whole process; the provincial portal links to finished tenders but offers no structured
download, and neither the province nor its municipalities publish OCDS. A municipality that does would
be ahead. This task adds a **Compras** dashboard (key to be chosen, for example `procurement`).

1. **Process.** A tender has planning (budget line, rationale), call (method, category, dates, value),
   offers received, award (supplier, value, date), contract (dates, value, state) and delivery
   (payments and milestones). It moves through states that use the OCDS code lists.
2. **Organisations.** Suppliers and tenderers are organisations of the Economic registry; the buyer is
   the municipality. A supplier that is a person is shown only as far as the registry allows.
3. **Links.** The budget line comes from task 11 (`planning.budget`); a work links to a project of the
   Projects dashboard (`projectID`); both through the linkable-subject contract, never an import
   between dashboards.
4. **Export.** Each tender exports as an OCDS **release** and the set as a **release package**, valid
   against `docs/standards/schemas/release-schema.json`; the open-data catalogue (task 12) lists it
   as a dataset.
5. **Public copy.** The public page lists tenders by choice of the administrator: title, method,
   dates, awarded value and supplier name as an organisation; never an internal note.
6. **Summary and alerts.** Headline indicators (open tenders, awarded value of the year, share of open
   competition versus direct), a monthly report table, and an alert for a call that closes soon
   (`alert_kinds`, `get_alerts`).

## Design notes (decisions already taken)

- **Use OCDS names and codes in the model** (`tender.status`: planning, planned, active, cancelled,
  unsuccessful, complete, withdrawn; method: open, selective, limited, direct; category: goods, works,
  services; award and contract states as in the standard), so the export is a mapping, not a
  translation. The Spanish labels live in `es-AR.json`.
- **`ocid`** is built as `<prefix>-<municipality code>-<number>`; the prefix is requested from Open
  Contracting Partnership (or a placeholder is used until it is, recorded here).
- **OC4IDS is a later step**: a project export combining contracts, not part of this task.
- **Competing offers are sensitive until the award**: the list of tenderers and their offers is
  visible to editors and above, and masked in every public copy until the award date.
- Standard dashboard contract; demo data in `seed.py` with fictitious suppliers.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`.

Automated, all must pass:

- `cd backend && uv run pytest` — includes `test_contract.py`; the export of a sample tender
  validates against the OCDS release schema and the package against the package schema; states and
  methods are exactly the code lists; a tender without a budget line is allowed only where the
  method says so (direct purchase) and is flagged otherwise; the budget line and the project go
  through `subjects.resolve()`; the public copy has no offers before the award and no internal notes
  (a test searches it); a supplier outside the municipality's registry is refused; municipality B
  cannot read A's tenders; the alert for a closing call is sent once.
- `cd backend && uv run pytest --cov` ≥ 95 % per file, `uv run ruff check . && uv run lint-imports`.
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e`.

By hand: load three tenders of the municipality (one of each method), download the release package and
validate it with the Open Contracting validator or `jsonschema`; open the public page signed out.

Pass: every command is green and the package validates.

## Other notes

- **Open:** which law and which register of suppliers the municipality follows. The provincial
  Law 10.155 (decree 305/2014) governs the province; the municipality's own ordinance has not been
  read. Ask before fixing the process and its states.
- Depends on task 11 for the budget line; works with 22 to 24 (the provincial portal already uses
  CiDi for suppliers).
- Out of scope: running the tender (receiving offers online, electronic reverse auction), the
  supplier register, contract management beyond the delivery milestones, OC4IDS.
