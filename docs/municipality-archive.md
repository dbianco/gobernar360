# The archive of a municipality

What `gobernar360 export-municipality <slug> -o file.zip` writes, the operator downloads from the
municipality's screen (*Copia completa y eliminación*) and `gobernar360 import-municipality
file.zip [--slug other] [--name "Other name"]` brings in, as a new municipality, in the same
installation or another one. Code: `backend/src/gobernar360/platform/lifecycle`.

**It has all the municipality's records, personal data included.** It is not encrypted: keep it and
send it as its records would be. Who made each one, and when, is in `platform_events`.

## Format, version 1

A ZIP file with:

- `manifest.json`: `format` (`gobernar360-municipality`), `version`, `exported_at`, the
  `municipality` (`id`, `name`, `slug`, `kind`, `created_at`), the `tables` (`name`, `columns`,
  `file`, `rows`, `sha256`) and the `users` (`file`, `rows`, `sha256`).
- `tables/<name>.jsonl`: a row per line, as the JSON object PostgreSQL makes of it (`to_jsonb`), by
  column name. Dates and times in ISO 8601, amounts as numbers with all their digits, files as
  `\\x` and hexadecimal, geometries as EWKB in hexadecimal.
- `users.jsonl`: the accounts its rows point at (members, and people who left but wrote or owed
  something): `id`, `email` and `full_name`.

The list of tables comes from the models: those with `municipality_id` and those that hang from
one of them. A new dashboard is in without doing anything. All the rows are of one same moment,
whatever people change meanwhile.

Not in it, and why (each such model says so with `not_exported`):

| What | Why |
|---|---|
| Passwords, sessions, links to choose a password | They belong to the person, not to the municipality |
| The values of the connection to CiDi | The secrets are encrypted with the key of the installation; they are typed again |
| The zone of each record (`record_zones`) | The database's triggers write it again |
| The copies of the public page (`public_*`) | They are made again from what was chosen to be published |
| Emails waiting to be sent | They are of the platform; the notices to residents are in |

## Restoring

- All of it or nothing. Before writing a row it is checked that every file has what the manifest
  says, that the tables and columns are those of this version, and that the slug is free.
- An archive of another version is refused, naming what differs. Restore it in an installation of
  the version it came from, upgrade that one and export it again. A table that did not exist then
  is left empty.
- Every row gets a new identifier, also where it is written inside a text or a JSON document, in
  the same order as before. What pointed at something already deleted still does.
- Accounts are found by email. One that does not exist is made **without a password**: nobody can
  use it until its owner follows an invitation (*Usuarios*, *Reenviar invitación*) or asks for a
  password from the sign-in page. The command lists them.
- With another slug, the public page takes the new one as its address. The open contracting data
  has the address and the identifiers in its own: for those who read them it is another publisher.
- To move a municipality, suspend it before exporting it. Two copies working at once send their
  notices twice.

## Deleting

Only the operator, from the municipality's screen, and only when it is suspended, there is an
archive made after that and its name is typed. Every row goes, in one transaction. Accounts stay,
without the municipality: they may belong to others. `platform_events` keeps who deleted it, when
and how many rows it had.
