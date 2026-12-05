# Task 25: Tenders and public procurement (Compras, OCDS) - DONE

Built on 2026-12-05. Design: `docs/superpowers/specs/2026-12-05-procurement-dashboard-design.md`.

## Task description

A municipality buys goods, works and services through tenders, price comparisons and direct
purchases, and the platform knew nothing about them. The Open Contracting Data Standard (OCDS
1.1.5) describes the whole process; the provincial portal links to finished tenders but offers no
structured download, and no evidence was found of the Province or its municipalities publishing
OCDS. This adds a **Compras** dashboard (key `procurement`):

1. **Process.** Planning (budget line, rationale), call (method, category, dates, value), offers,
   award (supplier, value, date), contract (dates, value, state) and delivery (payments and
   milestones), with the states of the OCDS code lists.
2. **Organisations.** Suppliers and tenderers are the actors of the Economic dashboard; the buyer
   is the municipality. A supplier that is a person is shown only as far as the registry allows.
3. **Links.** The budget line and the project, through the linkable-subject contract.
4. **Export.** Each process as an OCDS release and the set as a release package, valid against
   `docs/standards/schemas/`.
5. **Public copy.** The processes the administrator chooses: title, method, dates, awarded value
   and supplier as an organisation; and, as a choice of its own, the OCDS file.
6. **Summary and alerts.** Three headline indicators, a table in the monthly report and an email
   when a call is about to close.

## How to judge completion

Automated: `cd backend && uv run pytest tests/procurement`, the common gate of `todo.md` and
`npx playwright test e2e/procurement.spec.ts`. `tests/procurement/test_ocds.py` validates a process
in every state against the official schema, with formats; `tests/test_seed.py` does it with all the
demo data, and with what the public page offers.

By hand, after `uv run gobernar360 seed-demo --reset`:

1. As `carga@noetinger.test`, *Compras* → *Nueva compra*. *Cambiar estado* says that it cannot be
   called without a closing date; give it one, open the call and load two offers.
2. As `lectura@noetinger.test`, open the same purchase: neither the offers, nor how many there
   are, nor the internal notes. Download it in OCDS: they are not there either.
3. As `admin@noetinger.test`, *Página pública*: publish *Compras*, that purchase and the open data
   file. In a private window, `/p/noetinger` shows it without offers. Award it: the page names the
   company at once, and the file now has who offered, without how much.
4. Open *Reparación del portón del corralón*: it was bought from a person. The page and the file
   say so without a name. Their CUIT begins with 20.
5. In *Económico*, try to delete *Constructora Tres Ríos SRL*: refused, it sold something.
6. Paste the file in the OCDS Data Review Tool (needs internet): no structural errors.

## The ocid prefix

`ocid` is `<prefix>-<municipality's slug>-<number>`. **The prefix in use is a placeholder,
`ocds-000000`** (`GOBERNAR360_OCDS_PREFIX`): it is not registered and must not be published as
final. Whoever runs the installation asks Open Contracting Partnership for one and sets it; every
identifier changes with it, so do it before the first real publication.

Prefix obtained: *none yet* (write it here, with its date).

## Left for a person

- **Ask for the prefix** (above).
- **Confirm `AR-CUIT`** in org-id.guide as the code of the CUIT register. It was written from memory:
  there was no internet. It is one constant, `ocds.TAX_ID_SCHEME`.
- **Confirm the methods** with a municipality: its ordinance's names (licitación privada, concurso
  de precios, cotejo, compulsa...) against `open`, `selective`, `limited` and `direct`. Each purchase
  keeps the ordinance's own name in `method_details`.
- **Review with the municipality's lawyer** whether a person's name may stay out of the published
  purchases: some transparency rules ask for it. Today nobody's is published.

## Other notes

- **Not built, on purpose**: OC4IDS (a later step, as the task said), items and documents of a
  tender (the bidding terms), the amounts of each offer in the export (an OCDS extension), loading
  purchases from a spreadsheet (task 06), accrued as a phase.
- **Task 12** (open-data catalogue) has its first dataset: `registry.PublicDataset` is what a
  dashboard offers, `public_datasets` where it is copied, and `/api/public/<slug>` lists them with
  their title and date. What is left of 12 is the `data.json` catalogue over that list.
- A supplier is found only in the Economic dashboard: a municipality without it can load calls and
  not offers or awards.
