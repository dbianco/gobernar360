# Task 27: Health care records (not recommended)

Priority: **not recommended**. This brief exists so the gap is not rediscovered and so the reasons are
written down.
Read first: `docs/ippl/analysis.md` (the health gap, 3 questions), the Social dashboard's
"reserved text" and `individual_level` rules in `CLAUDE.md`.

## Task description

Three IPPL questions on perinatal and maternal-child health refer to appointments, consultations and
clinical history of the municipal health centre. The request would be a record per patient and per
consultation. **Do not build it.**

Reasons:

1. **Clinical data is the most sensitive data there is.** The platform's access model (levels per
   dashboard, a reserved text field, aggregated counts below a threshold) was made for management
   indicators, not for clinical confidentiality.
2. **The province runs its own systems** for provincial and municipal health centres; a parallel
   record in gobernar360 would be a second, worse copy.
3. **It does not serve the product's goal.** A mayor wants to know how many consultations the
   centre gave and whether waiting is growing, not what a patient was diagnosed with.

## What to build instead, if a municipality asks

An **indicator of the Social dashboard**, loaded by hand or by CSV, as aggregated counts:

- consultations per month and per centre, by kind (general, paediatric, obstetric, vaccination);
- appointments given and attended, waiting days (median);
- vaccination coverage by campaign (counts, not people).

It uses the existing mechanisms (monthly values, targets, the status light, the monthly report table)
and needs no new access rules because no row refers to a person.

## Design notes (decisions already taken)

- **Never** import or store a patient's name, document, diagnosis or clinical note; a test that
  searches stored data for them belongs to whatever implements the aggregated version.
- The reference layers of IDECOR already show the health centres on the map (task 21); the
  aggregated indicators attach to a centre by name only.

## How to judge completion

Not applicable until the aggregated version is requested. If it is, write a new brief for it, with the
indicator catalogue and a test that no personal data enters.

## Other notes

- Out of scope in every case: clinical history, prescriptions, test results, links to provincial
  health systems.
