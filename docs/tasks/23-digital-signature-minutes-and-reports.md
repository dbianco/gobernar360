# Task 23: Digital signature of minutes and monthly reports (CiDi level 3)

Priority: **low** until question 17 of `docs/cidi/questions-for-province.md` is answered.
Read first: `docs/cidi/reference.md` §2 (level 3), `docs/tasks/04-cabinet-commitments.md`,
`docs/tasks/05-monthly-report-and-public-page.md` and the "Monthly reports" and "Cabinet" parts of
`CLAUDE.md`.

**State on 2026-12-08: not started.** Signing in with CiDi is built with a fake (tasks 22 and 24) and gives the level of whoever
signed in, so "level 3" can already be asked for. What is not known is whether CiDi signs a document for another system.
If it does not, this becomes signing a PDF with the person's own certificate, which does not need CiDi.

## Task description

Closing the cabinet's minutes (task 04) and closing a monthly report (task 05) freeze their content
as a copy (`minutes.snapshot`, `monthly_reports` with JSON frozen). A frozen copy is not a signed
document: nothing proves who closed it or that it was not changed later. Level 3 of CiDi is "holder of
a digital-signature certificate", the level that allows signed transactions. This task lets the
person who closes a document **sign it**, and lets anybody verify the signature.

1. **Sign on closing.** When a meeting's minutes or a monthly report is closed, the member with the
   right can sign the PDF that `report_pdf.py` renders deterministically (the minutes need an
   equivalent PDF). The signed file is stored next to the frozen content.
2. **Verification.** A signed PDF verifies with a standard validator (the Argentine and Adobe
   validators); changing one byte of the frozen content invalidates it. The public page (task 05)
   shows the signed report with a note that says it is signed and by whom (name and position, not a
   CUIL).
3. **Reopening supersedes.** Reopening a report creates the next version as a draft (task 05's rule);
   the earlier signed version stays, marked superseded, and is never altered.
4. **Audit.** Signing, and a failed attempt, are in the audit log with the signer and the document's
   hash.

## Design notes (decisions already taken)

- **Do not choose the signing mechanism yet.** It depends on whether CiDi exposes signing to an
  external system (question 17). Two shapes are possible: (a) CiDi signs a hash we send; (b) the
  signature is done locally with the holder's certificate on a token and CiDi only identifies them.
  Write a **port** (`SignaturePort.sign(document_hash, signer) -> signed_pdf_bytes`) with a **fake**
  that produces a clearly marked fake signature, as `platform/cidi` does for notices. Never invent
  CiDi's interface (`docs/cidi/README.md`).
- **Only the frozen content is signed.** The PDF must be reproducible from the stored JSON
  (`report_pdf.py` is deterministic), so a test can rebuild it and compare hashes.
- **The signer must be a member with the right** (the cabinet's editor for minutes; an administrator
  for reports) **and a level-3 identity**; a level lower than 3 is refused on the server.
- Public copies (`public_reports`) show only what the page publishes (task 05); the signature
  metadata added there contains no personal data beyond the signer's published position.

## How to judge completion

Setup: database up, `uv run alembic upgrade head`, `uv run gobernar360 seed-demo --reset`.

Automated, all must pass:

- `cd backend && uv run pytest` — includes tests for: with the fake port a closed report can be signed
  and the stored file's hash matches the frozen content; changing one byte of the content makes the
  verification fail; a member without the right, or without level 3, cannot sign (403, standard
  envelope); reopening keeps the earlier signed version unchanged and marked superseded; the audit log
  records the signature and a failed attempt; a municipality cannot read another's signed documents
  (isolation test); the public page of a municipality that did not publish the report returns nothing.
- `cd backend && uv run ruff check . && uv run lint-imports`, coverage ≥ 95 % per file.
- `cd frontend && npm test -- --run && npm run lint && npm run build && npm run e2e`.

By hand (needs the province): sign a real report with a level-3 account and validate the PDF in the
national validator. Without the province's answer this check stays open.

Pass: every command is green; the manual check is recorded as pending when the province has not answered.

## Other notes

- **Blocked by:** question 17 (does CiDi sign for an external application or only identify the
  holder?). It may turn out to be a different task: signing a PDF with a local token (PAdES) and no
  CiDi involvement. Decide after the answer; do not start before it.
- Out of scope: timestamps from a trusted authority, signing by several people, signing other
  documents (ordinances, contracts).
