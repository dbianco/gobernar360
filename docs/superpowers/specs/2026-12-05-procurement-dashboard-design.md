# Purchases dashboard (Compras), and publishing them as open contracting data

Brief: `docs/tasks/25-procurement.md`. What is known of the standard: `docs/standards/README.md`, 1.

## Intent

A municipality follows each purchase from the need to the last payment, and what it loads to work
is already what OCDS asks to publish. The model has the standard's names and codes, so the export
arranges what there is and translates nothing.

## Structure

- `procurement_tenders`: a process. `number` is the platform's, never given twice
  (`procurement_settings.last_number`, one row per municipality, locked while it is counted);
  `reference` is how the municipality calls it. Planning is two columns of it (why it is needed)
  and its links.
- `procurement_links`: its budget line and its project, one of each. A table and not columns because
  `SubjectMixin` gives one link per row.
- `procurement_offers`, `procurement_awards` (both point at a party), `procurement_contracts`,
  `procurement_payments`, `procurement_milestones`.
- `procurement_events`: the history, and where the states of the past come from.

A direct purchase already made is one form (`POST /direct-purchases`): small municipalities make
many, and walking each through planning, call and award would keep them from loading them.

## States

`rules.py`. Those of the standard for the process, the award and the contract, with the moves between
them. What each needs:

- To call, a closing date, unless it is direct. To be complete, an award and none to be decided. To
  be cancelled, unsuccessful or withdrawn, no award standing.
- An award is not from before the offers closed, and is for one of the valid offers if there are any.
- A contract has its signature to be in force; only a signed one is paid.
- A finished process can be opened again (a void award). One withdrawn does not come back and, in
  the standard's sense, nothing else is said about it.
- Only what is in planning can be deleted.

Each change of state says **since when**, which may be past: an old purchase can be loaded today. The
day it was typed in counts only until it moves. That is what makes the indicators reconstructible.

Every write locks the process (`processes.locked`) and reads its part again, because what a change
needs of the rest must still be true when it is written.

## Who is told what

| | Viewer | Editor | Published, exported |
|---|---|---|---|
| Offers, and how many | from the award on | always | who offered, from the award on; never how much |
| A proposed award | no | yes | no |
| Internal notes, notes of an offer, reasons | no | yes | never |
| A payment's paper | yes | yes | never |
| Supplier that is an organisation | yes | yes | yes, with its CUIT |
| Supplier that is a person | with access to Economic | with access to Economic | never named |

"The award" is one in force: if it is cancelled the offers are reserved again, since there may be
others. The export is the same whoever downloads it, except for the budget line and the project,
which each member gets only if they may see them.

## Parties (`platform/parties.py`)

Suppliers are records of another dashboard, so they are linked by `Subject` as everything else. But
who may know one is not who may open its dashboard: a company that sells to the municipality is not
a secret. So they have their own contract, `DashboardModule.parties` (`PartyRegistry`), and their own
rule, in one place. Whether it is an organisation comes from the CUIT (30, 33 and 34); without one it
is treated as a person.

They are not `LinkableRecord`s: those can be pointed at by commitments and minutes, which would take
persons' names there.

**A supplier stays while it is needed.** `DashboardModule.needs` says whether something points at a
record, and `subjects.refuse_if_used` keeps it. There is no foreign key behind a link.

## OCDS (`ocds.py`, `open_data.py`)

- One release per process with all there is, not one per event. Its tags are the stages it tells of.
- Pure and without today's date: the same process gives the same release. The id of the release is a
  hash of what it says, so two with the same id say the same.
- Ids of ours are written with letters only (`open_id`): a run of digits could be somebody's document
  number, and the publication check would refuse it by chance.
- Amounts are JSON numbers there, and only there; that is why they have at most fifteen digits.
- Corrections made after the call are `amendments`: when and which fields, without the reason.
- Milestones are `met` or `scheduled`. Whether one is late depends on the day it is read.
- Tests validate with `jsonschema` (a development dependency) against the downloaded schemas, with
  date and address formats, and check what a schema cannot: every organisation mentioned is in
  `parties`, once, and nothing is empty.

## Publishing

`PublicContent` gained two things:

- `datasets`: files of open data, copied to `public_datasets` and served by
  `/api/public/<slug>/datasets/<key>` like the rest, from the copies alone.
- `organisations`: names that are published although they are somebody's. "Juan Pérez S.R.L." is a
  company; without it the check against the people registry would refuse it, and half of a town's
  companies are called like their owner.

What is chosen: each process, one by one; the file; and whether it names the budget line and the
project, which belong to dashboards that may not be published. A process in planning cannot be
chosen, and one that goes back to planning disappears.

A change in a supplier rewrites what is published of the purchases (`publication.refresh_dependents`).
Whoever corrected it has nothing to do with them, so if something cannot be published it is withdrawn
and logged, not refused.

## Figures

`figures.py`. An award counts in the year of its date, in its currency: amounts of two currencies are
never added. Indicators are in pesos. Two have no better side (more calls, or more money, is not
better), so `higher_is_better` may now be `None` in any dashboard; and there is a `money` unit.
*Adjudicado por licitación pública* is the share, by amount, of the `open` method.

## Decisions taken while building

- The public page does not show the estimated value, the description or the contracts: the task lists
  what it shows. The OCDS file has them, and is another choice.
- Reasons for changes are optional and internal, as in the budget.
- `todayIso` of the web app goes by Argentine time, as the API: with the browser in another time zone
  it proposed tomorrow's date, and the API refused it.
- The line under an amount that says how it was read stays when the field is left. It used to go away
  at that moment, moving the button being clicked, and the click was lost.
